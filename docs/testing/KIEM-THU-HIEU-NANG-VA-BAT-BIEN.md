# Hướng dẫn kiểm thử hiệu năng và kiểm tra bất biến dữ liệu

Tài liệu mô tả cách sử dụng hai công cụ độc lập bổ sung cho [Kế hoạch kiểm thử](KE-HOACH-KIEM-THU.md) (mục 4 và mục 5) mà không làm thay đổi mã nguồn ứng dụng đang triển khai:

1. [`scripts/load_test.py`](../../scripts/load_test.py): đo độ trễ (p50, p95, p99), thông lượng (RPS) và tỉ lệ lỗi của các endpoint công khai Catalog/Gateway.
2. [`scripts/check_invariants.py`](../../scripts/check_invariants.py): kiểm tra 9 bất biến dữ liệu sau các kịch bản demo hoặc kiểm thử lỗi.

## 1. Kiểm thử tải bằng `scripts/load_test.py`

### Quy tắc an toàn

- Mặc định script **chỉ cho phép** gửi tải tới `localhost`, `127.0.0.1` hoặc `::1`.
- Chỉ truyền cờ `--allow-remote` khi đã kiểm tra giới hạn tài nguyên / điều khoản của nền tảng triển khai và sử dụng mức tải thấp phù hợp.
- Không truyền thông tin đăng nhập trong URL.

### Các kịch bản có sẵn

| Kịch bản | Endpoint gọi luân phiên |
| --- | --- |
| `catalog-list` | `GET /api/v1/categories`, `GET /api/v1/products?page=1&pageSize=20` |
| `catalog-search` | `GET /api/v1/products?q=ban+phim`, `GET /api/v1/products/suggest?q=chuot` |
| `catalog-facets` | `GET /api/v1/products/facets`, `GET /api/v1/products?page=1&pageSize=20&sort=PRICE_ASC` |
| `mixed` | Kết hợp cả 4 endpoint trên |

### Lệnh chạy trên môi trường cục bộ

Khởi chạy stack cục bộ theo [Hướng dẫn chạy bằng Docker](../development/CHAY-BANG-DOCKER.md), sau đó đo trực tiếp trên Gateway (`http://127.0.0.1:3000`):

```powershell
.\.venv\Scripts\python.exe scripts/load_test.py --base-url http://127.0.0.1:3000 --scenario mixed --concurrency 20 --requests 400 --format markdown
```

Có thể đổi `--format` sang `text` hoặc `json` để lưu kết quả thô.

### Kết quả đo baseline lớp định tuyến Gateway (in-process ASGI)

Để kiểm chứng hoạt động của script và tách riêng chi phí định tuyến/logging của `api-gateway` (chưa bao gồm độ trễ mạng và truy vấn PostgreSQL thật), kết quả đo trực tiếp bằng `httpx.ASGITransport` với upstream giả lập trên Windows 11, Python 3.12.8 tại commit `97b5cb9`:

| Kịch bản | Cấu hình tải | Trung vị (p50) | Phân vị 95 (p95) | RPS | Tỉ lệ lỗi |
| --- | --- | --- | --- | --- | --- |
| `catalog-list` | 10 users / 200 req | 5.20 ms | 7.22 ms | 185.78 | 0.00% |
| `catalog-search` | 10 users / 200 req | 5.47 ms | 7.74 ms | 177.64 | 0.00% |
| `catalog-facets` | 10 users / 200 req | 4.93 ms | 6.31 ms | 198.83 | 0.00% |
| `mixed` | 20 users / 400 req | 5.12 ms | 7.13 ms | 189.70 | 0.00% |

> Lưu ý: số liệu trên phản ánh riêng tầng FastAPI Gateway + middleware JSON logging, **không thay thế** cho phép đo trên hệ thống có PostgreSQL thật. Khi đo để lập báo cáo cuối, cần chạy lệnh với stack Docker cục bộ hoặc môi trường triển khai có cấu hình tương đương và ghi rõ tài nguyên máy chủ.

## 2. Kiểm tra bất biến dữ liệu bằng `scripts/check_invariants.py`

Script thực thi 9 truy vấn chỉ đọc (`READ ONLY` transaction) khớp mục 4 của [Kế hoạch kiểm thử](KE-HOACH-KIEM-THU.md):

| Mã | Phạm vi | Điều kiện bất biến |
| --- | --- | --- |
| `INV-01` | `commerce_inventory` | `0 <= reserved_quantity <= on_hand_quantity` trên `stock_items` |
| `INV-02` | `commerce_inventory` | Tổng `reservation_items.quantity` của các bản ghi `RESERVED` khớp `stock_items.reserved_quantity` |
| `INV-03` | `commerce_inventory` | Không có reservation nào vừa có `released_at` vừa có `committed_at` |
| `CAT-01` | `commerce_catalog` | `price_amount >= 0`, `compare_at_price_amount > price_amount` (khi có), `sku`/`slug` không rỗng |
| `ORD-01` | `commerce_orders` | `subtotal_amount = SUM(order_items.line_total_amount)`, `0 <= discount <= subtotal`, `total = subtotal - discount + fee` |
| `ORD-02` | `commerce_orders` | Không có đơn `COMPLETED` nào có `payment_status <> 'SUCCEEDED'` |
| `PAY-01` | `commerce_payments` | Tối đa 1 bản ghi thanh toán mỗi đơn và tối đa 1 bản ghi hoàn tiền mỗi giao dịch thanh toán |
| `X-01` | Liên schema | Không có đơn `CANCELLED` nào vẫn còn reservation ở trạng thái `RESERVED` |
| `X-02` | Liên schema | Không có đơn `CANCELLED` nào còn thanh toán chưa kết thúc (`PENDING`, `AWAITING_COLLECTION`, `REFUND_PENDING`) |

### Lệnh sử dụng

Xem danh sách bất biến mà không cần kết nối DB:

```powershell
.\.venv\Scripts\python.exe scripts/check_invariants.py --list
```

Chạy đối chiếu trên PostgreSQL sau khi hệ thống demo đã dừng xử lý các tác vụ nền (đặt chuỗi kết nối qua biến môi trường để không lưu lịch sử lệnh):

```powershell
$env:INVARIANT_DATABASE_URL = "postgresql://<role>:<password>@<host>:<port>/<database>"
.\.venv\Scripts\python.exe scripts/check_invariants.py --json
```

Script trả mã thoát `0` khi cả 9 bất biến đều có `violation_count = 0` và `1` nếu phát hiện sai lệch.
