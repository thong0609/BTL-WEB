import asyncio
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from tests.order.test_checkout_api import CatalogStub, order_app

from commerce_gateway.main import create_app as create_gateway
from commerce_gateway.settings import Settings as GatewaySettings
from commerce_order.api.dependencies import current_actor
from commerce_order.api.schemas import ReviewInput
from commerce_order.domain.enums import ActorRole, OrderStatus
from commerce_order.domain.transitions import Actor
from commerce_order.models import OrderRecord
from commerce_order.services.reviews import display_name

BUYER = Actor(
    UUID("10000000-0000-4000-8000-000000000001"), ActorRole.CUSTOMER, full_name="Tô Huy Thông"
)
OTHER = Actor(uuid4(), ActorRole.CUSTOMER, full_name="Lê An")
ADMIN = Actor(uuid4(), ActorRole.ADMIN)


def test_display_name_keeps_the_given_name_and_initials():
    assert display_name("Tô Huy Thông") == "T. H. Thông"
    assert display_name("  lê   an ") == "L. an"
    assert display_name("Madonna") == "Madonna"
    assert display_name("") is None and display_name(None) is None
    assert len(display_name("A " * 100 + "Z") or "") == 80


def test_review_input_rules():
    assert ReviewInput.model_validate({"rating": 5}).comment is None
    assert ReviewInput.model_validate({"rating": 1, "comment": "   "}).comment is None
    assert ReviewInput.model_validate({"rating": 3, "comment": " Tốt "}).comment == "Tốt"
    for bad in (
        {"rating": 0},
        {"rating": 6},
        {"rating": "5"},
        {"rating": 4.0},
        {"rating": 4, "comment": "x" * 1001},
        {"rating": 4, "extra": 1},
        {},
    ):
        with pytest.raises(ValidationError):
            ReviewInput.model_validate(bad)


class Shop:
    """Order behind the gateway, with the signed-in user switchable per request."""

    def __init__(self, store, quote_payload):
        self.store = store
        self.catalog = CatalogStub(quote_payload)
        self.app = order_app(store, self.catalog)
        self.actor = BUYER
        self.app.dependency_overrides[current_actor] = lambda: self.actor
        self.product = quote_payload["items"][0]["productId"]

    async def order(self, client, create_payload, status):
        self.actor = BUYER
        response = await client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": f"review-{uuid4()}", **AUTH},
        )
        assert response.status_code == 202, response.text
        order_id = UUID(response.json()["orderId"])
        async with self.store["sessions"]() as session, session.begin():
            (await session.get(OrderRecord, order_id)).status = status
        return order_id


AUTH = {"Authorization": "Bearer test-only-dependency-override"}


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
def test_only_a_customer_who_received_the_product_reviews_it(
    order_runtime_store, create_payload, quote_payload
):
    async def scenario(shop, client):
        mine = f"/api/v1/products/{shop.product}/reviews/mine"
        assert (await client.get(mine, headers=AUTH)).json() == {
            "canReview": False,
            "review": None,
            "hidden": False,
        }
        refused = await client.put(mine, json={"rating": 5}, headers=AUTH)
        assert refused.status_code == 403 and refused.json()["code"] == "REVIEW_NOT_ALLOWED"
        # Shipping is not enough: the order must be COMPLETED.
        await shop.order(client, create_payload, OrderStatus.SHIPPING)
        assert (await client.put(mine, json={"rating": 5}, headers=AUTH)).status_code == 403
        await shop.order(client, create_payload, OrderStatus.COMPLETED)
        written = await client.put(mine, json={"rating": 4, "comment": " Êm tay "}, headers=AUTH)
        assert written.status_code == 200 and written.headers["cache-control"] == "no-store"
        review = written.json()["review"]
        assert written.json()["canReview"] is True
        assert (review["authorName"], review["rating"], review["comment"]) == (
            "T. H. Thông",
            4,
            "Êm tay",
        )
        # Writing again replaces it: still one review.
        again = await client.put(mine, json={"rating": 5}, headers=AUTH)
        assert again.json()["review"]["id"] == review["id"]
        assert again.json()["review"]["comment"] is None
        public = await client.get(f"/api/v1/products/{shop.product}/reviews")
        assert public.status_code == 200 and public.headers["cache-control"].startswith("public")
        body = public.json()
        assert body["summary"] == {
            "productId": shop.product,
            "count": 1,
            "average": "5.0",
            "distribution": [0, 0, 0, 0, 1],
        }
        assert body["total"] == 1 and "customerId" not in body["items"][0]
        # Another customer, an admin, and nobody at all cannot write it.
        shop.actor = OTHER
        assert (await client.put(mine, json={"rating": 1}, headers=AUTH)).status_code == 403
        assert (await client.delete(mine, headers=AUTH)).status_code == 404
        shop.actor = ADMIN
        assert (await client.put(mine, json={"rating": 1}, headers=AUTH)).status_code == 403
        assert (await client.put(mine, json={"rating": 1})).status_code == 401
        shop.actor = BUYER
        deleted = await client.delete(mine, headers=AUTH)
        assert deleted.status_code == 204
        assert (await client.get(mine, headers=AUTH)).json()["review"] is None
        assert (await client.delete(mine, headers=AUTH)).status_code == 404

    run(order_runtime_store, quote_payload, scenario)


@pytest.mark.integration
def test_summaries_average_and_hidden_reviews(order_runtime_store, create_payload, quote_payload):
    async def scenario(shop, client):
        await shop.order(client, create_payload, OrderStatus.COMPLETED)
        mine = f"/api/v1/products/{shop.product}/reviews/mine"
        await client.put(mine, json={"rating": 4}, headers=AUTH)
        # A second buyer: same product, other customer.
        shop.actor = OTHER
        other_payload = create_payload | {"note": "other buyer"}
        response = await client.post(
            "/api/v1/orders", json=other_payload, headers={"Idempotency-Key": "o-1", **AUTH}
        )
        async with shop.store["sessions"]() as session, session.begin():
            record = await session.get(OrderRecord, UUID(response.json()["orderId"]))
            record.status = OrderStatus.COMPLETED
        assert (await client.put(mine, json={"rating": 5}, headers=AUTH)).status_code == 200
        empty = str(uuid4())
        summary = await client.get(
            f"/api/v1/reviews/summary?productId={shop.product}&productId={empty}"
            f"&productId={shop.product}&secret=1"
        )
        assert summary.status_code == 200
        assert summary.json()["items"] == [
            {
                "productId": shop.product,
                "count": 2,
                "average": "4.5",
                "distribution": [0, 0, 0, 1, 1],
            },
            {"productId": empty, "count": 0, "average": None, "distribution": [0, 0, 0, 0, 0]},
        ]
        too_many = "&".join(f"productId={uuid4()}" for _ in range(101))
        assert (await client.get(f"/api/v1/reviews/summary?{too_many}")).status_code == 400
        assert (await client.get("/api/v1/reviews/summary")).status_code == 400

        # The admin hides one: it is no longer shown or counted, but its author still sees it.
        shop.actor = ADMIN
        listed = await client.get("/api/v1/admin/reviews", headers=AUTH)
        assert listed.status_code == 200 and listed.json()["total"] == 2
        item = next(i for i in listed.json()["items"] if i["customerId"] == str(OTHER.user_id))
        assert item["productName"] == quote_payload["items"][0]["name"]
        hidden = await client.patch(
            f"/api/v1/admin/reviews/{item['id']}", json={"isHidden": True}, headers=AUTH
        )
        assert hidden.status_code == 200 and hidden.json()["isHidden"] is True
        only_hidden = await client.get("/api/v1/admin/reviews?hidden=true", headers=AUTH)
        assert [i["id"] for i in only_hidden.json()["items"]] == [item["id"]]
        public = (await client.get(f"/api/v1/products/{shop.product}/reviews")).json()
        assert public["summary"]["count"] == 1 and public["summary"]["average"] == "4.0"
        shop.actor = OTHER
        own = (await client.get(mine, headers=AUTH)).json()
        assert own["hidden"] is True and own["review"]["rating"] == 5
        # Rewriting does not unhide it.
        await client.put(mine, json={"rating": 3}, headers=AUTH)
        assert (await client.get(mine, headers=AUTH)).json()["hidden"] is True
        # Customers cannot moderate; unknown reviews are 404.
        refused = await client.patch(
            f"/api/v1/admin/reviews/{item['id']}", json={"isHidden": False}, headers=AUTH
        )
        assert refused.status_code == 403
        shop.actor = ADMIN
        missing = await client.patch(
            f"/api/v1/admin/reviews/{uuid4()}", json={"isHidden": False}, headers=AUTH
        )
        assert missing.status_code == 404
        bad = await client.patch(
            f"/api/v1/admin/reviews/{item['id']}", json={"isHidden": "no"}, headers=AUTH
        )
        assert bad.status_code == 400

    run(order_runtime_store, quote_payload, scenario)


@pytest.mark.integration
def test_reviews_are_paged_newest_first(order_runtime_store, create_payload, quote_payload):
    async def scenario(shop, client):
        buyers = [Actor(uuid4(), ActorRole.CUSTOMER, full_name=f"Khách {n}") for n in range(3)]
        for n, buyer in enumerate(buyers):
            shop.actor = buyer
            response = await client.post(
                "/api/v1/orders",
                json=create_payload,
                headers={"Idempotency-Key": f"page-{n}", **AUTH},
            )
            async with shop.store["sessions"]() as session, session.begin():
                record = await session.get(OrderRecord, UUID(response.json()["orderId"]))
                record.status = OrderStatus.COMPLETED
            mine = f"/api/v1/products/{shop.product}/reviews/mine"
            assert (await client.put(mine, json={"rating": n + 3}, headers=AUTH)).status_code == 200
        url = f"/api/v1/products/{shop.product}/reviews?pageSize=2"
        first = (await client.get(url)).json()
        second = (await client.get(url + "&page=2")).json()
        assert [i["authorName"] for i in first["items"] + second["items"]] == [
            "K. 2",
            "K. 1",
            "K. 0",
        ]
        assert first["total"] == 3 and len(second["items"]) == 1
        too_big = f"/api/v1/products/{shop.product}/reviews?pageSize=51"
        assert (await client.get(too_big)).status_code == 400

    run(order_runtime_store, quote_payload, scenario)
