# 04 — HTTP API và xác thực

[Mục lục](README.md) · Trước: [Checkout](03-checkout-va-tinh-tien.md) · Tiếp: [Database](05-database.md)

## 1. Quy ước chung

Tất cả đường dẫn dưới đây bắt đầu bằng `/api/v1`. JSON dùng camelCase, UUID là chuỗi, tiền là chuỗi số nguyên VND, timestamp là thời gian UTC có múi giờ. Body ghi dữ liệu dùng `application/json`.

Request cần đăng nhập gửi `Authorization: Bearer <access-token>`. Order gọi **Identity `GET /api/v1/users/me` mỗi lần**, kiểm tra tài khoản ACTIVE và vai trò; không tự tin `X-User-Id`/`X-Role`, không cache danh tính. Tạo đơn còn yêu cầu email đã xác minh. ADMIN không dùng nhóm API CUSTOMER để đặt hàng.

Gateway chuyển tiếp auth, `Idempotency-Key`, request ID và các query được cho phép. Gateway timeout trả 504 nghĩa là kết quả có thể chưa rõ; không được suy ra Order chưa ghi dữ liệu. API riêng tư trả `Cache-Control: no-store`.

## 2. API vòng đời đơn

| Method | Path sau `/api/v1` | Quyền | Body / query chính | Thành công |
| --- | --- | --- | --- | --- |
| POST | `/orders/quote` | CUSTOMER | `items`, `provinceCode?`, `couponCode?` | 200 Quote |
| POST | `/orders` | CUSTOMER, email verified | CreateOrder; cần key | 202 OrderAccepted |
| GET | `/orders` | CUSTOMER | `page=1`, `pageSize=20`, `status?` | 200 đơn của mình |
| GET | `/orders/{id}` | CUSTOMER chủ đơn | UUID đơn | 200 Order |
| POST | `/orders/{id}/cancel` | CUSTOMER chủ đơn | `reason`; cần key | 202 ActionResult |
| GET | `/admin/orders` | ADMIN | Phân trang, `status?`, `q?`, `attention=false` | 200 OrderPage |
| GET | `/admin/orders/summary` | ADMIN | Không | 200 đếm theo status và cần chú ý |
| GET | `/admin/orders/{id}` | ADMIN | UUID đơn | 200 Order |
| POST | `/admin/orders/{id}/confirm` | ADMIN | Không body hoặc `{}`/`null`; cần key | 200 ActionResult |
| POST | `/admin/orders/{id}/cancel` | ADMIN | `reason`; cần key | 202 ActionResult |
| POST | `/admin/orders/{id}/dispatch` | ADMIN | Không body hoặc `{}`/`null`; cần key | 202 ActionResult |
| POST | `/admin/orders/{id}/complete` | ADMIN | `delivered: true`, COD thêm `codCollected: true`; cần key | 202 ActionResult |
| POST | `/admin/orders/{id}/exceptions` | ADMIN | `reason`; cần key | 200 ActionResult |
| POST | `/order-lookup` | Công khai | `orderNumber`, `phone` | 200 TrackedOrder |

PageSize tối đa 100 cho đơn. `reason` là chuỗi sau trim, dài 1–1000. Confirm/dispatch không nhận các field tùy ý. Complete không nhận `"true"` hoặc `1` thay boolean `true`.

Admin `q` tìm chuỗi con trong **mã đơn**, không tìm tên/số điện thoại khách. Danh sách xếp mới trước theo createdAt rồi id. `attention=true` lấy đơn có cờ requiresAttention hoặc workflow NEEDS_ATTENTION.

HTTP 202 là chấp nhận xử lý, không hứa action đã xong. Complete trả 202 cả nhánh tiền trả trước có thể hoàn tất ngay trong transaction. Điều kiện được thực hiện xem [phần 02](02-nghiep-vu-va-trang-thai.md).

## 3. Response cốt lõi

| Kiểu | Nội dung cần đọc |
| --- | --- |
| Quote | `items` có SKU/tên/số lượng/giá/version; subtotal, discount, ship, total, currency, `quotedAt`, vùng ship/ngưỡng miễn ship |
| OrderAccepted | `orderId`, `orderNumber`, `status` |
| Order | Snapshot tiền/items, người nhận, customerId, phương thức và trạng thái tiền, `workflow`, `history`, `allowedActions` |
| ActionResult | `orderId`, `status`, `workflowState` |
| OrderPage | `items`, `page`, `pageSize`, `total`; mỗi item là bản tóm tắt, không phải Order đầy đủ |
| OrderStatusCounts | `byStatus`, `requiresAttention`, `total` |

`history` là lịch sử chuyển trạng thái, không phải toàn bộ audit action. Ngoại lệ giao hàng lưu ở audit mà không tạo chuyển trạng thái giả. `workflow` công khai gồm `phase`, `state`, `requiresAttention`; các operation ID/last error chi tiết nằm trong dữ liệu nội bộ.

