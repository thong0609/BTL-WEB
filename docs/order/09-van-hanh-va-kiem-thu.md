# 09 — Chạy, kiểm thử và tìm lỗi

[Mục lục](README.md) · Trước: [Chức năng bổ sung và web](08-chuc-nang-bo-sung-va-frontend.md)

Các lệnh dưới đây chạy từ root repository bằng PowerShell. Mục này hướng dẫn vận hành theo code; không phải biên bản các lệnh đã được chạy trong lần viết tài liệu.

## 1. Những tiến trình phải có

Để đi hết luồng đặt hàng: Identity, Catalog, Inventory, Order, Payment API; DB đã migrate; RabbitMQ; worker Order, Inventory, Payment; Gateway và web nếu thử giao diện. Notification worker/SMTP cần cho email nhưng không quyết định kết quả đơn.

Order API mặc định port 3004, schema `commerce_orders`. API khởi tạo HTTP client/DB/broker theo cấu hình; **không chạy vòng lặp worker**. Health thành công chỉ chứng minh các kiểm tra health tương ứng, không chứng minh chuỗi giữ kho/thu tiền đã chạy.

## 2. Cấu hình theo nhóm

| Nhóm | Biến cần chú ý |
| --- | --- |
| DB | `DATABASE_ENABLED`, `DATABASE_URL`, `MIGRATION_DATABASE_URL`, SSL/CA theo môi trường |
| Danh tính/sản phẩm | `IDENTITY_BASE_URL`, `CATALOG_BASE_URL`, `CATALOG_SERVICE_TOKEN` |
| Broker | `BROKER_ENABLED`, `BROKER_URL` và vhost đúng môi trường |
| Ship | `SHIPPING_FEE_AMOUNT` hoặc đủ phí vùng, `SHIPPING_ORIGIN_PROVINCE`, `FREE_SHIPPING_MIN_SUBTOTAL` |
| Recovery | `INVENTORY_BASE_URL`, `PAYMENT_BASE_URL`, token nội bộ, `ORDER_RECOVERY_*` |
| Worker | `ORDER_OUTBOX_*`, `ORDER_EVENT_*`, `ORDER_WORKER_POLL_SECONDS` |

Order đọc `.env` riêng ở `apps/order-service/.env`; tham khảo [mẫu env](../../apps/order-service/.env.example) và [`settings.py`](../../apps/order-service/src/commerce_order/settings.py). Không ghi đè `.env` đã cấu hình. URL service là HTTP(S) origin không chứa credential/path/query; container dùng hostname service, không dùng localhost để gọi container khác.

## 3. Kiểm tra DB và chạy native

```powershell
.\.venv\Scripts\python.exe scripts/database.py current --service order-service
.\.venv\Scripts\python.exe scripts/database.py check --service order-service
.\.venv\Scripts\python.exe scripts/database.py inspect --service order-service
```

Code head hiện là `0010_product_questions`; môi trường mới hoặc chưa nâng cấp cần review migration rồi chạy bằng migrator trên đúng DB:

```powershell
.\.venv\Scripts\python.exe scripts/database.py upgrade --service order-service --apply
```

Chạy từng tiến trình ở terminal riêng, sau khi đã cấu hình các phụ thuộc:

```powershell
.\.venv\Scripts\python.exe scripts/dev.py infra dev init
.\.venv\Scripts\python.exe scripts/dev.py infra dev up
.\.venv\Scripts\python.exe scripts/dev.py run order-service --broker configured
```

```powershell
.\.venv\Scripts\python.exe scripts/dev.py worker order-service --mode all --broker local
```

```powershell
.\.venv\Scripts\python.exe scripts/dev.py run api-gateway
npm.cmd --prefix apps/web run dev
```

Gateway/web ở hai terminal riêng. Worker Inventory/Payment cũng phải chạy theo [hướng dẫn dự án](../development/HUONG-DAN-CHAY-DU-AN.md). Chọn `--broker configured` cho worker khi dùng BROKER_URL trong env. Tránh chạy hai stack vô tình cùng tiêu thụ broker/DB chung.

## 4. Mode worker

| Mode | Công việc |
| --- | --- |
| `monitor` | Mặc định; chỉ kiểm tra kết nối, không xử lý nghiệp vụ |
| `outbox` | Phát command và event đã lưu |
| `consumer` | Nhận event kho/tiền và áp inbox/handler |
| `all` | Outbox + consumer; thêm recovery khi được bật |
| `recovery` | Chạy job đối chiếu tường minh; cần DB và HTTP phụ thuộc, không cần broker cho mode này |

Entry point trực tiếp: `python -m commerce_order.worker --run --mode all`. Không có `--run` chỉ in help. `--once` chạy một lượt/batch hữu hạn, không chờ cả đơn hoàn thành. API/worker không tự migrate.

Compose và chi tiết profile `order-workers` xem [runbook](runbook.md). Khả năng chạy profile không chứng minh DB/token/email môi trường đã đúng.

## 5. Kiểm thử: đọc gì và chạy gì?

| Mục tiêu | Test trong `tests/order/` |
| --- | --- |
| Tiền/ship/schema/guard | `test_money.py`, `test_shipping.py`, `test_schemas.py`, `test_transitions.py` |
| Quote/create/auth/key | `test_checkout_quote.py`, `test_checkout_api.py`, `test_idempotency_and_auth.py`, `test_identity_verifier.py` |
| DB/ghi/đọc/action | `test_models.py`, `test_order_database.py`, `test_persistence_and_queries.py`, `test_lifecycle_api.py` |
| Worker/message/outbox | `test_worker_contracts.py`, `test_worker_database.py`, `test_worker_rabbitmq.py`, `test_outbox_resilience.py`, `test_lifecycle_broker.py` |
| Recovery | `test_recovery_client.py`, `test_recovery_database.py` |
| Bổ sung | `test_coupons.py`, `test_reviews.py`, `test_questions.py`, `test_reports.py`, `test_lookup.py` |
| Contract/release | `test_contract.py`, `test_release_checks.py` |

Nhóm domain có thể chạy nhanh:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/order/test_money.py tests/order/test_shipping.py tests/order/test_schemas.py tests/order/test_transitions.py
```

Kiểm tra rộng theo workflow dự án, có Docker/DB/broker test disposable khi suite yêu cầu:

```powershell
.\.venv\Scripts\python.exe scripts/dev.py lint backend
.\.venv\Scripts\python.exe scripts/dev.py typecheck backend
.\.venv\Scripts\python.exe scripts/dev.py test backend --integration
npm.cmd --prefix apps/web test
npm.cmd --prefix apps/web run typecheck
npm.cmd --prefix apps/web run test:e2e
```

Không trỏ các fixture có truncate/reset vào DB dùng chung. Không chạy build/dev/e2e cùng lúc trong một thư mục web. Số test cũ trong `test-results.md` là lịch sử; xác nhận mới phải dựa trên lần chạy mới.

## 6. Chẩn đoán theo nơi đang chờ

| Dấu hiệu | Theo dõi tiếp |
| --- | --- |
| 401/403 | Token, Identity `/users/me`, ACTIVE/role/emailVerified |
| Quote 503 | Catalog URL/token/response, đủ cấu hình phí ship |
| PRICE_CHANGED | `details.quote`, giá/version/ship/discount khách đã xác nhận |
| PROCESSING, stock RESERVE_PENDING | Outbox ReserveStock → broker → Inventory worker → event → Order consumer |
| PROCESSING, stock RESERVED | Command Payment và Payment worker; PAYOS PENDING có thể đang chờ khách trả tiền |
| PREPARING, COMMIT_PENDING | CommitStock, Inventory, StockCommitted/Failed |
| SHIPPING, COLLECT_PENDING | RecordCodCollection và CodCollected |
| CANCELLING lâu | Xem riêng stock RELEASE_PENDING và nhánh CANCEL_PENDING/REFUND_PENDING; giữ nhánh đã xong |
| NEEDS_ATTENTION | last_error, số lần retry, event/command bị từ chối, snapshot/recovery |
| Event dead queue | Mã lỗi, order/operation/correlation/causation, command gốc và payload/version |
| Đơn xong nhưng không email | Outbox OrderStatusChanged → Notification worker → SMTP, email/locale snapshot |

Đọc theo thứ tự: HTTP requestId → orderId → workflow → outbox messageId/operationId → log service sở hữu → event → inbox/history. Không sửa status trực tiếp để “thông” luồng; không tạo event thành công giả hoặc đổi operation để lặp lại giao dịch chưa rõ kết quả. Khi trao đổi lỗi chỉ chia sẻ ID/mã lỗi cần thiết, không đưa token hay dữ liệu người nhận vào log/chat.

## 7. Tự kiểm tra mức độ hiểu

Bạn nắm được lõi Order khi giải thích được: tại sao POST 202 vẫn PROCESSING; vì sao PAYOS Initialized chưa đủ xác nhận; vì sao dispatch chưa đổi SHIPPING; vì sao COD complete phải đợi event; khi nào CANCELLING thành CANCELLED; timeout phải retry key nào; outbox/inbox cứu lỗi gì; recovery dựa vào bằng chứng nào; doanh thu dùng created_at hay completed_at.
