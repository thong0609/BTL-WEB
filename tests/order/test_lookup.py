"""Order lookup without signing in (DEC-32): number and phone, limited failed tries."""

import pytest
from tests.order.test_reviews import run

from commerce_backend_common.errors import ServiceError
from commerce_order.domain.enums import OrderStatus
from commerce_order.models import OrderRecord
from commerce_order.services.lookup import LookupLimiter, normalize_number, normalize_phone

LOOKUP = "/api/v1/order-lookup"


def test_numbers_and_phones_are_compared_as_people_write_them():
    assert normalize_number(" #ab12-cd34 ef ") == "AB12CD34EF"
    assert normalize_phone("090 000.0001") == "0900000001"
    assert normalize_phone("+84 900 000 001") == "0900000001"
    assert normalize_phone("84900000001") == "0900000001"
    assert normalize_phone("(028) 3822-0000") == "02838220000"


def test_failures_lock_a_number_for_the_window_only():
    now = [1000.0]
    limiter = LookupLimiter(limit=2, window_seconds=60, max_keys=3, clock=lambda: now[0])
    limiter.check("A")
    limiter.failed("A")
    limiter.failed("A")
    with pytest.raises(ServiceError) as error:
        limiter.check("A")
    assert error.value.status == 429 and error.value.details == {"retryAfterSeconds": 60}
    limiter.check("B")  # another number is not affected
    now[0] += 60
    limiter.check("A")
    # Memory stays bounded: the oldest number is dropped first.
    for key in ("B", "C", "D", "E"):
        limiter.failed(key)
    assert len(limiter._failures) == 3


@pytest.mark.integration
def test_an_order_is_found_by_number_and_phone_without_private_details(
    order_runtime_store, create_payload, quote_payload
):
    async def scenario(shop, client):
        order_id = await shop.order(client, create_payload, OrderStatus.SHIPPING)
        async with shop.store["sessions"]() as session:
            number = (await session.get(OrderRecord, order_id)).order_number

        found = await client.post(
            LOOKUP, json={"orderNumber": f" #{number.lower()} ", "phone": "+84 900 000 001"}
        )
        assert found.status_code == 200, found.text
        assert found.headers["cache-control"] == "no-store"
        body = found.json()
        assert body["orderNumber"] == number and body["status"] == "SHIPPING"
        assert body["recipientName"] == "K. T. A"
        assert body["items"] and set(body["items"][0]) == {"name", "quantity", "lineTotalAmount"}
        assert body["history"] and set(body["history"][0]) == {"toStatus", "createdAt"}
        text = found.text
        for private in ("0900000001", "đường giả lập", str(order_id), "customerId", "reason"):
            assert private not in text

        # A wrong phone and an unknown number answer alike.
        wrong = await client.post(LOOKUP, json={"orderNumber": number, "phone": "0900000002"})
        unknown = await client.post(LOOKUP, json={"orderNumber": "F" * 32, "phone": "0900000001"})
        assert wrong.status_code == unknown.status_code == 404
        assert wrong.json()["message"] == unknown.json()["message"]
        for _ in range(4):
            await client.post(LOOKUP, json={"orderNumber": number, "phone": "0900000002"})
        # Five failures: refused even with the right phone.
        locked = await client.post(LOOKUP, json={"orderNumber": number, "phone": "0900000001"})
        assert locked.status_code == 429 and locked.json()["code"] == "RATE_LIMITED"
        assert locked.json()["details"]["retryAfterSeconds"] > 0

        for bad in (
            {"orderNumber": number},
            {"orderNumber": "", "phone": "0900000001"},
            {"orderNumber": number, "phone": "1"},
            {"orderNumber": number, "phone": "0900000001", "x": 1},
        ):
            assert (await client.post(LOOKUP, json=bad)).status_code == 400

    run(order_runtime_store, quote_payload, scenario)
