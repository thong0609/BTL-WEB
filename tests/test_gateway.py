from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from commerce_gateway.main import create_app
from commerce_gateway.settings import Settings


@pytest.mark.parametrize(
    "method,path,status",
    [
        ("GET", "?lowStock=true&pageSize=1", 200),
        ("POST", "/items", 201),
        ("POST", "/adjustments", 409),
        ("GET", f"/{uuid4()}/movements", 200),
    ],
)
def test_inventory_forwarding(method, path, status):
    seen = []

    def upstream(request):
        seen.append(request)
        return httpx.Response(status, json={"example": "upstream-result"})

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        response = client.request(
            method,
            "/api/v1/admin/inventory" + path,
            json={"delta": 3},
            headers={
                "Authorization": "Bearer admin",
                "Idempotency-Key": "stable-key",
                "X-User-Role": "ADMIN",
                "Cookie": "private-cookie=secret",
            },
        )
        assert response.status_code == status
        assert response.json() == {"example": "upstream-result"}
    assert app.state.inventory_client.is_closed
    request = seen[0]
    assert request.url.host == "127.0.0.1" and request.url.port == 3003
    assert request.headers["authorization"] == "Bearer admin"
    assert request.headers["idempotency-key"] == "stable-key"
    assert "x-user-role" not in request.headers and "cookie" not in request.headers
    assert request.headers["x-request-id"] == response.headers["x-request-id"]


def test_product_slugs_are_checked_before_reaching_catalog():
    def unexpected(request):
        raise AssertionError("A malformed slug must not reach Catalog")

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(unexpected))
    with TestClient(app) as client:
        for slug in ("Chuot", "chuot_g102", "a--b", "-a", "%2e%2e", "a" * 181):
            assert client.get(f"/api/v1/products/by-slug/{slug}").status_code in {400, 404, 422}


def test_repeated_spec_filters_all_reach_catalog():
    seen = []

    def upstream(request):
        seen.append(request)
        return httpx.Response(200, json={"items": []})

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        query = [("spec", "Kết nối:Bluetooth"), ("spec", "Kết nối:USB"), ("spec", "DPI:1600")]
        assert client.get("/api/v1/products", params=query).status_code == 200
        assert client.get("/api/v1/products/facets", params={"categoryId": "c"}).status_code == 200
    assert seen[0].url.params.get_list("spec") == ["Kết nối:Bluetooth", "Kết nối:USB", "DPI:1600"]
    assert seen[1].url.path == "/api/v1/products/facets"
    assert seen[1].url.params.get("categoryId") == "c"


def test_inventory_gateway_does_not_expose_internal_paths():
    def unexpected(request):
        raise AssertionError("Unknown route must not call an upstream")

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(unexpected))
    with TestClient(app) as client:
        assert client.get("/api/v1/admin/inventory/internal/products/batch").status_code == 404
        assert client.post("/internal/products/batch", json={"productIds": []}).status_code == 404


@pytest.mark.parametrize(
    "method,path,status,expects_auth",
    [
        ("GET", "/api/v1/categories?page=1", 200, False),
        ("GET", "/api/v1/products?q=keyboard", 200, False),
        ("GET", f"/api/v1/products/{uuid4()}", 200, False),
        ("GET", "/api/v1/products/by-slug/chuot-g102", 200, False),
        ("GET", "/api/v1/admin/categories", 200, True),
        ("POST", "/api/v1/admin/categories", 201, True),
        ("PATCH", f"/api/v1/admin/categories/{uuid4()}", 200, True),
        ("GET", "/api/v1/admin/products", 200, True),
        ("POST", "/api/v1/admin/products", 201, True),
        ("GET", f"/api/v1/admin/products/{uuid4()}", 200, True),
        ("PATCH", f"/api/v1/admin/products/{uuid4()}", 200, True),
        ("POST", f"/api/v1/admin/products/{uuid4()}/images", 201, True),
        ("DELETE", f"/api/v1/admin/products/{uuid4()}/images/{uuid4()}", 204, True),
    ],
)
def test_catalog_forwarding(method, path, status, expects_auth):
    seen = []

    def upstream(request):
        seen.append(request)
        if status == 204:
            return httpx.Response(204)
        return httpx.Response(status, json={"example": "catalog-result"})

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        response = client.request(
            method,
            path,
            json={"name": "probe"},
            headers={
                "Authorization": "Bearer admin",
                "X-User-Role": "ADMIN",
                "Cookie": "private-cookie=secret",
            },
        )
        assert response.status_code == status
        if status != 204:
            assert response.json() == {"example": "catalog-result"}
    assert app.state.catalog_client.is_closed
    request = seen[0]
    assert request.url.host == "127.0.0.1" and request.url.port == 3002
    if expects_auth:
        assert request.headers["authorization"] == "Bearer admin"
    else:
        assert "authorization" not in request.headers
    assert "x-user-role" not in request.headers and "cookie" not in request.headers
    assert request.headers["x-request-id"] == response.headers["x-request-id"]


def test_payment_forwarding():
    payment_id = uuid4()
    seen = []

    def upstream(request):
        seen.append(request)
        return httpx.Response(200, json={"id": str(payment_id), "method": "PAYOS"})

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        response = client.get(
            f"/api/v1/payments/{payment_id}",
            headers={"Authorization": "Bearer customer"},
        )
        assert response.status_code == 200
        assert response.json()["method"] == "PAYOS"
    assert app.state.payment_client.is_closed
    assert len(seen) == 1
    assert seen[0].url.host == "127.0.0.1" and seen[0].url.port == 3005
    assert seen[0].url.path == f"/api/v1/payments/{payment_id}"
    assert seen[0].headers["authorization"] == "Bearer customer"


def test_fixed_upstream_and_client_cleanup():
    request_id = str(uuid4())
    seen = []

    def upstream(request):
        seen.append(request)
        return httpx.Response(
            200, json={"service": "catalog-service", "status": "alive", "checks": {}}
        )

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/health/catalog?url=http://evil.example",
            headers={
                "X-Request-Id": request_id,
                "Authorization": "Bearer do-not-forward",
            },
        )
        assert response.status_code == 200
        assert response.json()["service"] == "catalog-service"
        assert response.headers["x-request-id"] == request_id
    assert app.state.catalog_client.is_closed
    assert len(seen) == 1
    assert str(seen[0].url) == "http://127.0.0.1:3002/health/live"
    assert seen[0].headers["x-request-id"] == request_id
    assert "authorization" not in seen[0].headers


@pytest.mark.parametrize(
    "failure,status,code",
    [
        ("timeout", 504, "UPSTREAM_TIMEOUT"),
        ("connection", 503, "UPSTREAM_UNAVAILABLE"),
        ("http", 502, "UPSTREAM_ERROR"),
        ("json", 502, "UPSTREAM_INVALID_RESPONSE"),
        ("wrong-service", 502, "UPSTREAM_INVALID_RESPONSE"),
        ("redirect", 502, "UPSTREAM_ERROR"),
    ],
)
def test_upstream_failures_are_sanitized(failure, status, code):
    def upstream(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("secret-upstream", request=request)
        if failure == "connection":
            raise httpx.ConnectError("secret-upstream", request=request)
        if failure == "http":
            return httpx.Response(500, text="secret-upstream")
        if failure == "redirect":
            return httpx.Response(302, headers={"Location": "http://evil.example"})
        if failure == "json":
            return httpx.Response(200, text="secret-upstream")
        return httpx.Response(200, json={"service": "wrong", "status": "alive", "checks": {}})

    app = create_app(Settings(_env_file=None), transport=httpx.MockTransport(upstream))
    with TestClient(app) as client:
        response = client.get("/api/v1/health/catalog")
        assert response.status_code == status
        assert response.json()["code"] == code
        assert "secret-upstream" not in response.text


def test_gateway_to_actual_catalog_asgi():
    from commerce_catalog.main import create_app as create_catalog
    from commerce_catalog.settings import Settings as CatalogSettings

    catalog = create_catalog(CatalogSettings(_env_file=None))
    gateway = create_app(Settings(_env_file=None), transport=httpx.ASGITransport(app=catalog))
    with TestClient(catalog), TestClient(gateway) as client:
        assert client.get("/api/v1/health/catalog").json()["service"] == "catalog-service"
