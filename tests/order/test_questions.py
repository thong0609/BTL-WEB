"""Product questions (DEC-31): asked by customers, public once answered, moderated by admins."""

from uuid import uuid4

import pytest
from pydantic import ValidationError
from tests.order.test_reviews import ADMIN, AUTH, BUYER, OTHER, run

from commerce_order.api.schemas import AnswerInput, QuestionInput


def test_question_and_answer_rules():
    assert QuestionInput.model_validate({"question": "  Có dùng cho Mac? "}).question == (
        "Có dùng cho Mac?"
    )
    for bad in ({"question": "   "}, {"question": "x" * 501}, {"question": 1}, {}, {"q": "a"}):
        with pytest.raises(ValidationError):
            QuestionInput.model_validate(bad)
    assert AnswerInput.model_validate({"answer": " Có "}).answer == "Có"
    for bad in ({"answer": ""}, {"answer": "x" * 2001}):
        with pytest.raises(ValidationError):
            AnswerInput.model_validate(bad)


@pytest.mark.integration
def test_a_question_is_public_once_answered_and_admins_moderate(order_runtime_store, quote_payload):
    async def scenario(shop, client):
        public = f"/api/v1/products/{shop.product}/questions"
        mine = f"{public}/mine"
        empty = await client.get(public)
        assert empty.status_code == 200 and empty.headers["cache-control"].startswith("public")
        assert empty.json() == {"items": [], "page": 1, "pageSize": 10, "total": 0}

        shop.actor = BUYER
        asked = await client.post(mine, json={"question": " Có dùng cho Mac không? "}, headers=AUTH)
        assert asked.status_code == 201, asked.text
        assert asked.headers["cache-control"] == "no-store"
        question = asked.json()
        assert question["question"] == "Có dùng cho Mac không?"
        assert question["authorName"] == "T. H. Thông"
        assert question["answer"] is None and question["isHidden"] is False
        assert "customerId" not in question
        # Not answered yet: only the asker sees it.
        assert (await client.get(public)).json()["total"] == 0
        own = (await client.get(mine, headers=AUTH)).json()
        assert [q["id"] for q in own["items"]] == [question["id"]] and own["canAsk"] is True

        # Three questions may wait at once.
        for n in (2, 3):
            assert (
                await client.post(mine, json={"question": f"Câu {n}"}, headers=AUTH)
            ).status_code == 201
        limited = await client.post(mine, json={"question": "Câu 4"}, headers=AUTH)
        assert limited.status_code == 409 and limited.json()["code"] == "QUESTION_LIMIT"
        assert (await client.get(mine, headers=AUTH)).json()["canAsk"] is False
        shop.actor = OTHER
        assert (await client.get(mine, headers=AUTH)).json() == {"items": [], "canAsk": True}

        shop.actor = ADMIN
        admin = "/api/v1/admin/questions"
        waiting = (await client.get(admin, params={"state": "PENDING"}, headers=AUTH)).json()
        assert waiting["total"] == 3 and waiting["items"][0]["id"] == question["id"]
        assert waiting["items"][0]["productName"] and waiting["items"][0]["customerId"]
        assert (await client.post(mine, json={"question": "x"}, headers=AUTH)).status_code == 403
        answered = await client.put(
            f"{admin}/{question['id']}/answer",
            json={"answer": " Có, qua Bluetooth. "},
            headers=AUTH,
        )
        assert answered.status_code == 200, answered.text
        assert answered.json()["answer"] == "Có, qua Bluetooth." and answered.json()["answeredAt"]
        shown = (await client.get(public)).json()
        assert shown["total"] == 1 and shown["items"][0]["answer"] == "Có, qua Bluetooth."
        assert set(shown["items"][0]) == {
            "id",
            "authorName",
            "question",
            "answer",
            "createdAt",
            "answeredAt",
        }

        hidden = await client.patch(
            f"{admin}/{question['id']}", json={"isHidden": True}, headers=AUTH
        )
        assert hidden.status_code == 200 and hidden.json()["isHidden"] is True
        assert (await client.get(public)).json()["total"] == 0
        listed = await client.get(admin, params={"state": "HIDDEN"}, headers=AUTH)
        assert [q["id"] for q in listed.json()["items"]] == [question["id"]]
        assert (await client.get(admin, params={"state": "ANSWERED"}, headers=AUTH)).json()[
            "total"
        ] == 0
        shop.actor = BUYER
        own = (await client.get(mine, headers=AUTH)).json()
        assert {q["id"]: q["isHidden"] for q in own["items"]}[question["id"]] is True
        # A customer may not answer or moderate.
        assert (
            await client.put(f"{admin}/{question['id']}/answer", json={"answer": "x"}, headers=AUTH)
        ).status_code == 403

        shop.actor = ADMIN
        for path, body in ((f"{admin}/{uuid4()}/answer", {"answer": "x"}),):
            assert (await client.put(path, json=body, headers=AUTH)).status_code == 404
        assert (await client.get(admin, params={"state": "OPEN"}, headers=AUTH)).status_code == 400

    run(order_runtime_store, quote_payload, scenario)


@pytest.mark.integration
def test_only_products_on_sale_take_questions(order_runtime_store, quote_payload):
    async def scenario(shop, client):
        shop.actor = BUYER
        shop.catalog.failure = "missing"
        missing = await client.post(
            f"/api/v1/products/{shop.product}/questions/mine",
            json={"question": "Còn hàng?"},
            headers=AUTH,
        )
        assert missing.status_code == 404
        shop.catalog.failure = "timeout"
        down = await client.post(
            f"/api/v1/products/{shop.product}/questions/mine",
            json={"question": "Còn hàng?"},
            headers=AUTH,
        )
        assert down.status_code == 503
        assert (
            await client.post(
                f"/api/v1/products/{shop.product}/questions/mine", json={"question": "a"}
            )
        ).status_code == 401

    run(order_runtime_store, quote_payload, scenario)
