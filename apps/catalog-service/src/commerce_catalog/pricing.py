"""The crossed-out "was" price, taken from the price history and never typed in.

Rules (close to the EU rule for announced price reductions):

* Every price a product has is kept in ``product_prices``: a row starts when the price was
  set and lasts until the next row starts.
* When the price is set lower, the reference is the **lowest** price the product had at any
  moment of the ``REFERENCE_WINDOW`` before that change. A product whose history does not
  reach back that far has no reference: otherwise a new product could be listed at an
  invented price and cut a minute later. It is shown crossed out only when
  it is higher than the new price. Raising the price for a day and cutting it back therefore
  shows no reduction: the old low price is still inside the window.
* The reduction is shown for ``DISPLAY_WINDOW`` after the change. After that the price is just
  the price, so nothing is "on sale" forever.
* Raising the price, or setting the same price, clears the reference.

Times come from the database clock (``now()``), the same clock that wrote the history rows.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_catalog.models import Product, ProductPrice

REFERENCE_WINDOW: Final = timedelta(days=30)
DISPLAY_WINDOW: Final = timedelta(days=30)


async def database_now(session: AsyncSession) -> datetime:
    return (await session.execute(select(func.now()))).scalar_one()


async def lowest_price_since(
    session: AsyncSession, product_id: UUID, since: datetime, until: datetime
) -> int | None:
    """Lowest price in effect at any moment of [since, until).

    None when the history starts after ``since``: the whole window must be known.
    """
    in_window = select(ProductPrice.price_amount).where(
        ProductPrice.product_id == product_id,
        ProductPrice.started_at > since,
        ProductPrice.started_at < until,
    )
    # The price that was already in effect when the window opened.
    at_start = (
        select(ProductPrice.price_amount)
        .where(ProductPrice.product_id == product_id, ProductPrice.started_at <= since)
        .order_by(ProductPrice.started_at.desc())
        .limit(1)
    )
    opening = (await session.scalars(at_start)).all()
    if not opening:
        return None
    return min([*(await session.scalars(in_window)).all(), *opening])


def first_price(session: AsyncSession, product: Product) -> None:
    """History row of a new product. ``now()`` is the transaction's start time in PostgreSQL,
    the same value the ``price_started_at`` default takes in this transaction."""
    session.add(
        ProductPrice(
            id=uuid4(),
            product_id=product.id,
            price_amount=product.price_amount,
            started_at=func.now(),
        )
    )


def record_price(session: AsyncSession, product: Product, now: datetime) -> None:
    session.add(
        ProductPrice(
            id=uuid4(), product_id=product.id, price_amount=product.price_amount, started_at=now
        )
    )
    product.price_started_at = now


async def change_price(session: AsyncSession, product: Product, new_price: int) -> None:
    """Set the price, keep the history and work out the reference. Caller holds the row lock."""
    if new_price == product.price_amount:
        return
    now = await database_now(session)
    lowest = await lowest_price_since(session, product.id, now - REFERENCE_WINDOW, now)
    product.price_amount = new_price
    product.compare_at_price_amount = lowest if lowest is not None and lowest > new_price else None
    record_price(session, product, now)


def shown_reference(product: Product, now: datetime) -> tuple[int, datetime] | None:
    """(crossed-out price, end of the display) while the reduction is shown, else None."""
    if product.compare_at_price_amount is None:
        return None
    ends = product.price_started_at + DISPLAY_WINDOW
    return (product.compare_at_price_amount, ends) if now < ends else None
