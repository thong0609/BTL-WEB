"""Put a few demo products on sale, for showing the crossed-out price. Local databases only.

A reduction is shown only for a product with 30 days of price history (DEC-21), and demo data
is created minutes before the demo. This tool moves the price history of a few demo products
40 days into the past, then cuts their price through Catalog's own ``change_price``, so the
same rule decides what is shown. It runs inside the Catalog container of the Docker stack:

    docker exec -i commerce-local-catalog-service-1 python - --apply < scripts/demo_sale.py

Dry run without ``--apply``. Refuses any database that is not the local stack's PostgreSQL
(host ``postgres``, ``localhost`` or ``127.0.0.1``): moving history back on a shared database
would fake real reductions. A product already showing a reduction is left alone.
"""

import asyncio
import sys
from urllib.parse import urlsplit

from sqlalchemy import select, text

from commerce_backend_common.database import Database
from commerce_catalog.db import SPEC
from commerce_catalog.models import Product
from commerce_catalog.pricing import change_price, database_now, shown_reference
from commerce_catalog.settings import Settings

# SKU -> new price. Demo prices from scripts/seed_demo.py.
SALES = {"MOU-002": 590_000, "MOU-003": 790_000, "KEY-001": 990_000}
AGE = "40 days"
LOCAL_HOSTS = {"postgres", "localhost", "127.0.0.1"}


async def main(apply: bool) -> int:
    settings = Settings()
    url = settings.database_url.get_secret_value() if settings.database_url else ""
    host = urlsplit(url).hostname or ""
    if host not in LOCAL_HOSTS:
        print(f"Refused: database host {host!r} is not the local stack.", file=sys.stderr)
        return 1
    database = Database(settings, SPEC)
    try:
        async with database.session() as session, session.begin():
            now = await database_now(session)
            for sku, price in SALES.items():
                product = await session.scalar(
                    select(Product).where(Product.sku == sku).with_for_update()
                )
                if product is None:
                    print(f"{sku}: not found (run the demo seed first)")
                    continue
                if shown_reference(product, now) is not None:
                    print(f"{sku}: already on sale, left alone")
                    continue
                if price >= product.price_amount:
                    print(f"{sku}: price is {product.price_amount}, not above {price}; skipped")
                    continue
                if not apply:
                    print(f"{sku}: would cut {product.price_amount} -> {price}")
                    continue
                for statement in (
                    "UPDATE commerce_catalog.product_prices"
                    f" SET started_at = started_at - interval '{AGE}' WHERE product_id = :id",
                    "UPDATE commerce_catalog.products"
                    f" SET price_started_at = price_started_at - interval '{AGE}' WHERE id = :id",
                ):
                    await session.execute(text(statement), {"id": product.id})
                await session.refresh(product)
                old = product.price_amount
                await change_price(session, product, price)
                product.version += 1  # as an admin edit does: quotes see the new version
                print(f"{sku}: {old} -> {price}, crossed out {product.compare_at_price_amount}")
            if not apply:
                print("Dry run: nothing changed. Add --apply to write.")
    finally:
        await database.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main("--apply" in sys.argv[1:])))
