"""Discount codes: the rules, the quote, placing an order with one, and the admin API."""

import asyncio
import copy
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select, text, update

from commerce_order.api.dependencies import current_actor
from commerce_order.api.schemas import CouponInput, CouponPatch, CreateOrder
from commerce_order.db import Base
from commerce_order.domain.coupons import DiscountRule, discount_for, normalize_code
from commerce_order.domain.enums import ActorRole, OrderStatus
from commerce_order.domain.money import calculate_totals
from commerce_order.domain.transitions import Actor
from commerce_order.main import create_app
from commerce_order.models import Coupon, OrderRecord, OutboxMessage
from commerce_order.services.idempotency import _digest, creation_hash
from commerce_order.settings import Settings

ALICE = Actor(UUID("10000000-0000-4000-8000-0000000000a1"), ActorRole.CUSTOMER)
BOB = Actor(UUID("10000000-0000-4000-8000-0000000000b2"), ActorRole.CUSTOMER)
ADMIN = Actor(UUID("10000000-0000-4000-8000-0000000000ad"), ActorRole.ADMIN)


# ---- Rules that need no database ---------------------------------------------------------


@pytest.mark.parametrize(
    ("rule", "subtotal", "expected"),
    [
        (DiscountRule(10, None, None), 400000, 40000),
        (DiscountRule(10, None, None), 199999, 19999),  # rounded down to whole VND
        (DiscountRule(10, None, 25000), 400000, 25000),  # capped
        (DiscountRule(100, None, None), 400000, 400000),
        (DiscountRule(None, 50000, None), 400000, 50000),
        (DiscountRule(None, 500000, None), 400000, 400000),  # never more than the goods
        (DiscountRule(1, None, None), 99, 0),
    ],
)
def test_discount_for(rule, subtotal, expected):
    assert discount_for(rule, subtotal) == expected


def test_codes_are_normalized_and_checked():
    assert normalize_code("  sale-10 ") == "SALE-10"
    for bad in ["AB", "-SALE", "GIẢM10", "SALE 10", "X" * 33, ""]:
        with pytest.raises(ValueError):
            normalize_code(bad)


def test_the_discount_comes_off_the_goods_and_never_the_fee():
    totals = calculate_totals([(200000, 2)], 30000, 40000)
    assert (totals.subtotal_amount, totals.discount_amount, totals.total_amount) == (
        400000,
        40000,
        390000,
    )
    with pytest.raises(ValueError):
        calculate_totals([(200000, 2)], 30000, 400001)


def test_a_discount_needs_a_code(create_payload):
    with pytest.raises(ValidationError):
        CreateOrder.model_validate({**create_payload, "expectedDiscountAmount": "1000"})
    order = CreateOrder.model_validate({**create_payload, "couponCode": " sale10 "})
    assert order.coupon_code == "SALE10" and order.expected_discount_amount == 0
    with pytest.raises(ValidationError):
        CreateOrder.model_validate({**create_payload, "couponCode": "x" * 65})


def test_orders_without_a_code_keep_their_idempotency_hash(create_payload):
    """Keys stored before coupons existed must still replay instead of conflicting."""
    old = copy.deepcopy(create_payload)
    old["items"] = sorted(old["items"], key=lambda item: item["productId"])
    # Before coupons, every default was dumped except locale "vi" (see creation_hash).
    old.setdefault("note", "")
    assert creation_hash(CreateOrder.model_validate(create_payload)) == _digest(old)
    with_code = CreateOrder.model_validate({**create_payload, "couponCode": "SALE10"})
    assert creation_hash(with_code) != _digest(old)


@pytest.mark.parametrize(
    "body",
    [
        {"code": "SALE10"},
        {"code": "SALE10", "percentOff": 10, "amountOff": "1000"},
        {"code": "SALE10", "amountOff": "1000", "maxDiscountAmount": "500"},
        {"code": "SALE10", "amountOff": "0"},
        {"code": "SALE10", "percentOff": 101},
        {"code": "SALE10", "percentOff": 10, "maxDiscountAmount": "0"},
        {
            "code": "SALE10",
            "percentOff": 10,
            "startsAt": "2026-12-01T00:00:00Z",
            "endsAt": "2026-11-01T00:00:00Z",
        },
        {"code": "SALE10", "percentOff": 10, "usageLimit": 0},
    ],
)
def test_coupon_input_rejects_inconsistent_coupons(body):
    with pytest.raises(ValidationError):
        CouponInput.model_validate(body)


def test_coupon_patch_needs_a_change_and_only_some_fields_take_null():
    with pytest.raises(ValidationError):
        CouponPatch.model_validate({"expectedVersion": 0})
    with pytest.raises(ValidationError):
        CouponPatch.model_validate({"expectedVersion": 0, "isActive": None})
    patch = CouponPatch.model_validate({"expectedVersion": 0, "endsAt": None})
    assert patch.model_fields_set == {"expected_version", "ends_at"}


# ---- Against PostgreSQL ------------------------------------------------------------------


class CatalogStub:
    def __init__(self, quote_payload):
        item = quote_payload["items"][0]
        self.product = {
            "id": item["productId"],
            "sku": item["sku"],
            "name": item["name"],
            "status": "ACTIVE",
            "priceAmount": item["unitPriceAmount"],
            "currency": "VND",
            "version": item["catalogVersion"],
        }

    def __call__(self, request):
        return httpx.Response(200, json={"items": [self.product]})


class Harness:
    def __init__(self, store, quote_payload):
        self.store = store
        self.actor = ALICE
        self.app = create_app(
            Settings(
                app_env="test",
                database_enabled=True,
                database_url=store["url"],
                db_ssl_mode="disable",
                catalog_service_token="order-to-catalog-test",
                shipping_fee_amount=30000,
            ),
            catalog_transport=httpx.MockTransport(CatalogStub(quote_payload)),
        )
        self.app.dependency_overrides[current_actor] = lambda: self.actor

    async def __aenter__(self):
        self._lifespan = self.app.router.lifespan_context(self.app)
        await self._lifespan.__aenter__()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(self.app), base_url="http://order.test"
        )
        return self

    async def __aexit__(self, *exc):
        await self.client.aclose()
        await self._lifespan.__aexit__(*exc)

    async def as_admin(self, method, path, **kwargs):
        self.actor = ADMIN
        try:
            return await self.client.request(method, path, **kwargs)
        finally:
            self.actor = ALICE

    async def coupon(self, **values):
        response = await self.as_admin("POST", "/api/v1/admin/coupons", json=values)
        assert response.status_code == 201, response.text
        return response.json()

    async def quote(self, code, quantity=2):
        product = CatalogStubProduct.id
        return await self.client.post(
            "/api/v1/orders/quote",
            json={"items": [{"productId": product, "quantity": quantity}], "couponCode": code},
        )

    async def order(self, create_payload, code, discount, key=None):
        body = {**create_payload, "couponCode": code, "expectedDiscountAmount": discount}
        return await self.client.post(
            "/api/v1/orders", json=body, headers={"Idempotency-Key": key or uuid4().hex}
        )

    async def set_status(self, order_id, status):
        async with self.store["sessions"]() as session, session.begin():
            await session.execute(
                update(OrderRecord).where(OrderRecord.id == UUID(order_id)).values(status=status)
            )

    async def shift_coupon(self, code, **values):
        async with self.store["sessions"]() as session, session.begin():
            await session.execute(update(Coupon).where(Coupon.code == code).values(**values))


class CatalogStubProduct:
    id = "10000000-0000-4000-8000-000000000011"


pg = pytest.mark.integration


@pg
def test_quote_applies_a_code_and_explains_why_one_does_not_apply(
    order_runtime_store, quote_payload
):
    async def exercise():
        async with Harness(order_runtime_store, quote_payload) as h:
            await h.coupon(code="SALE10", percentOff=10, maxDiscountAmount="50000")
            quoted = await h.quote(" sale10 ")
            assert quoted.status_code == 200, quoted.text
            body = quoted.json()
            assert body["subtotalAmount"] == "400000" and body["shippingFeeAmount"] == "30000"
            assert body["discountAmount"] == "40000" and body["couponCode"] == "SALE10"
            assert body["totalAmount"] == "390000"
            capped = await h.quote("SALE10", quantity=10)
            assert capped.json()["discountAmount"] == "50000"

            plain = await h.client.post(
                "/api/v1/orders/quote",
                json={"items": [{"productId": CatalogStubProduct.id, "quantity": 2}]},
            )
            assert plain.json()["discountAmount"] == "0" and plain.json()["couponCode"] is None

            async def error(code):
                response = await h.quote(code)
                assert response.status_code in {400, 409}, response.text
                return response.status_code, response.json()["code"], response.json()

            assert (await error("NOPE"))[:2] == (409, "COUPON_INVALID")
            assert (await error("a b"))[:2] == (400, "VALIDATION_ERROR")
            await h.coupon(code="OFF", amountOff="10000", isActive=False)
            assert (await error("OFF"))[1] == "COUPON_INVALID"
            later = datetime.now(UTC) + timedelta(days=1)
            await h.coupon(code="LATER", percentOff=5, startsAt=later.isoformat())
            assert (await error("LATER"))[1] == "COUPON_INVALID"
            await h.coupon(code="OVER", percentOff=5)
            await h.shift_coupon(
                "OVER",
                starts_at=datetime.now(UTC) - timedelta(days=2),
                ends_at=datetime.now(UTC) - timedelta(days=1),
            )
            assert (await error("OVER"))[1] == "COUPON_EXPIRED"
            await h.coupon(code="BIG", amountOff="20000", minSubtotalAmount="500000")
            _, code, body = await error("BIG")
            assert code == "COUPON_MIN_SUBTOTAL"
            assert body["details"] == {"minSubtotalAmount": "500000"}

    asyncio.run(exercise())


@pg
def test_an_order_keeps_its_discount_and_its_use_until_cancelled(
    order_runtime_store, quote_payload, create_payload
):
    async def exercise():
        async with Harness(order_runtime_store, quote_payload) as h:
            await h.coupon(code="SALE10", percentOff=10)  # one use per customer by default

            stale = await h.order(create_payload, "SALE10", "30000")
            assert stale.status_code == 409 and stale.json()["code"] == "PRICE_CHANGED"
            fresh = stale.json()["details"]["quote"]
            assert fresh["discountAmount"] == "40000" and fresh["totalAmount"] == "390000"
            missing = await h.client.post(
                "/api/v1/orders",
                json=create_payload,
                headers={"Idempotency-Key": uuid4().hex},
            )
            assert missing.status_code == 202  # no code: the order simply has no discount

            accepted = await h.order(create_payload, "sale10", "40000", key="with-code")
            assert accepted.status_code == 202, accepted.text
            order_id = accepted.json()["orderId"]
            async with order_runtime_store["sessions"]() as session:
                record = await session.get(OrderRecord, UUID(order_id))
                assert record.coupon_code == "SALE10" and record.discount_amount == 40000
                assert record.subtotal_amount == 400000 and record.total_amount == 390000
                event = await session.scalar(
                    select(OutboxMessage).where(
                        OutboxMessage.aggregate_id == UUID(order_id),
                        OutboxMessage.message_type == "OrderStatusChanged",
                    )
                )
                assert event.payload["totalAmount"] == "390000"
            detail = await h.client.get(f"/api/v1/orders/{order_id}")
            assert detail.json()["discountAmount"] == "40000"
            assert detail.json()["couponCode"] == "SALE10"
            assert detail.json()["totalAmount"] == "390000"

            again = await h.order(create_payload, "SALE10", "40000")
            assert again.status_code == 409 and again.json()["code"] == "COUPON_LIMIT_REACHED"
            assert (await h.quote("SALE10")).json()["code"] == "COUPON_LIMIT_REACHED"
            h.actor = BOB
            assert (await h.quote("SALE10")).status_code == 200  # the limit is per customer
            h.actor = ALICE

            # A replay answers from the stored receipt, even after the code is switched off.
            await h.shift_coupon("SALE10", is_active=False)
            replay = await h.order(create_payload, "sale10", "40000", key="with-code")
            assert replay.status_code == 202 and replay.json() == accepted.json()
            await h.shift_coupon("SALE10", is_active=True)

            await h.set_status(order_id, OrderStatus.CANCELLED)
            assert (await h.quote("SALE10")).status_code == 200  # the use came back
            listed = await h.as_admin("GET", "/api/v1/admin/coupons")
            assert listed.json()["items"][0]["usedCount"] == 0

    asyncio.run(exercise())


@pg
def test_the_last_use_goes_to_one_of_two_simultaneous_orders(
    order_runtime_store, quote_payload, create_payload
):
    async def exercise():
        async with Harness(order_runtime_store, quote_payload) as h:
            await h.coupon(code="LAST1", amountOff="50000", usageLimit=1, perCustomerLimit=None)
            first = Harness(order_runtime_store, quote_payload)
            second = Harness(order_runtime_store, quote_payload)
            first.actor, second.actor = ALICE, BOB
            async with first, second:
                results = await asyncio.gather(
                    first.order(create_payload, "LAST1", "50000"),
                    second.order(create_payload, "LAST1", "50000"),
                )
            codes = sorted(
                response.json().get("code", str(response.status_code)) for response in results
            )
            assert codes == ["202", "COUPON_USED_UP"], [r.text for r in results]
            listed = await h.as_admin("GET", "/api/v1/admin/coupons")
            assert listed.json()["items"][0]["usedCount"] == 1

    asyncio.run(exercise())


@pg
def test_admin_creates_lists_and_edits_codes(order_runtime_store, quote_payload):
    async def exercise():
        async with Harness(order_runtime_store, quote_payload) as h:
            created = await h.coupon(code="welcome", percentOff=15, description="  Khách mới ")
            assert created["code"] == "WELCOME" and created["description"] == "Khách mới"
            assert created["perCustomerLimit"] == 1 and created["usedCount"] == 0
            assert created["isActive"] is True and created["endsAt"] is None
            duplicate = await h.as_admin(
                "POST", "/api/v1/admin/coupons", json={"code": "WELCOME", "amountOff": "1000"}
            )
            assert duplicate.status_code == 409 and duplicate.json()["code"] == "CONFLICT"
            customer = await h.client.get("/api/v1/admin/coupons")
            assert customer.status_code == 403

            path = f"/api/v1/admin/coupons/{created['id']}"
            ends = (datetime.now(UTC) + timedelta(days=7)).replace(microsecond=0)
            edited = await h.as_admin(
                "PATCH",
                path,
                json={
                    "expectedVersion": 0,
                    "percentOff": 20,
                    "endsAt": ends.isoformat(),
                    "usageLimit": 100,
                },
            )
            assert edited.status_code == 200, edited.text
            assert edited.json()["percentOff"] == 20 and edited.json()["version"] == 1
            assert edited.json()["usageLimit"] == 100
            stale = await h.as_admin("PATCH", path, json={"expectedVersion": 0, "isActive": False})
            assert stale.status_code == 409 and stale.json()["code"] == "CONFLICT"
            kind = await h.as_admin("PATCH", path, json={"expectedVersion": 1, "amountOff": "1000"})
            assert kind.status_code == 400
            cleared = await h.as_admin(
                "PATCH", path, json={"expectedVersion": 1, "endsAt": None, "usageLimit": None}
            )
            assert cleared.json()["endsAt"] is None and cleared.json()["usageLimit"] is None
            missing = await h.as_admin(
                "PATCH",
                f"/api/v1/admin/coupons/{uuid4()}",
                json={"expectedVersion": 0, "isActive": False},
            )
            assert missing.status_code == 404
            listed = await h.as_admin("GET", "/api/v1/admin/coupons")
            assert [item["code"] for item in listed.json()["items"]] == ["WELCOME"]

    asyncio.run(exercise())


@pg
def test_migration_names_match_the_models(order_runtime_store):
    """The migration writes constraints by hand; their names must be the models' names."""

    async def exercise():
        async with order_runtime_store["engine"].connect() as connection:
            rows = await connection.execute(
                text(
                    "SELECT conrelid::regclass::text, conname FROM pg_constraint"
                    " WHERE connamespace = 'commerce_orders'::regnamespace"
                    " AND conrelid::regclass::text IN"
                    " ('commerce_orders.coupons', 'commerce_orders.orders')"
                )
            )
            actual = {name for _, name in rows}
            indexes = await connection.execute(
                text(
                    "SELECT indexname FROM pg_indexes WHERE schemaname = 'commerce_orders'"
                    " AND tablename IN ('coupons', 'orders')"
                )
            )
            actual_indexes = {name for (name,) in indexes}
        for table in ("coupons", "orders"):
            model = Base.metadata.tables[f"commerce_orders.{table}"]
            expected = {constraint.name for constraint in model.constraints}
            assert expected <= actual, expected - actual
            assert {index.name for index in model.indexes} <= actual_indexes

    asyncio.run(exercise())


@pg
def test_gateway_forwards_the_coupon_routes(order_runtime_store, quote_payload):
    from commerce_gateway.main import create_app as create_gateway
    from commerce_gateway.settings import Settings as GatewaySettings

    async def exercise():
        h = Harness(order_runtime_store, quote_payload)
        gateway = create_gateway(
            GatewaySettings(app_env="test"), order_transport=httpx.ASGITransport(h.app)
        )
        async with (
            h,
            gateway.router.lifespan_context(gateway),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(gateway), base_url="http://gateway.test"
            ) as client,
        ):
            auth = {"Authorization": "Bearer test-only-dependency-override"}
            h.actor = ADMIN
            created = await client.post(
                "/api/v1/admin/coupons",
                json={"code": "GATE", "amountOff": "20000", "minSubtotalAmount": "900000"},
                headers=auth,
            )
            assert created.status_code == 201, created.text
            assert created.headers["cache-control"] == "no-store"
            edited = await client.patch(
                f"/api/v1/admin/coupons/{created.json()['id']}",
                json={"expectedVersion": 0, "description": "qua gateway"},
                headers=auth,
            )
            assert edited.status_code == 200 and edited.json()["description"] == "qua gateway"
            listed = await client.get("/api/v1/admin/coupons", headers=auth)
            assert [item["code"] for item in listed.json()["items"]] == ["GATE"]
            h.actor = ALICE
            refused = await client.post(
                "/api/v1/orders/quote",
                json={
                    "items": [{"productId": CatalogStubProduct.id, "quantity": 1}],
                    "couponCode": "gate",
                },
                headers=auth,
            )
            assert refused.status_code == 409
            assert refused.json()["code"] == "COUPON_MIN_SUBTOTAL"
            assert refused.json()["details"] == {"minSubtotalAmount": "900000"}

    asyncio.run(exercise())
