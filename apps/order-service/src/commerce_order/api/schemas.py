"""Order DTOs implementing the public camelCase/string-money contract."""

from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, ClassVar, Literal, Self
from uuid import UUID

from pydantic import (
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from commerce_backend_common import divisions
from commerce_backend_common.order_events import CustomerLocale
from commerce_backend_common.schemas import ApiModel, MoneyAmount, UtcDatetime
from commerce_order.domain.coupons import normalize_code
from commerce_order.domain.enums import (
    OrderAction,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    WorkflowPhase,
    WorkflowState,
)
from commerce_order.domain.money import (
    MAX_ORDER_ITEMS,
    MAX_QUANTITY,
    PG_BIGINT_MAX,
    calculate_totals,
    line_total,
    parse_money_string,
    validate_amount,
)
from commerce_order.domain.shipping import ShippingZone

Quantity = Annotated[int, Field(strict=True, ge=1, le=MAX_QUANTITY)]
NonnegativeInt = Annotated[int, Field(strict=True, ge=0)]
ShortNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


def _coupon_code(value: object) -> object:
    if isinstance(value, str) and len(value) <= 64:
        return normalize_code(value)
    if isinstance(value, str):
        raise ValueError("A coupon code has 3 to 32 letters, digits, '-' or '_'")
    return value


# Typed by the customer: "  sale10 " is SALE10. Stored codes are always upper case.
CouponCode = Annotated[str, BeforeValidator(_coupon_code), Field(strict=True)]


def _response_money(value: object) -> int:
    if isinstance(value, str):
        return parse_money_string(value)
    if type(value) is int:
        return validate_amount(value)
    raise ValueError("Money must be an integer internally or an ASCII integer string on the wire")


_MONEY_SCHEMA = {"type": "string", "pattern": "^[0-9]+$"}
InputMoney = Annotated[
    MoneyAmount,
    BeforeValidator(parse_money_string),
    Field(le=PG_BIGINT_MAX),
    WithJsonSchema(_MONEY_SCHEMA),
]
OutputMoney = Annotated[
    MoneyAmount,
    BeforeValidator(_response_money),
    Field(le=PG_BIGINT_MAX),
    WithJsonSchema(_MONEY_SCHEMA),
]


class RequestModel(ApiModel):
    # HTTP input uses the published aliases only; internal DTOs may use Python names.
    model_config = ConfigDict(populate_by_name=False, validate_by_name=False)


def _unique_products(product_ids: Iterable[UUID]) -> None:
    seen: set[UUID] = set()
    for product_id in product_ids:
        if product_id in seen:
            raise ValueError("Duplicate products are not allowed")
        seen.add(product_id)


class CartItem(RequestModel):
    product_id: UUID
    quantity: Quantity


ProvinceCode = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{2}$")]


class QuoteInput(RequestModel):
    items: list[CartItem] = Field(min_length=1, max_length=MAX_ORDER_ITEMS)
    coupon_code: CouponCode | None = None
    # Where it goes, for the fee (DEC-24); without it the quote shows the highest fee.
    province_code: ProvinceCode | None = None

    @model_validator(mode="after")
    def unique_items(self) -> Self:
        _unique_products(item.product_id for item in self.items)
        if self.province_code is not None and self.province_code not in divisions.provinces():
            raise ValueError("provinceCode is not one of the 34 provinces")
        return self


class ConfirmedItem(CartItem):
    expected_unit_price_amount: InputMoney
    expected_catalog_version: NonnegativeInt


RecipientName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]
RecipientPhone = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{8,15}$")
]


class RecipientInput(RequestModel):
    """Where to deliver: a ward of a province (codes of the 2025 unit list) and the street."""

    name: RecipientName
    phone: RecipientPhone
    province_code: ProvinceCode
    ward_code: Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{5}$")]
    street_address: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)
    ]

    @model_validator(mode="after")
    def known_place(self) -> Self:
        if divisions.place(self.province_code, self.ward_code) is None:
            raise ValueError("wardCode is not a ward of provinceCode")
        return self

    def full_address(self) -> str:
        found = divisions.place(self.province_code, self.ward_code)
        assert found is not None  # checked by known_place
        return divisions.full_address(self.street_address, found)


class Recipient(ApiModel):
    """As stored on the order. Orders placed before provinces were recorded have null codes."""

    name: str
    phone: str
    address: str
    province_code: str | None = None
    ward_code: str | None = None


class CreateOrder(RequestModel):
    items: list[ConfirmedItem] = Field(min_length=1, max_length=MAX_ORDER_ITEMS)
    expected_shipping_fee_amount: InputMoney
    recipient: RecipientInput
    payment_method: PaymentMethod
    note: ShortNote = ""
    # The language of the order emails; the web sends the one the page is in.
    locale: CustomerLocale = "vi"
    # The discount the customer saw for this code; a different one now is PRICE_CHANGED.
    coupon_code: CouponCode | None = None
    expected_discount_amount: InputMoney = 0

    @model_validator(mode="after")
    def discount_needs_code(self) -> Self:
        if self.coupon_code is None and self.expected_discount_amount != 0:
            raise ValueError("A discount needs a coupon code")
        return self

    @model_validator(mode="after")
    def unique_items(self) -> Self:
        _unique_products(item.product_id for item in self.items)
        return self


class QuoteItem(ApiModel):
    product_id: UUID
    sku: str
    name: str
    quantity: Quantity
    unit_price_amount: OutputMoney
    line_total_amount: OutputMoney
    catalog_version: NonnegativeInt

    @model_validator(mode="after")
    def correct_line_total(self) -> Self:
        if self.line_total_amount != line_total(self.unit_price_amount, self.quantity):
            raise ValueError("Line total does not match unit price times quantity")
        return self


class PricedSnapshot(ApiModel):
    items: list[QuoteItem]
    subtotal_amount: OutputMoney
    shipping_fee_amount: OutputMoney
    # Taken off the subtotal by the coupon; the fee is never discounted.
    discount_amount: OutputMoney = 0
    coupon_code: str | None = None
    total_amount: OutputMoney
    currency: Literal["VND"]

    @model_validator(mode="after")
    def correct_totals(self) -> Self:
        _unique_products(item.product_id for item in self.items)
        if len({item.sku for item in self.items}) != len(self.items):
            raise ValueError("Duplicate SKUs are not allowed")
        if self.coupon_code is None and self.discount_amount != 0:
            raise ValueError("A discount needs a coupon code")
        totals = calculate_totals(
            ((item.unit_price_amount, item.quantity) for item in self.items),
            self.shipping_fee_amount,
            self.discount_amount,
        )
        if (
            self.subtotal_amount != totals.subtotal_amount
            or self.total_amount != totals.total_amount
        ):
            raise ValueError("Snapshot amounts do not match items, discount and shipping fee")
        return self


class Quote(PricedSnapshot):
    quoted_at: UtcDatetime
    # How the fee was set: null when no province was given (the highest fee is shown).
    shipping_zone: ShippingZone | None = None
    # Goods from this amount ship free; null when the shop has no such offer.
    free_shipping_min_subtotal_amount: OutputMoney | None = None


class OrderAccepted(ApiModel):
    order_id: UUID
    order_number: str
    status: OrderStatus


class ActionResult(ApiModel):
    order_id: UUID
    status: OrderStatus
    workflow_state: WorkflowState


class History(ApiModel):
    from_status: OrderStatus | None
    to_status: OrderStatus
    reason: str | None
    created_at: UtcDatetime


class WorkflowView(ApiModel):
    phase: WorkflowPhase
    state: WorkflowState
    requires_attention: StrictBool


class Order(PricedSnapshot):
    id: UUID
    order_number: str
    customer_id: UUID
    status: OrderStatus
    payment_id: UUID | None
    payment_status: PaymentStatus | None
    payment_method: PaymentMethod
    recipient: Recipient
    note: str | None
    created_at: UtcDatetime
    workflow: WorkflowView
    history: list[History]
    allowed_actions: list[OrderAction]


class OrderSummary(ApiModel):
    id: UUID
    order_number: str
    status: OrderStatus
    payment_status: PaymentStatus | None
    total_amount: OutputMoney
    currency: Literal["VND"]
    created_at: UtcDatetime


class OrderStatusCounts(ApiModel):
    by_status: dict[OrderStatus, NonnegativeInt]
    requires_attention: NonnegativeInt
    total: NonnegativeInt


class OrderPage(ApiModel):
    items: list[OrderSummary]
    page: Annotated[int, Field(strict=True, ge=1)]
    page_size: Annotated[int, Field(strict=True, ge=1, le=100)]
    total: NonnegativeInt

    @model_validator(mode="after")
    def bounded_page(self) -> Self:
        if len(self.items) > self.page_size or len(self.items) > self.total:
            raise ValueError("Page items exceed page size or total")
        return self


class Reason(RequestModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Complete(RequestModel):
    delivered: Literal[True]
    cod_collected: StrictBool = False

    @field_validator("delivered", mode="before")
    @classmethod
    def confirmed_delivery(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Delivery must be explicitly confirmed with boolean true")
        return value

    def validate_for_payment_method(self, method: PaymentMethod) -> None:
        """Completion validates against the stored payment method, never a client field."""
        if method == PaymentMethod.COD and not self.cod_collected:
            raise ValueError("COD completion requires explicit collection confirmation")


PercentOff = Annotated[int, Field(strict=True, ge=1, le=100)]
PositiveInt = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
CouponDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Coupon(ApiModel):
    id: UUID
    code: str
    description: str | None
    percent_off: PercentOff | None
    amount_off: OutputMoney | None
    max_discount_amount: OutputMoney | None
    min_subtotal_amount: OutputMoney
    starts_at: UtcDatetime
    ends_at: UtcDatetime | None
    usage_limit: PositiveInt | None
    per_customer_limit: PositiveInt | None
    is_active: StrictBool
    # Orders using the code that are not cancelled or rejected.
    used_count: NonnegativeInt
    version: NonnegativeInt
    created_at: UtcDatetime


class CouponList(ApiModel):
    items: list[Coupon]


def check_coupon_fields(
    percent_off: int | None,
    amount_off: int | None,
    max_discount_amount: int | None,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> None:
    if (percent_off is None) == (amount_off is None):
        raise ValueError("Give either percentOff or amountOff")
    if max_discount_amount is not None and percent_off is None:
        raise ValueError("maxDiscountAmount only applies to a percentage coupon")
    if amount_off == 0 or max_discount_amount == 0:
        raise ValueError("Discount amounts must be greater than zero")
    if starts_at is not None and ends_at is not None and ends_at <= starts_at:
        raise ValueError("endsAt must be after startsAt")


class CouponInput(RequestModel):
    code: CouponCode
    description: CouponDescription | None = None
    percent_off: PercentOff | None = None
    amount_off: InputMoney | None = None
    max_discount_amount: InputMoney | None = None
    min_subtotal_amount: InputMoney = 0
    # Left out: the coupon works from now on.
    starts_at: UtcDatetime | None = None
    ends_at: UtcDatetime | None = None
    usage_limit: PositiveInt | None = None
    per_customer_limit: PositiveInt | None = 1
    is_active: StrictBool = True

    @model_validator(mode="after")
    def consistent(self) -> Self:
        check_coupon_fields(
            self.percent_off,
            self.amount_off,
            self.max_discount_amount,
            self.starts_at,
            self.ends_at,
        )
        return self


class CouponPatch(RequestModel):
    """The code and the kind of discount stay; create a new code to offer something else."""

    description: CouponDescription | None = None
    percent_off: PercentOff | None = None
    amount_off: InputMoney | None = None
    max_discount_amount: InputMoney | None = None
    min_subtotal_amount: InputMoney | None = None
    starts_at: UtcDatetime | None = None
    ends_at: UtcDatetime | None = None
    usage_limit: PositiveInt | None = None
    per_customer_limit: PositiveInt | None = None
    is_active: StrictBool | None = None
    expected_version: NonnegativeInt

    # Fields where null means "none": no description, no cap, no end, no limit.
    NULLABLE: ClassVar[frozenset[str]] = frozenset(
        {"description", "max_discount_amount", "ends_at", "usage_limit", "per_customer_limit"}
    )

    @model_validator(mode="after")
    def something_to_change(self) -> Self:
        changed = self.model_fields_set - {"expected_version"}
        if not changed:
            raise ValueError("At least one field besides expectedVersion must be provided")
        for name in changed - self.NULLABLE:
            if getattr(self, name) is None:
                raise ValueError(f"{name} must not be null")
        return self


# --- product reviews (DEC-25) ---------------------------------------------------------------


def _blank_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


Rating = Annotated[int, Field(strict=True, ge=1, le=5)]
ReviewComment = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None,
    BeforeValidator(_blank_to_none),
]


class ReviewInput(RequestModel):
    rating: Rating
    comment: ReviewComment = None


class Review(ApiModel):
    """As anyone sees it: no customer id, the author's shortened name only."""

    id: UUID
    author_name: str | None
    rating: Rating
    comment: str | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class RatingSummary(ApiModel):
    product_id: UUID
    count: NonnegativeInt
    # One decimal, as a string ("4.5"); null when there is no review yet.
    average: str | None
    # How many reviews gave 1, 2, 3, 4 and 5 stars.
    distribution: list[NonnegativeInt] = Field(min_length=5, max_length=5)


class ReviewPage(ApiModel):
    summary: RatingSummary
    items: list[Review]
    page: Annotated[int, Field(strict=True, ge=1)]
    page_size: Annotated[int, Field(strict=True, ge=1, le=50)]
    total: NonnegativeInt


class RatingSummaries(ApiModel):
    items: list[RatingSummary]


class MyReview(ApiModel):
    # True once an order containing the product was delivered (COMPLETED).
    can_review: bool
    review: Review | None
    # The admin hid it: the owner still sees it, nobody else does.
    hidden: bool = False


class AdminReview(Review):
    product_id: UUID
    product_name: str
    customer_id: UUID
    is_hidden: bool


class AdminReviewPage(ApiModel):
    items: list[AdminReview]
    page: Annotated[int, Field(strict=True, ge=1)]
    page_size: Annotated[int, Field(strict=True, ge=1, le=100)]
    total: NonnegativeInt


class ReviewModeration(RequestModel):
    is_hidden: StrictBool


QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class QuestionInput(RequestModel):
    question: QuestionText


class AnswerInput(RequestModel):
    answer: AnswerText


class QuestionModeration(RequestModel):
    is_hidden: StrictBool


class Question(ApiModel):
    """As anyone sees it: no customer id, the author's shortened name only."""

    id: UUID
    author_name: str | None
    question: str
    answer: str | None
    created_at: UtcDatetime
    answered_at: UtcDatetime | None


class QuestionPage(ApiModel):
    items: list[Question]
    page: Annotated[int, Field(strict=True, ge=1)]
    page_size: Annotated[int, Field(strict=True, ge=1, le=50)]
    total: NonnegativeInt


class MyQuestion(Question):
    # The admin hid it: the asker still sees it, nobody else does.
    is_hidden: bool


class MyQuestions(ApiModel):
    items: list[MyQuestion]
    # False once the customer has QUESTION_PENDING_MAX unanswered questions on the product.
    can_ask: bool


class AdminQuestion(Question):
    product_id: UUID
    product_name: str
    customer_id: UUID
    is_hidden: bool


class AdminQuestionPage(ApiModel):
    items: list[AdminQuestion]
    page: Annotated[int, Field(strict=True, ge=1)]
    page_size: Annotated[int, Field(strict=True, ge=1, le=100)]
    total: NonnegativeInt


# Revenue report (admin). Days are Vietnam days; money of COMPLETED orders only.
ReportGroup = Literal["DAY", "MONTH"]


class RevenueTotals(ApiModel):
    order_count: NonnegativeInt
    revenue_amount: OutputMoney
    subtotal_amount: OutputMoney
    discount_amount: OutputMoney
    shipping_fee_amount: OutputMoney
    items_sold: NonnegativeInt
    average_order_amount: OutputMoney


class RevenuePoint(ApiModel):
    period: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}(-[0-9]{2})?$")]
    order_count: NonnegativeInt
    revenue_amount: OutputMoney


class TopProduct(ApiModel):
    product_id: UUID
    product_name: str
    product_sku: str
    quantity: NonnegativeInt
    revenue_amount: OutputMoney


class RevenueReport(ApiModel):
    from_date: Annotated[str, Field(alias="from")]
    to_date: Annotated[str, Field(alias="to")]
    group_by: ReportGroup
    time_zone: Literal["Asia/Ho_Chi_Minh"]
    totals: RevenueTotals
    series: list[RevenuePoint]
    top_products: list[TopProduct]


class BoughtTogether(ApiModel):
    """Products often in the same completed orders as one product, most often first; ids only."""

    days: Annotated[int, Field(strict=True, ge=1)]
    product_ids: list[UUID]


class BestSellers(ApiModel):
    """Products sold most in completed orders of the last days, best first; ids only."""

    days: Annotated[int, Field(strict=True, ge=1)]
    product_ids: list[UUID]


class OrderLookupInput(RequestModel):
    """Finding an order without signing in (DEC-32): its number and the delivery phone."""

    order_number: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ]
    phone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=30)]


class TrackedItem(ApiModel):
    name: str
    quantity: Quantity
    line_total_amount: OutputMoney


class TrackedStep(ApiModel):
    to_status: OrderStatus
    created_at: UtcDatetime


class TrackedOrder(ApiModel):
    """What a looked-up order shows: no address, phone, note, ids or reasons."""

    order_number: str
    status: OrderStatus
    payment_method: PaymentMethod
    payment_status: PaymentStatus | None
    # Shortened, as on reviews: "T. H. Thông".
    recipient_name: str | None
    items: list[TrackedItem]
    subtotal_amount: OutputMoney
    shipping_fee_amount: OutputMoney
    discount_amount: OutputMoney
    total_amount: OutputMoney
    currency: Literal["VND"]
    created_at: UtcDatetime
    history: list[TrackedStep]
