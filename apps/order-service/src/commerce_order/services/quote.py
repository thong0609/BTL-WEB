from datetime import UTC, datetime

from commerce_backend_common.errors import ServiceError
from commerce_order.api.schemas import Quote, QuoteInput, QuoteItem
from commerce_order.clients.catalog import CatalogClient
from commerce_order.domain.money import calculate_totals, line_total
from commerce_order.domain.shipping import ShippingPolicy


class QuoteService:
    def __init__(self, catalog: CatalogClient, shipping: ShippingPolicy | None) -> None:
        self.catalog = catalog
        self.shipping = shipping

    async def quote(self, request: QuoteInput, request_id: str) -> Quote:
        if self.shipping is None:
            raise ServiceError(503, "DEPENDENCY_UNAVAILABLE", "Shipping fee is not configured")
        shipping = self.shipping
        products = await self.catalog.products(
            [item.product_id for item in request.items], request_id
        )
        try:
            lines = [
                (products[item.product_id].price_amount, item.quantity) for item in request.items
            ]
            subtotal = sum(line_total(price, quantity) for price, quantity in lines)
            totals = calculate_totals(lines, shipping.fee(request.province_code, subtotal))
            items = [
                QuoteItem(
                    product_id=item.product_id,
                    sku=products[item.product_id].sku,
                    name=products[item.product_id].name,
                    quantity=item.quantity,
                    unit_price_amount=products[item.product_id].price_amount,
                    line_total_amount=products[item.product_id].price_amount * item.quantity,
                    catalog_version=products[item.product_id].version,
                )
                for item in request.items
            ]
            return Quote(
                items=items,
                subtotal_amount=totals.subtotal_amount,
                shipping_fee_amount=totals.shipping_fee_amount,
                total_amount=totals.total_amount,
                currency="VND",
                quoted_at=datetime.now(UTC),
                shipping_zone=shipping.zone(request.province_code),
                free_shipping_min_subtotal_amount=shipping.free_from_subtotal,
            )
        except ValueError as exc:
            raise ServiceError(
                400, "VALIDATION_ERROR", "Order amounts exceed supported limits"
            ) from exc
