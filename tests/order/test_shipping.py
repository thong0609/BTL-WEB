import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from tests.order.test_checkout_api import CUSTOMER, CatalogStub, order_app

from commerce_backend_common import divisions
from commerce_order.api.dependencies import current_actor
from commerce_order.api.schemas import QuoteInput
from commerce_order.domain.enums import ActorRole
from commerce_order.domain.shipping import REGIONS, ShippingPolicy, ShippingZone
from commerce_order.domain.transitions import Actor
from commerce_order.main import create_app
from commerce_order.settings import Settings

ZONES = ShippingPolicy("79", 20000, 30000, 45000, free_from_subtotal=1000000)


def test_every_province_has_exactly_one_region():
    assert set(REGIONS) == set(divisions.provinces())
    assert len(REGIONS) == 34
    assert [list(REGIONS.values()).count(r) for r in ("NORTH", "CENTRAL", "SOUTH")] == [15, 11, 8]
    # Spot checks across the 2025 mergers.
    assert REGIONS["01"] == REGIONS["31"] == "NORTH"
    assert REGIONS["48"] == REGIONS["68"] == "CENTRAL"
    assert REGIONS["79"] == REGIONS["96"] == "SOUTH"


@pytest.mark.parametrize(
    ("province", "zone", "fee"),
    [
        ("79", ShippingZone.SAME_PROVINCE, 20000),
        ("92", ShippingZone.SAME_REGION, 30000),
        ("01", ShippingZone.OTHER_REGION, 45000),
        ("48", ShippingZone.OTHER_REGION, 45000),
        (None, None, 45000),
    ],
)
def test_fee_by_zone(province, zone, fee):
    assert ZONES.zone(province) is zone
    assert ZONES.fee(province, 999999) == fee


def test_free_from_the_threshold_of_goods_only():
    assert ZONES.fee("01", 1000000) == 0 and ZONES.fee(None, 1000000) == 0
    assert ZONES.fee("01", 999999) == 45000
    assert ShippingPolicy("79", 1, 2, 3).fee("01", 10**12) == 3


def test_no_province_shows_the_highest_fee_even_if_zones_are_unusual():
    assert ShippingPolicy("01", 50000, 10000, 20000).fee(None, 1) == 50000


def test_bad_provinces_are_refused():
    with pytest.raises(ValueError):
        ShippingPolicy("99", 1, 1, 1)
    with pytest.raises(ValueError):
        ZONES.zone("99")


def test_settings_fall_back_to_the_flat_fee_and_check_the_origin():
    assert Settings(app_env="test").shipping_policy() is None
    flat = Settings(app_env="test", shipping_fee_amount="30000").shipping_policy()
    assert flat == ShippingPolicy("79", 30000, 30000, 30000, None)
    mixed = Settings(
        app_env="test",
        shipping_fee_amount=30000,
        shipping_origin_province="01",
        shipping_fee_same_province="15000",
        free_shipping_min_subtotal="500000",
    ).shipping_policy()
    assert mixed == ShippingPolicy("01", 15000, 30000, 30000, 500000)
    # A zone without a fee and no flat fee: quotes stay unavailable (503), as before.
    assert Settings(app_env="test", shipping_fee_same_province=1).shipping_policy() is None
    for bad in ({"shipping_origin_province": "99"}, {"free_shipping_min_subtotal": 0}):
        with pytest.raises(ValidationError):
            Settings(app_env="test", **bad)


def test_quote_input_province_must_exist():
    items = [{"productId": "10000000-0000-4000-8000-000000000011", "quantity": 1}]
    assert QuoteInput.model_validate({"items": items, "provinceCode": "01"}).province_code == "01"
    for bad in ("99", "1", 79, ""):
        with pytest.raises(ValidationError):
            QuoteInput.model_validate({"items": items, "provinceCode": bad})


def zone_settings(**extra):
    return {
        "shipping_fee_same_province": 20000,
        "shipping_fee_same_region": 30000,
        "shipping_fee_other_region": 45000,
        "free_shipping_min_subtotal": 1000000,
        **extra,
    }


def test_quote_http_reports_zone_fee_and_offer(quote_payload):
    app = create_app(
        Settings(app_env="test", catalog_service_token="service-test", **zone_settings()),
        catalog_transport=httpx.MockTransport(CatalogStub(quote_payload)),
    )
    app.dependency_overrides[current_actor] = lambda: CUSTOMER
    items = [{"productId": quote_payload["items"][0]["productId"], "quantity": 2}]
    with TestClient(app) as client:
        seen = {}
        for province in ("79", "86", "01", None):
            body = {"items": items} | ({"provinceCode": province} if province else {})
            response = client.post("/api/v1/orders/quote", json=body)
            assert response.status_code == 200
            seen[province] = response.json()
        assert [seen[p]["shippingFeeAmount"] for p in ("79", "86", "01", None)] == [
            "20000",
            "30000",
            "45000",
            "45000",
        ]
        assert seen["79"]["shippingZone"] == "SAME_PROVINCE" and seen[None]["shippingZone"] is None
        assert seen["01"]["totalAmount"] == "445000"
        assert seen["01"]["freeShippingMinSubtotalAmount"] == "1000000"
        # Five mice make 1,000,000 of goods: free.
        free = client.post("/api/v1/orders/quote", json={"items": [items[0] | {"quantity": 5}]})
        assert free.json()["shippingFeeAmount"] == "0"
        refused = client.post("/api/v1/orders/quote", json={"items": items, "provinceCode": "99"})
        assert refused.status_code == 400 and refused.json()["code"] == "VALIDATION_ERROR"
        app.dependency_overrides[current_actor] = lambda: Actor(CUSTOMER.user_id, ActorRole.ADMIN)
        assert client.post("/api/v1/orders/quote", json={"items": items}).status_code == 403


@pytest.mark.integration
def test_order_takes_the_fee_of_the_recipient_province(
    order_runtime_store, create_payload, quote_payload
):
    """A fee seen for another province is a price change: the order is not written."""

    async def exercise():
        app = order_app(order_runtime_store, CatalogStub(quote_payload))
        async with app.router.lifespan_context(app):
            # order_app has a flat 30,000; give this app zone fees instead.
            app.state.quote_service.shipping = ShippingPolicy("79", 20000, 30000, 45000)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://order.test"
            ) as client:
                far = create_payload | {
                    "recipient": create_payload["recipient"]
                    | {"provinceCode": "01", "wardCode": "00166"},
                    "expectedShippingFeeAmount": "20000",
                }
                changed = await client.post(
                    "/api/v1/orders", json=far, headers={"Idempotency-Key": "ship-far-1"}
                )
                assert changed.status_code == 409 and changed.json()["code"] == "PRICE_CHANGED"
                fresh = changed.json()["details"]["quote"]
                assert fresh["shippingFeeAmount"] == "45000"
                assert fresh["shippingZone"] == "OTHER_REGION"
                far["expectedShippingFeeAmount"] = fresh["shippingFeeAmount"]
                accepted = await client.post(
                    "/api/v1/orders", json=far, headers={"Idempotency-Key": "ship-far-2"}
                )
                assert accepted.status_code == 202
                order = await client.get(f"/api/v1/orders/{accepted.json()['orderId']}")
                assert order.json()["shippingFeeAmount"] == "45000"
                assert order.json()["totalAmount"] == "445000"

    asyncio.run(exercise())
