import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from tests.order.test_checkout_api import CatalogStub, order_app

from commerce_backend_common.errors import ServiceError
from commerce_gateway.main import create_app as create_gateway
from commerce_gateway.settings import Settings as GatewaySettings
from commerce_order.api.dependencies import current_actor
from commerce_order.domain.enums import ActorRole, OrderStatus
from commerce_order.domain.transitions import Actor
from commerce_order.models import OrderItem, OrderRecord
from commerce_order.services.reports import _bounds, check_range, periods

BUYER = Actor(UUID("10000000-0000-4000-8000-000000000001"), ActorRole.CUSTOMER)
ADMIN = Actor(uuid4(), ActorRole.ADMIN)
AUTH = {"Authorization": "Bearer test-only-dependency-override"}
REPORT = "/api/v1/admin/reports/revenue"


def test_days_and_months_of_a_range():
    assert periods(date(2031, 2, 27), date(2031, 3, 2), "DAY") == [
        "2031-02-27",
        "2031-02-28",
        "2031-03-01",
        "2031-03-02",
    ]
    assert periods(date(2031, 11, 15), date(2032, 2, 1), "MONTH") == [
        "2031-11",
        "2031-12",
        "2032-01",
        "2032-02",
    ]
    # A Vietnam day starts at 17:00 UTC the day before.
    assert _bounds(date(2031, 3, 1), date(2031, 3, 1)) == (
        datetime(2031, 2, 28, 17, tzinfo=UTC),
        datetime(2031, 3, 1, 17, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    "start,end,group",
    [
        (date(2031, 3, 2), date(2031, 3, 1), "DAY"),
        (date(2031, 1, 1), date(2032, 1, 2), "DAY"),  # 367 days
        (date(2031, 1, 1), date(2034, 1, 1), "MONTH"),  # 37 months
        (date(1999, 12, 31), date(2000, 1, 1), "DAY"),
        (date(2100, 12, 31), date(9999, 12, 31), "MONTH"),
    ],
)
def test_ranges_out_of_bounds_are_refused(start, end, group):
    with pytest.raises(ServiceError) as caught:
        check_range(start, end, group)
    assert caught.value.status == 400


def test_the_longest_ranges_are_accepted():
    check_range(date(2031, 1, 1), date(2031, 12, 31), "DAY")
    check_range(date(2032, 1, 1), date(2032, 12, 31), "DAY")  # leap year: 366 days
    check_range(date(2031, 1, 1), date(2033, 12, 31), "MONTH")


class Shop:
    def __init__(self, store, quote_payload):
        self.store = store
        self.app = order_app(store, CatalogStub(quote_payload))
        self.actor = BUYER
        self.app.dependency_overrides[current_actor] = lambda: self.actor

    async def order(self, client, create_payload, status, completed_at=None):
        self.actor = BUYER
        response = await client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": f"report-{uuid4()}", **AUTH},
        )
        assert response.status_code == 202, response.text
        order_id = UUID(response.json()["orderId"])
        async with self.store["sessions"]() as session, session.begin():
            row = await session.get(OrderRecord, order_id)
            row.status = status
            row.completed_at = completed_at
            return row.total_amount, row.subtotal_amount, row.shipping_fee_amount

    async def items(self):
        async with self.store["sessions"]() as session:
            return (await session.execute(OrderItem.__table__.select())).all()


def run(store, quote_payload, scenario):
    async def exercise():
        shop = Shop(store, quote_payload)
        gateway = create_gateway(
            GatewaySettings(app_env="test"), order_transport=httpx.ASGITransport(shop.app)
        )
        async with (
            shop.app.router.lifespan_context(shop.app),
            gateway.router.lifespan_context(gateway),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(gateway), base_url="http://gateway.test"
            ) as client,
        ):
            await scenario(shop, client)

    asyncio.run(exercise())


@pytest.mark.integration
def test_revenue_counts_completed_orders_on_their_vietnam_day(
    order_runtime_store, create_payload, quote_payload
):
    async def scenario(shop, client):
        # 23:59 and 00:00 Vietnam time: two different days. Years no other test uses.
        late = await shop.order(
            client, create_payload, OrderStatus.COMPLETED, datetime(2031, 3, 1, 16, 59, tzinfo=UTC)
        )
        early = await shop.order(
            client, create_payload, OrderStatus.COMPLETED, datetime(2031, 3, 1, 17, 0, tzinfo=UTC)
        )
        april = await shop.order(
            client, create_payload, OrderStatus.COMPLETED, datetime(2031, 4, 10, 3, tzinfo=UTC)
        )
        # Neither a cancelled order nor one still on its way counts.
        await shop.order(
            client, create_payload, OrderStatus.CANCELLED, datetime(2031, 3, 1, 18, tzinfo=UTC)
        )
        await shop.order(client, create_payload, OrderStatus.SHIPPING)
        total, subtotal, shipping = late
        assert early == late == april
        line = quote_payload["items"][0]

        shop.actor = ADMIN
        days = await client.get(
            REPORT,
            params={"from": "2031-03-01", "to": "2031-03-03", "groupBy": "DAY", "q": "x"},
            headers=AUTH,
        )
        assert days.status_code == 200, days.text
        assert days.headers["cache-control"] == "no-store"
        body = days.json()
        assert (body["from"], body["to"], body["groupBy"], body["timeZone"]) == (
            "2031-03-01",
            "2031-03-03",
            "DAY",
            "Asia/Ho_Chi_Minh",
        )
        assert body["series"] == [
            {"period": "2031-03-01", "orderCount": 1, "revenueAmount": str(total)},
            {"period": "2031-03-02", "orderCount": 1, "revenueAmount": str(total)},
            {"period": "2031-03-03", "orderCount": 0, "revenueAmount": "0"},
        ]
        quantity = sum(item["quantity"] for item in quote_payload["items"])
        assert body["totals"] == {
            "orderCount": 2,
            "revenueAmount": str(2 * total),
            "subtotalAmount": str(2 * subtotal),
            "discountAmount": "0",
            "shippingFeeAmount": str(2 * shipping),
            "itemsSold": 2 * quantity,
            "averageOrderAmount": str(total),
        }
        best = body["topProducts"][0]
        assert (best["productId"], best["productSku"], best["productName"]) == (
            line["productId"],
            line["sku"],
            line["name"],
        )
        assert best["quantity"] == 2 * line["quantity"]
        assert best["revenueAmount"] == str(2 * int(line["lineTotalAmount"]))

        months = await client.get(
            REPORT,
            params={"from": "2031-02-15", "to": "2031-04-30", "groupBy": "MONTH"},
            headers=AUTH,
        )
        assert [(p["period"], p["orderCount"]) for p in months.json()["series"]] == [
            ("2031-02", 0),
            ("2031-03", 2),
            ("2031-04", 1),
        ]
        assert months.json()["totals"]["orderCount"] == 3

        empty = await client.get(
            REPORT, params={"from": "2035-01-01", "to": "2035-01-02"}, headers=AUTH
        )
        assert empty.json()["totals"]["averageOrderAmount"] == "0"
        assert empty.json()["topProducts"] == []
        assert empty.json()["groupBy"] == "DAY"

        for bad in (
            {"from": "2031-03-02", "to": "2031-03-01"},
            {"from": "2031-03-01"},
            {"from": "2031-02-30", "to": "2031-03-01"},
            {"from": "2031-01-01", "to": "2031-03-01", "groupBy": "WEEK"},
            {"from": "1990-01-01", "to": "1990-01-02"},
        ):
            assert (await client.get(REPORT, params=bad, headers=AUTH)).status_code == 400, bad

        shop.actor = BUYER
        refused = await client.get(
            REPORT, params={"from": "2031-03-01", "to": "2031-03-01"}, headers=AUTH
        )
        assert refused.status_code == 403
        assert (
            await client.get(REPORT, params={"from": "2031-03-01", "to": "2031-03-01"})
        ).status_code == 401

    run(order_runtime_store, quote_payload, scenario)


@pytest.mark.integration
def test_best_sellers_are_public_ids_of_the_last_thirty_days(
    order_runtime_store, create_payload, quote_payload
):
    async def scenario(shop, client):
        now = datetime.now(UTC)
        await shop.order(client, create_payload, OrderStatus.COMPLETED, now)
        # Completed long ago, or not completed: neither counts.
        await shop.order(client, create_payload, OrderStatus.CANCELLED, now)
        product = quote_payload["items"][0]["productId"]

        response = await client.get("/api/v1/best-sellers", params={"limit": 3, "x": 1})
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "public, max-age=300"
        body = response.json()
        assert body["days"] == 30 and product in body["productIds"]
        assert set(body) == {"days", "productIds"}  # no quantities, no money
        assert len(body["productIds"]) <= 3
        for bad in ({"limit": 0}, {"limit": 13}, {"limit": "x"}):
            assert (await client.get("/api/v1/best-sellers", params=bad)).status_code == 400

    run(order_runtime_store, quote_payload, scenario)


@pytest.mark.integration
def test_bought_together_needs_two_completed_orders_and_shows_ids_only(
    order_runtime_store, create_payload, quote_payload
):
    first = quote_payload["items"][0]["productId"]
    second, third = str(uuid4()), str(uuid4())

    async def add(shop, client, status, completed_at, extra):
        await shop.order(client, create_payload, status, completed_at)
        async with shop.store["sessions"]() as session, session.begin():
            row = (
                await session.execute(
                    select(OrderRecord).order_by(OrderRecord.created_at.desc()).limit(1)
                )
            ).scalar_one()
            for product_id, quantity in extra:
                session.add(
                    OrderItem(
                        order_id=row.id,
                        product_id=UUID(product_id),
                        product_sku=f"EX-{uuid4().hex[:8]}",
                        product_name="Phụ kiện",
                        catalog_version=1,
                        unit_price_amount=1000,
                        quantity=quantity,
                        line_total_amount=1000 * quantity,
                    )
                )

    async def scenario(shop, client):
        now = datetime.now(UTC)
        await add(shop, client, OrderStatus.COMPLETED, now, [(second, 1)])
        await add(shop, client, OrderStatus.COMPLETED, now, [(second, 1), (third, 1)])
        # Neither a cancelled order nor one completed 200 days ago counts.
        await add(shop, client, OrderStatus.CANCELLED, None, [(third, 1)])
        await add(shop, client, OrderStatus.COMPLETED, now - timedelta(days=200), [(third, 1)])

        async def together(product_id, **params):
            response = await client.get(
                f"/api/v1/products/{product_id}/bought-together", params=params
            )
            assert response.status_code == 200, response.text
            assert response.headers["cache-control"] == "public, max-age=300"
            body = response.json()
            assert set(body) == {"days", "productIds"} and body["days"] == 180
            return body["productIds"]

        # The third product was in only one counted order with the first: not shown.
        assert await together(first) == [second]
        assert await together(second) == [first]
        await add(shop, client, OrderStatus.COMPLETED, now, [(third, 3)])
        # Two orders each; more pieces of the third were bought.
        assert await together(first) == [third, second]
        assert await together(first, limit=1) == [third]
        assert await together(uuid4()) == []
        for bad in ({"limit": 0}, {"limit": 9}, {"limit": "x"}):
            response = await client.get(f"/api/v1/products/{first}/bought-together", params=bad)
            assert response.status_code == 400
        assert (await client.get("/api/v1/products/nope/bought-together")).status_code in {
            400,
            404,
        }

    run(order_runtime_store, quote_payload, scenario)
