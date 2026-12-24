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

