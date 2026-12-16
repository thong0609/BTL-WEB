"""Demo seed: data matches the service schemas, re-runs add nothing, dry run writes nothing."""

import importlib
import json
import sys
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest

from commerce_catalog.schemas import CategoryInput, ProductInput
from commerce_identity.addresses import AddressInput
from commerce_inventory.schemas import StockAdjustment
from commerce_order.api.schemas import CouponInput, QuoteInput, RecipientInput

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
seed = importlib.import_module("seed_demo")

ADMIN = ("admin@example.test", "admin-password")


class FakeShop:
    """Just enough Identity, Catalog, Inventory and Order behaviour for the seed."""

    def __init__(self) -> None:
        self.users: dict[str, str] = {ADMIN[0]: ADMIN[1]}
        self.categories: list[dict[str, Any]] = []
        self.products: list[dict[str, Any]] = []
        self.stock: dict[str, dict[str, Any]] = {}
        self.writes: list[str] = []
        self.coupons: list[dict[str, Any]] = []
        self.addresses: dict[str, list[dict[str, Any]]] = {}
        self.order_status = "PROCESSING"
        self.verified: set[str] = set()

    def page(self, request: httpx.Request, items: list[dict[str, Any]]) -> httpx.Response:
        page = int(request.url.params.get("page", 1))
        size = int(request.url.params.get("pageSize", 20))
        chunk = items[(page - 1) * size : page * size]
        return httpx.Response(
            200, json={"items": chunk, "page": page, "pageSize": size, "total": len(items)}
        )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        json_body = request.headers.get("content-type", "").startswith("application/json")
        body = json.loads(request.content) if request.content and json_body else {}
        if method != "GET":
            self.writes.append(path)
            assert request.headers["origin"] == seed.ORIGIN
        if path == "/api/v1/auth/login":
            if self.users.get(body["email"]) != body["password"]:
                return httpx.Response(401, json={"code": "AUTH_INVALID"})
            return httpx.Response(200, json={"accessToken": f"token:{body['email']}"})
        if path == "/api/v1/auth/register":
            if body["email"] in self.users:
                return httpx.Response(409, json={"code": "CONFLICT"})
            self.users[body["email"]] = body["password"]
            return httpx.Response(201, json={"id": str(uuid.uuid4())})
        assert request.headers["authorization"].startswith("Bearer token:")
        if path == "/api/v1/admin/categories":
            if method == "GET":
                return self.page(request, self.categories)
            item = {"id": str(uuid.uuid4()), **body}
            self.categories.append(item)
            return httpx.Response(201, json=item)
        if path == "/api/v1/admin/products":
            if method == "GET":
                return self.page(request, self.products)
            assert all(p["sku"] != body["sku"] for p in self.products)
            item = {"id": str(uuid.uuid4()), "version": 0, **body}
            self.products.append(item)
            return httpx.Response(201, json=item)
        if path.startswith("/api/v1/admin/products/") and path.endswith("/images"):
            assert request.headers["content-type"].startswith("multipart/form-data")
            product = next(p for p in self.products if p["id"] == path.split("/")[-2])
            assert len(product.setdefault("images", [])) < 5
            assert b"\xff\xd8\xff" in request.content  # a JPEG
            image = {"id": str(uuid.uuid4()), "url": "/x.jpg", "altText": None, "sortOrder": 0}
            product["images"].append(image)
            return httpx.Response(201, json=image)
        if path == "/api/v1/admin/inventory":
            return self.page(request, list(self.stock.values()))
        if path == "/api/v1/admin/inventory/items":
            assert request.headers["idempotency-key"]
            # Like the real service: an already tracked product answers 201 with its stock.
            item = self.stock.setdefault(
                body["productId"],
                {"productId": body["productId"], "onHandQuantity": 0, "version": 0},
            )
            return httpx.Response(201, json=item)
        if path == "/api/v1/admin/inventory/adjustments":
            item = self.stock[body["productId"]]
            assert body["expectedVersion"] == item["version"]
            item["onHandQuantity"] += body["delta"]
            item["version"] += 1
            return httpx.Response(200, json=item)
        if path == "/api/v1/admin/users/email-verification":
            assert request.headers["authorization"] == f"Bearer token:{ADMIN[0]}"
            assert body["email"] in self.users
            self.verified.add(body["email"])
            return httpx.Response(204)
        if path == "/api/v1/users/me/addresses":
            book = self.addresses.setdefault(request.headers["authorization"], [])
            if method == "GET":
                return httpx.Response(200, json={"items": book, "limit": 10})
            AddressInput.model_validate(body)
            book.append(body)
            return httpx.Response(201, json=body)
        if path == "/api/v1/admin/coupons":
            if method == "GET":
                return httpx.Response(200, json={"items": self.coupons})
            if any(c["code"] == body["code"] for c in self.coupons):
                return httpx.Response(409, json={"code": "CONFLICT"})
            self.coupons.append(body)
            return httpx.Response(201, json=body)
        if path == "/api/v1/orders/quote":
            # The fee is quoted for the customer's province, as the order will be.
            assert QuoteInput.model_validate(body).province_code is not None
            items = [
                {**line, "unitPriceAmount": "1000", "catalogVersion": 0} for line in body["items"]
            ]
            return httpx.Response(200, json={"items": items, "shippingFeeAmount": "30000"})
        if path == "/api/v1/orders":
            # Order refuses unverified customers (DEC-33).
            assert request.headers["authorization"].removeprefix("Bearer token:") in self.verified
            return httpx.Response(202, json={"orderId": str(uuid.uuid4())})
        if path.startswith("/api/v1/admin/orders/"):
            return httpx.Response(
                200,
                json={
                    "orderNumber": "ABCDEF123456",
                    "status": self.order_status,
                    "workflow": {"state": "WAITING"},
                },
            )
        return httpx.Response(404, json={"code": "NOT_FOUND"})


def api_for(shop: FakeShop) -> Any:
    return seed.Api(seed.Urls(), transport=httpx.MockTransport(shop))


def test_seed_data_passes_the_services_own_validation():
    skus = [p.sku for p in seed.PRODUCTS]
    assert len(skus) == len(set(skus))
    assert len({p.slug for p in seed.PRODUCTS}) == len(skus)
    slugs = {c.slug for c in seed.CATEGORIES}
    for category in seed.CATEGORIES:
        CategoryInput(name=category.name, slug=category.slug, description=category.description)
    for product in seed.PRODUCTS:
        assert product.category in slugs
        ProductInput(
            sku=product.sku,
            slug=product.slug,
            name=product.name,
            category_id=uuid.uuid4(),
            description=product.description,
            specifications=product.specifications,
            price_amount=product.price,
            status=product.status,
        )
        StockAdjustment(
            product_id=uuid.uuid4(),
            delta=max(product.stock, 1),
            reason=seed.STOCK_REASON,
            expected_version=0,
        )
    by_sku = {p.sku: p for p in seed.PRODUCTS}
    wanted: dict[str, int] = {}
    for plan in seed.ORDER_PLANS:
        assert 0 <= plan.customer < len(seed.CUSTOMERS)
        for sku, quantity in plan.lines:
            assert by_sku[sku].status == "ACTIVE"
            wanted[sku] = wanted.get(sku, 0) + quantity
    assert all(by_sku[sku].stock >= n for sku, n in wanted.items())
    for customer in seed.CUSTOMERS:  # every demo address is a ward of its province
        RecipientInput.model_validate(customer.recipient())
    for coupon in seed.COUPONS:
        assert CouponInput.model_validate(coupon).code == coupon["code"]
    for product in seed.PRODUCTS:  # every product has its picture, small enough to upload
        picture = seed.IMAGES_DIR / f"{product.slug}.jpg"
        assert picture.is_file(), picture.name
        assert picture.read_bytes()[:3] == b"\xff\xd8\xff"
        assert picture.stat().st_size < 1024 * 1024


def test_apply_twice_creates_everything_once_and_never_restocks(tmp_path):
    shop = FakeShop()
    accounts = tmp_path / "accounts.json"
    accounts.write_text(json.dumps({"admin": {"note": "kept"}}), encoding="utf-8")
    first = seed.run(
        api_for(shop), *ADMIN, with_orders=False, accounts_file=accounts, log=lambda _m: None
    )
    stocked = [p for p in seed.PRODUCTS if p.status != "DRAFT"]
    assert first.created == {
        "categories": len(seed.CATEGORIES),
        "products": len(seed.PRODUCTS),
        "images": len(seed.PRODUCTS),
        "stock items": len(stocked),
        "coupons": len(seed.COUPONS),
        "customers": len(seed.CUSTOMERS),
        "addresses": len(seed.CUSTOMERS),
    }
    assert all(len(book) == 1 for book in shop.addresses.values())
    assert [c["code"] for c in shop.coupons] == ["CHAOBAN", "GIAM50K"]
    quantities = {p["productId"]: p["onHandQuantity"] for p in shop.stock.values()}
    saved = json.loads(accounts.read_text(encoding="utf-8"))
    assert saved["admin"] == {"note": "kept"}
    assert [c["email"] for c in saved["customers"]] == [c.email for c in seed.CUSTOMERS]
    assert all(shop.users[c["email"]] == c["password"] for c in saved["customers"])

    shop.writes.clear()
    second = seed.run(
        api_for(shop), *ADMIN, with_orders=False, accounts_file=accounts, log=lambda _m: None
    )
    assert second.created == {}
    assert [w for w in shop.writes if w != "/api/v1/auth/login"] == []
    assert {p["productId"]: p["onHandQuantity"] for p in shop.stock.values()} == quantities


def test_existing_customer_with_unknown_password_is_skipped_not_overwritten(tmp_path):
    shop = FakeShop()
    shop.users[seed.CUSTOMERS[0].email] = "someone-elses-password"
    messages: list[str] = []
    seed.run(
        api_for(shop),
        *ADMIN,
        with_orders=False,
        accounts_file=tmp_path / "a.json",
        log=messages.append,
    )
    saved = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))["customers"]
    assert seed.CUSTOMERS[0].email not in {c["email"] for c in saved}
    assert shop.users[seed.CUSTOMERS[0].email] == "someone-elses-password"
    assert any("unknown password" in m for m in messages)


def test_orders_that_never_progress_point_at_the_workers(tmp_path):
    shop = FakeShop()
    api = api_for(shop)
    report = seed.run(
        api, *ADMIN, with_orders=False, accounts_file=tmp_path / "a.json", log=lambda _m: None
    )
    assert report.created["customers"] == len(seed.CUSTOMERS)
    products = {p["sku"]: p["id"] for p in shop.products}
    customers = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))["customers"]
    with pytest.raises(seed.SeedError, match="workers"):
        seed.seed_orders(
            api,
            "token:admin",
            products,
            customers,
            seed.Report(),
            lambda _m: None,
            wait_seconds=0,
            poll_seconds=0,
        )


def test_wrong_admin_password_stops_with_a_readable_error(tmp_path):
    with pytest.raises(seed.SeedError, match="401 AUTH_INVALID"):
        seed.run(
            api_for(FakeShop()),
            ADMIN[0],
            "wrong",
            with_orders=False,
            accounts_file=tmp_path / "a.json",
            log=lambda _m: None,
        )


def test_dry_run_writes_nothing_and_asks_for_no_password(monkeypatch, capsys):
    def no_prompt(_prompt: str) -> str:
        raise AssertionError("dry run must not prompt")

    monkeypatch.setattr(seed.getpass, "getpass", no_prompt)
    monkeypatch.setattr(seed.Api, "__init__", lambda *a, **k: pytest.fail("no client in dry run"))
    assert seed.main(["--admin-email", ADMIN[0], "--with-orders"]) == 0
    out = capsys.readouterr().out
    assert "Dry run" in out and f"{len(seed.ORDER_PLANS)} orders" in out


def test_a_product_that_already_has_a_picture_keeps_it(tmp_path):
    shop = FakeShop()
    seed.run(api_for(shop), *ADMIN, with_orders=False, accounts_file=tmp_path / "a.json", log=print)
    shop.products[0]["images"] = [{"id": "admin-photo"}]
    shop.products[1]["images"] = []
    shop.writes.clear()
    report = seed.run(
        api_for(shop), *ADMIN, with_orders=False, accounts_file=tmp_path / "a.json", log=print
    )
    assert report.created == {"images": 1}
    assert shop.products[0]["images"] == [{"id": "admin-photo"}]
