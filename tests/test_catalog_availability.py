"""Catalog decorates product pages with Inventory availability, never failing on it."""

import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from commerce_catalog import service
from commerce_catalog.main import create_app
from commerce_catalog.models import Product
from commerce_catalog.settings import Settings

TOKEN = "catalog-to-inventory-secret"
ADMIN = {"Authorization": "Bearer admin-token"}
IN_STOCK, EMPTY, UNSTOCKED = uuid4(), uuid4(), uuid4()


def _product(product_id: UUID) -> Product:
    now = datetime.now(UTC)
    return Product(
        id=product_id,
        sku=f"SKU-{product_id.hex[:8]}",
        slug=f"p-{product_id.hex[:8]}",
        name="Availability test",
        category_id=uuid4(),
        description="",
        specifications={},
        price_amount=1000,
        currency="VND",
        status="ACTIVE",
        version=0,
        images=[],
        created_at=now,
        updated_at=now,
    )


class Upstreams:
    """Identity says ADMIN; Inventory answers per the configured behaviour."""

    def __init__(self, inventory: Callable[[httpx.Request], httpx.Response]) -> None:
        self.inventory = inventory
        self.inventory_requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/users/me":
            return httpx.Response(
                200, json={"id": str(uuid4()), "role": "ADMIN", "status": "ACTIVE"}
            )
        if request.url.port == 3003:
            self.inventory_requests.append(request)
            return self.inventory(request)
        return httpx.Response(404)


def stock_answer(request: httpx.Request) -> httpx.Response:
    asked = json.loads(request.content)["productIds"]
    known = {str(IN_STOCK): (True, 7), str(EMPTY): (True, 0)}
    return httpx.Response(
        200,
        json={
            "items": [
                {
                    "productId": pid,
                    "stocked": known.get(pid, (False, 0))[0],
                    "availableQuantity": known.get(pid, (False, 0))[1],
                }
                for pid in asked
            ]
        },
    )


@pytest.fixture
def fake_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    products = {pid: _product(pid) for pid in (IN_STOCK, EMPTY, UNSTOCKED)}

    @asynccontextmanager
    async def no_db(_request: Any) -> AsyncIterator[None]:
        yield None

    async def list_products(_s: Any, **kw: Any) -> service.Page[service.ProductOut]:
        items = [service.product_view(p, datetime.now(UTC)) for p in products.values()]
        return service.Page(items=items, page=1, page_size=kw["page_size"], total=len(items))

    async def get_product(_s: Any, product_id: UUID, *, admin: bool) -> service.ProductOut:
        return service.product_view(products[product_id], datetime.now(UTC))

    monkeypatch.setattr("commerce_catalog.api.open_db_session", no_db)
    monkeypatch.setattr(service, "list_products", list_products)
    monkeypatch.setattr(service, "get_product", get_product)


def client(upstreams: Upstreams, token: str | None = TOKEN) -> TestClient:
    settings = Settings(
        _env_file=None,
        inventory_service_token=SecretStr(token) if token is not None else None,
    )
    return TestClient(create_app(settings, transport=httpx.MockTransport(upstreams)))


def availability(response: httpx.Response) -> dict[str, str]:
    body = response.json()
    items = body["items"] if "items" in body else [body]
    return {item["id"]: item["availability"] for item in items}


@pytest.mark.usefixtures("fake_catalog")
def test_public_and_admin_pages_map_inventory_answers() -> None:
    upstreams = Upstreams(stock_answer)
    expected = {str(IN_STOCK): "IN_STOCK", str(EMPTY): "OUT_OF_STOCK", str(UNSTOCKED): "UNKNOWN"}
    with client(upstreams) as c:
        assert availability(c.get("/api/v1/products")) == expected
        assert availability(c.get("/api/v1/admin/products", headers=ADMIN)) == expected
        assert availability(c.get(f"/api/v1/products/{EMPTY}")) == {str(EMPTY): "OUT_OF_STOCK"}
        assert availability(c.get(f"/api/v1/admin/products/{IN_STOCK}", headers=ADMIN)) == {
            str(IN_STOCK): "IN_STOCK"
        }
    sent = upstreams.inventory_requests[0]
    assert sent.url.path == "/internal/availability/batch"
    assert sent.headers["authorization"] == f"Bearer {TOKEN}"
    assert sent.headers["x-request-id"]
    assert sorted(json.loads(sent.content)["productIds"]) == sorted(expected)


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow inventory", request=request)


@pytest.mark.usefixtures("fake_catalog")
@pytest.mark.parametrize(
    "inventory",
    [
        _timeout,
        lambda _r: httpx.Response(503, json={"code": "DEPENDENCY_UNAVAILABLE"}),
        lambda _r: httpx.Response(401, json={"code": "AUTH_INVALID"}),
        lambda _r: httpx.Response(200, text="not-json"),
        lambda _r: httpx.Response(200, json={"items": [{"productId": "nope"}]}),
    ],
)
def test_inventory_failures_leave_products_unknown(
    inventory: Callable[[httpx.Request], httpx.Response],
) -> None:
    with client(Upstreams(inventory)) as c:
        response = c.get("/api/v1/products")
        assert response.status_code == 200
        assert set(availability(response).values()) == {"UNKNOWN"}
        detail = c.get(f"/api/v1/products/{IN_STOCK}")
        assert detail.status_code == 200
        assert detail.json()["availability"] == "UNKNOWN"


@pytest.mark.usefixtures("fake_catalog")
@pytest.mark.parametrize("token", [None, "  "])
def test_without_inventory_token_catalog_does_not_call_inventory(token: str | None) -> None:
    upstreams = Upstreams(stock_answer)
    with client(upstreams, token=token) as c:
        assert set(availability(c.get("/api/v1/products")).values()) == {"UNKNOWN"}
    assert not upstreams.inventory_requests


@pytest.mark.usefixtures("fake_catalog")
def test_answers_for_products_not_asked_about_are_ignored() -> None:
    stranger = str(uuid4())

    def extra(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"items": [{"productId": stranger, "stocked": True, "availableQuantity": 1}]}
        )

    with client(Upstreams(extra)) as c:
        found = availability(c.get("/api/v1/products"))
    assert stranger not in found
    assert set(found.values()) == {"UNKNOWN"}


@pytest.mark.parametrize("origin", ["http://remote.example", "https://example.com/path"])
def test_inventory_origin_is_restricted(origin: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, inventory_base_url=origin)
    Settings(_env_file=None, inventory_base_url="http://inventory-service:3003")


def test_pages_above_fifty_products_are_split_into_inventory_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    many = [_product(uuid4()) for _ in range(75)]

    @asynccontextmanager
    async def no_db(_request: Any) -> AsyncIterator[None]:
        yield None

    async def list_products(_s: Any, **kw: Any) -> service.Page[service.ProductOut]:
        items = [service.product_view(p, datetime.now(UTC)) for p in many]
        return service.Page(items=items, page=1, page_size=kw["page_size"], total=len(items))

    monkeypatch.setattr("commerce_catalog.api.open_db_session", no_db)
    monkeypatch.setattr(service, "list_products", list_products)

    def all_stocked(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)["productIds"]
        assert len(asked) <= 50
        return httpx.Response(
            200,
            json={
                "items": [{"productId": p, "stocked": True, "availableQuantity": 2} for p in asked]
            },
        )

    upstreams = Upstreams(all_stocked)
    with client(upstreams) as c:
        found = availability(c.get("/api/v1/products", params={"pageSize": 100}))
    assert len(upstreams.inventory_requests) == 2
    assert len(found) == 75 and set(found.values()) == {"IN_STOCK"}
