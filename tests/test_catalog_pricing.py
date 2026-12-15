"""The crossed-out price comes from the price history (``--run-postgres``)."""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_catalog_api import HEADERS_ADMIN, IdentityMock, catalog_database  # noqa: F401

from commerce_catalog.main import create_app
from commerce_catalog.settings import Settings

SCHEMA = "commerce_catalog"


def sql(database: dict[str, Any], statement: str, parameters: dict[str, Any] | None = None) -> Any:
    async def run() -> Any:
        engine = create_async_engine(database["admin_url"], poolclass=NullPool)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(text(statement), parameters or {})
                return result.mappings().all() if result.returns_rows else None
        finally:
            await engine.dispose()

    return asyncio.run(run())


class Shop:
    def __init__(self, client: TestClient, database: dict[str, Any]) -> None:
        self.client = client
        self.database = database
        self.category_id = client.post(
            "/api/v1/admin/categories",
            json={"name": "Chuột", "slug": f"chuot-{uuid4().hex[:8]}"},
            headers=HEADERS_ADMIN,
        ).json()["id"]

    def create(self, price: int) -> dict[str, Any]:
        tag = uuid4().hex[:8]
        response = self.client.post(
            "/api/v1/admin/products",
            json={
                "sku": f"MS-{tag}",
                "slug": f"chuot-{tag}",
                "name": f"Chuột giảm giá {tag}",
                "categoryId": self.category_id,
                "priceAmount": str(price),
                "currency": "VND",
                "status": "ACTIVE",
            },
            headers=HEADERS_ADMIN,
        )
        assert response.status_code == 201, response.text
        return response.json()

    def set_price(self, product: dict[str, Any], price: int) -> dict[str, Any]:
        response = self.client.patch(
            f"/api/v1/admin/products/{product['id']}",
            json={"expectedVersion": product["version"], "priceAmount": str(price)},
            headers=HEADERS_ADMIN,
        )
        assert response.status_code == 200, response.text
        return response.json()

    def age(self, product: dict[str, Any], days: float) -> None:
        """Move the product's whole price history ``days`` into the past."""
        shift = {"id": product["id"], "shift": timedelta(days=days)}
        sql(
            self.database,
            f"UPDATE {SCHEMA}.product_prices SET started_at = started_at - CAST(:shift AS interval)"
            " WHERE product_id = :id",
            shift,
        )
        sql(
            self.database,
            f"UPDATE {SCHEMA}.products"
            " SET price_started_at = price_started_at - CAST(:shift AS interval)"
            " WHERE id = :id",
            shift,
        )

    def public(self, product: dict[str, Any]) -> dict[str, Any]:
        response = self.client.get(f"/api/v1/products/{product['id']}")
        assert response.status_code == 200, response.text
        return response.json()

    def history(self, product: dict[str, Any]) -> list[int]:
        rows = sql(
            self.database,
            f"SELECT price_amount FROM {SCHEMA}.product_prices WHERE product_id = :id"
            " ORDER BY started_at",
            {"id": product["id"]},
        )
        return [row["price_amount"] for row in rows]


@pytest.fixture
def shop(catalog_database: dict[str, Any], tmp_path: Path):  # noqa: F811
    settings = Settings(
        _env_file=None,
        database_enabled=True,
        db_ssl_mode="disable",
        database_url=SecretStr(catalog_database["runtime_url"]),
        catalog_storage_dir=tmp_path,
        catalog_service_token=SecretStr("catalog-internal-secret"),
    )
    with TestClient(create_app(settings, transport=httpx.MockTransport(IdentityMock()))) as client:
        yield Shop(client, catalog_database)


@pytest.mark.integration
def test_a_new_product_shows_no_reduction_and_starts_its_history(shop):
    product = shop.create(300_000)
    assert (product["compareAtPriceAmount"], product["saleEndsAt"]) == (None, None)
    assert shop.history(product) == [300_000]


@pytest.mark.integration
def test_a_product_with_less_than_thirty_days_of_prices_shows_no_reduction(shop):
    # Listed at an invented price and cut a minute later: no "was" price to show.
    product = shop.create(900_000)
    cut = shop.set_price(product, 250_000)
    assert cut["compareAtPriceAmount"] is None
    admin = shop.client.get(f"/api/v1/admin/products/{product['id']}", headers=HEADERS_ADMIN)
    assert admin.json()["recentLowestPriceAmount"] is None
    # Twenty-nine days are still not enough.
    shop.age(product, 29)
    assert shop.set_price(cut, 200_000)["compareAtPriceAmount"] is None


@pytest.mark.integration
def test_a_cut_shows_the_old_price_everywhere_for_thirty_days(shop):
    product = shop.create(300_000)
    shop.age(product, 40)
    cut = shop.set_price(product, 250_000)
    assert (cut["priceAmount"], cut["compareAtPriceAmount"]) == ("250000", "300000")
    ends = datetime.fromisoformat(cut["saleEndsAt"])
    assert timedelta(days=29, hours=23) < ends - datetime.now(UTC) <= timedelta(days=30, minutes=1)

    assert shop.public(product)["compareAtPriceAmount"] == "300000"
    listed = shop.client.get("/api/v1/products", params={"categoryId": shop.category_id}).json()
    assert [item["compareAtPriceAmount"] for item in listed["items"]] == ["300000"]
    suggested = shop.client.get("/api/v1/products/suggest", params={"q": product["sku"]}).json()
    assert [item["compareAtPriceAmount"] for item in suggested["items"]] == ["300000"]
    assert shop.history(product) == [300_000, 250_000]

    # Thirty days on, the lower price is simply the price.
    shop.age(product, 30)
    assert (shop.public(product)["compareAtPriceAmount"], shop.public(product)["saleEndsAt"]) == (
        None,
        None,
    )


@pytest.mark.integration
def test_raising_the_price_for_a_day_then_cutting_back_shows_no_reduction(shop):
    product = shop.create(250_000)
    shop.age(product, 40)
    raised = shop.set_price(product, 400_000)
    assert raised["compareAtPriceAmount"] is None
    shop.age(product, 1)
    back = shop.set_price(raised, 250_000)
    assert back["compareAtPriceAmount"] is None
    # A real cut below the usual price is measured from the usual price, not the pumped one.
    lower = shop.set_price(back, 240_000)
    assert lower["compareAtPriceAmount"] == "250000"


@pytest.mark.integration
def test_successive_cuts_compare_with_the_lowest_price_of_the_last_thirty_days(shop):
    product = shop.create(300_000)
    shop.age(product, 40)
    first = shop.set_price(product, 270_000)
    shop.age(product, 5)
    second = shop.set_price(first, 250_000)
    assert second["compareAtPriceAmount"] == "270000"


@pytest.mark.integration
def test_a_price_older_than_thirty_days_no_longer_counts(shop):
    product = shop.create(200_000)
    shop.age(product, 60)
    raised = shop.set_price(product, 300_000)
    shop.age(product, 31)  # 300 000 for 31 days: the 200 000 is out of the window now
    cut = shop.set_price(raised, 280_000)
    assert cut["compareAtPriceAmount"] == "300000"


@pytest.mark.integration
def test_raising_the_price_ends_the_reduction_and_the_same_price_changes_nothing(shop):
    product = shop.create(300_000)
    shop.age(product, 40)
    cut = shop.set_price(product, 250_000)
    renamed = shop.client.patch(
        f"/api/v1/admin/products/{product['id']}",
        json={"expectedVersion": cut["version"], "priceAmount": "250000", "name": "Tên mới"},
        headers=HEADERS_ADMIN,
    ).json()
    assert renamed["compareAtPriceAmount"] == "300000"
    assert shop.history(product) == [300_000, 250_000]
    raised = shop.set_price(renamed, 260_000)
    assert raised["compareAtPriceAmount"] is None


@pytest.mark.integration
def test_the_admin_detail_tells_the_lowest_recent_price_and_the_public_one_does_not(shop):
    product = shop.create(300_000)
    shop.age(product, 40)
    shop.set_price(product, 280_000)
    admin = shop.client.get(f"/api/v1/admin/products/{product['id']}", headers=HEADERS_ADMIN)
    assert admin.json()["recentLowestPriceAmount"] == "280000"
    assert shop.public(product)["recentLowestPriceAmount"] is None


@pytest.mark.integration
def test_the_admin_cannot_type_a_crossed_out_price(shop):
    product = shop.create(300_000)
    for path, method, body in [
        ("/api/v1/admin/products", "POST", {"compareAtPriceAmount": "900000"}),
        (
            f"/api/v1/admin/products/{product['id']}",
            "PATCH",
            {"expectedVersion": product["version"], "compareAtPriceAmount": "900000"},
        ),
    ]:
        response = shop.client.request(method, path, json=body, headers=HEADERS_ADMIN)
        assert response.status_code == 400, response.text
    assert shop.public(product)["compareAtPriceAmount"] is None


@pytest.mark.integration
def test_the_database_refuses_a_crossed_out_price_not_above_the_price(shop):
    product = shop.create(300_000)
    with pytest.raises(IntegrityError):
        sql(
            shop.database,
            f"UPDATE {SCHEMA}.products SET compare_at_price_amount = 300000 WHERE id = :id",
            {"id": product["id"]},
        )
