"""Product question routes (DEC-31): answered questions, the customer's own, admin answers."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.exc import DBAPIError

from commerce_backend_common.errors import ServiceError
from commerce_order.api.dependencies import (
    AdminActorDependency,
    CustomerActorDependency,
    SessionDependency,
    private_response,
)
from commerce_order.api.schemas import (
    AdminQuestion,
    AdminQuestionPage,
    AnswerInput,
    MyQuestion,
    MyQuestions,
    QuestionInput,
    QuestionModeration,
    QuestionPage,
)
from commerce_order.clients.catalog import CatalogClient
from commerce_order.services.questions import QuestionState, QuestionStore

public_router = APIRouter(prefix="/api/v1", tags=["Questions"])
customer_router = APIRouter(
    prefix="/api/v1/products/{product_id}/questions/mine",
    tags=["Questions"],
    dependencies=[Depends(private_response)],
)
admin_router = APIRouter(
    prefix="/api/v1/admin/questions", tags=["Admin"], dependencies=[Depends(private_response)]
)


def _unavailable() -> ServiceError:
    return ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Order storage is unavailable")


@public_router.get("/products/{product_id}/questions", response_model=QuestionPage)
async def product_questions(
    product_id: UUID,
    session: SessionDependency,
    response: Response,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=50)] = 10,
) -> QuestionPage:
    try:
        result = await QuestionStore(session).page(product_id, page=page, page_size=page_size)
    except DBAPIError as exc:
        raise _unavailable() from exc
    response.headers["Cache-Control"] = "public, max-age=60"
    return result


@customer_router.get("", response_model=MyQuestions)
async def my_questions(
    product_id: UUID, actor: CustomerActorDependency, session: SessionDependency
) -> MyQuestions:
    try:
        return await QuestionStore(session).mine(actor, product_id)
    except DBAPIError as exc:
        raise _unavailable() from exc


@customer_router.post("", response_model=MyQuestion, status_code=201)
async def ask_question(
    product_id: UUID,
    body: QuestionInput,
    request: Request,
    actor: CustomerActorDependency,
    session: SessionDependency,
) -> MyQuestion:
    catalog: CatalogClient = request.app.state.catalog
    try:
        return await QuestionStore(session).ask(
            actor, product_id, body.question, catalog, request.state.request_id
        )
    except DBAPIError as exc:
        raise _unavailable() from exc


@admin_router.get("", response_model=AdminQuestionPage)
async def admin_questions(
    actor: AdminActorDependency,
    session: SessionDependency,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 20,
    state: QuestionState | None = None,
    product_id: Annotated[UUID | None, Query(alias="productId")] = None,
) -> AdminQuestionPage:
    try:
        return await QuestionStore(session).admin_page(
            page=page, page_size=page_size, state=state, product_id=product_id
        )
    except DBAPIError as exc:
        raise _unavailable() from exc


@admin_router.put("/{question_id}/answer", response_model=AdminQuestion)
async def answer_question(
    question_id: UUID,
    body: AnswerInput,
    actor: AdminActorDependency,
    session: SessionDependency,
) -> AdminQuestion:
    try:
        return await QuestionStore(session).answer(question_id, body.answer)
    except DBAPIError as exc:
        raise _unavailable() from exc


@admin_router.patch("/{question_id}", response_model=AdminQuestion)
async def moderate_question(
    question_id: UUID,
    body: QuestionModeration,
    actor: AdminActorDependency,
    session: SessionDependency,
) -> AdminQuestion:
    try:
        return await QuestionStore(session).moderate(question_id, hidden=body.is_hidden)
    except DBAPIError as exc:
        raise _unavailable() from exc
