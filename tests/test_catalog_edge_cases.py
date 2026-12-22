"""Extended unit and gateway-proxy edge-case tests for Catalog public/admin routes."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_catalog_api import (
    HEADERS_ADMIN,
    IdentityMock,
    make_valid_jpeg,
    make_valid_png,
    make_valid_webp,
)

from commerce_backend_common.errors import ServiceError
from commerce_catalog import service
from commerce_catalog.main import create_app
from commerce_catalog.models import Product
from commerce_catalog.pricing import DISPLAY_WINDOW, shown_reference
from commerce_catalog.schemas import MAX_BIGINT
from commerce_catalog.settings import Settings
from commerce_gateway.main import create_app as create_gateway_app
from commerce_gateway.settings import Settings as GatewaySettings


def test_parse_spec_filters_trims_deduplicates_and_preserves_inner_colons() -> None:
    assert service.parse_spec_filters(None) == {}
    assert service.parse_spec_filters([]) == {}

    parsed = service.parse_spec_filters(
        [
            "  Hãng : Keychron ",
            "Hãng:Logitech",
            "Hãng:Keychron",
            "Tỉ lệ:16:9",
        ]
    )
    assert parsed == {"Hãng": ["Keychron", "Logitech"], "Tỉ lệ": ["16:9"]}


@pytest.mark.parametrize(
    "raw",
    [
        ["KhongCoDauHaiCham"],
        [":GiaTri"],
        ["Khoa:"],
        ["   :   "],
        [f"{'k' * 101}:ok"],
        [f"key:{'v' * 501}"],
        [f"k{i}:v" for i in range(service.SPEC_FILTERS_MAX + 1)],
    ],
)
def test_parse_spec_filters_rejects_malformed_and_excessive_inputs(raw: list[str]) -> None:
    with pytest.raises(ServiceError) as exc_info:
        service.parse_spec_filters(raw)
    assert exc_info.value.status == 400
    assert exc_info.value.code == "VALIDATION_ERROR"


def test_parse_price_query_boundaries() -> None:
    assert service.parse_price_query(None, None) == (None, None)
    assert service.parse_price_query("0", "0") == (0, 0)
    assert service.parse_price_query("100000", "500000") == (100_000, 500_000)
    assert service.parse_price_query(str(MAX_BIGINT), str(MAX_BIGINT)) == (MAX_BIGINT, MAX_BIGINT)

    with pytest.raises(ServiceError) as inverted:
        service.parse_price_query("500001", "500000")
    assert inverted.value.status == 400
    assert inverted.value.code == "VALIDATION_ERROR"

    with pytest.raises(ServiceError) as too_large:
        service.parse_price_query(str(MAX_BIGINT + 1), None)
    assert too_large.value.status == 400

    with pytest.raises(ServiceError) as max_too_large:
        service.parse_price_query(None, str(MAX_BIGINT + 1))
    assert max_too_large.value.status == 400


def test_shown_reference_respects_display_window_boundary() -> None:
    started = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
    product = Product(
        id=uuid4(),
        category_id=uuid4(),
        sku="KB-REF-1",
        slug="kb-ref-1",
        name="Bàn phím giảm giá",
        price_amount=800_000,
        compare_at_price_amount=1_000_000,
        price_started_at=started,
    )

    just_before = started + DISPLAY_WINDOW - timedelta(seconds=1)
    assert shown_reference(product, just_before) == (1_000_000, started + DISPLAY_WINDOW)

    at_expiry = started + DISPLAY_WINDOW
    assert shown_reference(product, at_expiry) is None

    product.compare_at_price_amount = None
    assert shown_reference(product, started) is None


@pytest.mark.parametrize(
    "bad_slug",
    ["Upper", "snake_case", "double--dash", "-leading", "trailing-", "a" * 181],
)
def test_public_slug_endpoint_rejects_invalid_slug_format(bad_slug: str) -> None:
    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(IdentityMock()))
    with TestClient(app) as client:
        response = client.get(f"/api/v1/products/by-slug/{bad_slug}")
        assert response.status_code == 400
        assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "params",
    [
        {"page": "0"},
        {"pageSize": "0"},
        {"pageSize": "101"},
        {"minPrice": "-1"},
        {"maxPrice": "abc"},
        {"featured": "maybe"},
        {"sort": "UNKNOWN_SORT"},
    ],
)
def test_public_product_listing_rejects_invalid_query_parameters(params: dict[str, str]) -> None:
    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(IdentityMock()))
    with TestClient(app) as client:
        response = client.get("/api/v1/products", params=params)
        assert response.status_code == 400
        assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("limit", ["0", "9", "abc"])
def test_related_products_rejects_invalid_limit(limit: str) -> None:
    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(IdentityMock()))
    with TestClient(app) as client:
        response = client.get(f"/api/v1/products/{uuid4()}/related", params={"limit": limit})
        assert response.status_code == 400
        assert response.json()["code"] == "VALIDATION_ERROR"


def test_suggest_endpoint_returns_empty_for_blank_query_without_database() -> None:
    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(IdentityMock()))
    with TestClient(app) as client:
        for params in ({}, {"q": ""}, {"q": "   "}):
            response = client.get("/api/v1/products/suggest", params=params)
            assert response.status_code == 200
            assert response.json() == {"items": []}


def test_catalog_image_serving_returns_exact_bytes_and_mime_types(tmp_path: Path) -> None:
    product_id = uuid4()
    folder = tmp_path / str(product_id)
    folder.mkdir(parents=True)
    files = {
        f"{uuid4()}.png": (make_valid_png(), "image/png"),
        f"{uuid4()}.jpg": (make_valid_jpeg(), "image/jpeg"),
        f"{uuid4()}.webp": (make_valid_webp(), "image/webp"),
    }
    for name, (payload, _) in files.items():
        (folder / name).write_bytes(payload)

    app = create_app(
        Settings(_env_file=None, catalog_storage_dir=tmp_path),
        transport=httpx.MockTransport(IdentityMock()),
    )
    with TestClient(app) as client:
        for name, (payload, mime) in files.items():
            response = client.get(f"/api/v1/catalog/images/{product_id}/{name}")
            assert response.status_code == 200
            assert response.headers["content-type"].startswith(mime)
            assert response.content == payload


def test_admin_and_internal_routes_enforce_rbac_and_service_secret() -> None:
    customer_id = IdentityMock()
    customer_id.role = "CUSTOMER"
    app = create_app(
        Settings(_env_file=None, catalog_service_token=SecretStr("top-secret-token")),
        transport=httpx.MockTransport(customer_id),
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/admin/products", headers=HEADERS_ADMIN).status_code == 403
        assert (
            client.post("/internal/products/batch", json={"productIds": [str(uuid4())]}).status_code
            == 401
        )
        assert (
            client.post(
                "/internal/products/batch",
                json={"productIds": [str(uuid4())]},
                headers={"Authorization": "Bearer wrong-token"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/internal/products/batch",
                json={"productIds": [str(uuid4()) for _ in range(101)]},
                headers={"Authorization": "Bearer top-secret-token"},
            ).status_code
            == 400
        )


def test_gateway_catalog_proxy_preserves_repeated_spec_params_and_validates_image_name() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/api/v1/products":
            return httpx.Response(200, json={"items": [], "page": 1, "pageSize": 20, "total": 0})
        if request.url.path == "/api/v1/products/facets":
            return httpx.Response(200, json={"facets": []})
        if request.url.path.startswith("/api/v1/products/by-slug/"):
            return httpx.Response(
                404, json={"code": "NOT_FOUND", "message": "Product not found", "requestId": "req"}
            )
        return httpx.Response(500, text="internal traceback should not leak")

    gw_app = create_gateway_app(
        GatewaySettings(_env_file=None),
        transport=httpx.MockTransport(handler),
    )
    with TestClient(gw_app) as client:
        res = client.get(
            "/api/v1/products",
            params=[("spec", "Hãng:Keychron"), ("spec", "Hãng:Logitech")],
        )
        assert res.status_code == 200
        assert seen[-1].url.params.get_list("spec") == ["Hãng:Keychron", "Hãng:Logitech"]

        facets = client.get("/api/v1/products/facets", params={"categoryId": str(uuid4())})
        assert facets.status_code == 200
        assert facets.json() == {"facets": []}

        # Invalid slug is blocked at the gateway before reaching Catalog.
        before = len(seen)
        assert client.get("/api/v1/products/by-slug/Bad_Slug").status_code == 400
        assert len(seen) == before

        # Non-UUID image filename is rejected at the gateway with 404.
        assert client.get(f"/api/v1/catalog/images/{uuid4()}/not-a-uuid.png").status_code == 404
        assert len(seen) == before

        # Upstream 500 is sanitized into 503 DEPENDENCY_UNAVAILABLE.
        broken = client.get("/api/v1/products/suggest", params={"q": "ban phim"})
        assert broken.status_code == 503
        assert broken.json()["code"] == "DEPENDENCY_UNAVAILABLE"
        assert "traceback" not in broken.text
