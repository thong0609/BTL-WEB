# Thống kê kỹ thuật phiên bản `97b5cb9`

Bảng tổng hợp số liệu trích xuất tự động từ mã nguồn tại nhánh `main` (commit `97b5cb9`, sau PR #96) để đối chiếu nhất quán giữa mã nguồn, đặc tả hợp đồng và các bảng tổng hợp trong báo cáo học phần.

## 1. Kiến trúc và dịch vụ

- **Frontend (`apps/web`)**: Next.js `16.5.1`, React `19.3.1`, TypeScript `~5.9.3`, Tailwind CSS `4.3.3` — gồm **32 trang/route (`page.tsx`)** (18 trang cửa hàng/khách hàng/tài khoản/chính sách và 14 trang khu vực quản trị `/admin/*`).
- **API Gateway (`apps/api-gateway`)**: FastAPI — định tuyến **73 thao tác HTTP** trên **63 đường dẫn** (gồm 2 probe sức khỏe `/health/live`, `/health/ready`, `/api/v1/health` và 70 route nghiệp vụ `/api/v1/*`).
- **6 dịch vụ nghiệp vụ backend**: `identity-service`, `catalog-service`, `inventory-service`, `order-service`, `payment-service`, `notification-service` cùng gói dùng chung `packages/backend-common`.

## 2. Đặc tả API và phân bổ route Gateway

Theo đặc tả [openapi.yaml](../contracts/openapi.yaml): **65 đường dẫn**, **75 thao tác HTTP** (**20 công khai**, **55 yêu cầu xác thực**).

| Nhóm định tuyến trên Gateway | Tệp cấu hình | Số thao tác HTTP |
| --- | --- | --- |
| Health (`api.py` + probes) | `apps/api-gateway/src/commerce_gateway/api.py` | 3 (gồm `/health/live`, `/health/ready`) |
| Identity | `apps/api-gateway/src/commerce_gateway/identity.py` | 19 |
| Catalog | `apps/api-gateway/src/commerce_gateway/catalog.py` | 17 |
| Inventory | `apps/api-gateway/src/commerce_gateway/inventory.py` | 4 |
| Order | `apps/api-gateway/src/commerce_gateway/orders.py` | 29 |
| Payment | `apps/api-gateway/src/commerce_gateway/payments.py` | 1 |
| **Tổng cộng trên Gateway** | | **73** |

*(Ngoài các route công khai/quản trị đi qua Gateway, các dịch vụ còn có endpoint nội bộ/webhook riêng như `POST /internal/products/batch` trên `catalog-service` và webhook payOS trên `payment-service`.)*

## 3. Cơ sở dữ liệu và migration

Hệ thống dùng **6 schema PostgreSQL tách biệt** với tổng cộng **37 bảng dữ liệu** và **31 tệp Alembic migration**:

| Dịch vụ | Schema | Số bảng | Số tệp migration | Danh sách bảng |
| --- | --- | --- | --- | --- |
| `identity-service` | `commerce_identity` | 6 | 7 | `users`, `refresh_sessions`, `user_identities`, `password_reset_tokens`, `email_verification_tokens`, `user_addresses` |
| `catalog-service` | `commerce_catalog` | 5 | 6 | `categories`, `products`, `product_images`, `product_slugs`, `product_prices` |
| `inventory-service` | `commerce_inventory` | 7 | 3 | `stock_items`, `reservations`, `reservation_items`, `inventory_operations`, `stock_movements`, `processed_messages`, `outbox_messages` |
| `order-service` | `commerce_orders` | 11 | 10 | `coupons`, `idempotency_requests`, `order_action_requests`, `processed_messages`, `outbox_messages`, `orders`, `order_items`, `order_status_history`, `product_questions`, `product_reviews`, `order_workflows` |
| `payment-service` | `commerce_payments` | 7 | 3 | `payment_attempts`, `refund_attempts`, `payment_status_history`, `demo_configuration`, `demo_configuration_history`, `processed_messages`, `outbox_messages` |
| `notification-service` | `commerce_notifications` | 1 | 2 | `order_notifications` |
| **Tổng cộng** | **6 schema** | **37** | **31** | |

## 4. Danh sách 32 màn hình Frontend (`apps/web/src/app`)

- **Cửa hàng, đơn hàng & tài khoản (18 trang)**: `/`, `/products`, `/products/[slug]`, `/checkout`, `/orders`, `/orders/[id]`, `/orders/[id]/pay`, `/orders/pay/return`, `/orders/pay/cancel`, `/track`, `/account`, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/policies`, `/policies/[slug]`.
- **Khu vực quản trị (14 trang)**: `/admin`, `/admin/categories`, `/admin/products`, `/admin/products/new`, `/admin/products/[id]`, `/admin/products/[id]/edit`, `/admin/inventory`, `/admin/orders`, `/admin/orders/[id]`, `/admin/coupons`, `/admin/reviews`, `/admin/questions`, `/admin/reports`, `/admin/system`.

## 5. Bộ kiểm thử tự động

| Tầng kiểm thử | Công cụ | Số tệp tại `97b5cb9` | Quy mô ca kiểm thử |
| --- | --- | --- | --- |
| Backend (unit, API, integration, bảo mật) | `pytest` + `HTTPX` | 83 tệp (`tests/`) | 1.016 hàm `test_*` (trong đó 11 tệp / 205 hàm bảo mật & rate limit) |
| Frontend unit test | `tsx --test` (`node:test`) | 33 tệp (`apps/web/tests/*.test.ts`) | 270 ca kiểm thử (270/270 đạt) |
| Frontend trình duyệt (E2E) | Playwright `1.65.1` | 24 tệp (`apps/web/tests/browser/*.spec.ts`) | Chạy giả lập API ở trình duyệt trên Chromium |
