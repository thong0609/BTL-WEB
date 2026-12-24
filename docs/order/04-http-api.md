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

## 4. Toàn bộ nhóm API bổ sung

| Nhóm | Method và path sau `/api/v1` | Quyền / mục đích |
| --- | --- | --- |
| Coupon | GET, POST `/admin/coupons`; PATCH `/admin/coupons/{id}` | ADMIN xem/tạo/sửa; POST 201, PATCH cần `expectedVersion` |
| Review công khai | GET `/products/{product_id}/reviews`; GET `/reviews/summary?productId=…` | Danh sách và thống kê sao; batch tối đa 100 productId |
| Review cá nhân | GET, PUT, DELETE `/products/{product_id}/reviews/mine` | CUSTOMER xem/ghi/xóa của mình; DELETE 204 |
| Kiểm duyệt review | GET `/admin/reviews`; PATCH `/admin/reviews/{review_id}` | ADMIN; patch `{ "isHidden": true/false }` |
| Hỏi đáp công khai | GET `/products/{product_id}/questions` | Câu đã trả lời và không ẩn |
| Hỏi đáp cá nhân | GET, POST `/products/{product_id}/questions/mine` | CUSTOMER; POST `{ "question": "…" }`, trả 201 |
| Quản trị hỏi đáp | GET `/admin/questions`; PUT `/admin/questions/{question_id}/answer`; PATCH `/admin/questions/{question_id}` | ADMIN trả lời `{ "answer": "…" }`, kiểm duyệt `{ "isHidden": … }` |
| Doanh thu | GET `/admin/reports/revenue?from=YYYY-MM-DD&to=YYYY-MM-DD&groupBy=DAY` | ADMIN; groupBy DAY hoặc MONTH |
| Bán chạy | GET `/best-sellers?limit=8` | Công khai; limit tối đa 12 |
| Mua kèm | GET `/products/{id}/bought-together?limit=4` | Công khai; limit tối đa 8 |

Review/hỏi đáp công khai: page mặc định 1, pageSize 10, tối đa 50; admin mặc định pageSize 20, tối đa 100. Admin review lọc `hidden`, `productId`; admin question lọc `state=PENDING|ANSWERED|HIDDEN`, `productId`. API summary review dùng query `productId` lặp lại. API review/hỏi đáp công khai cache 60 giây; gợi ý bán chạy/mua kèm cache 300 giây.

Xem quy tắc đầy đủ của các chức năng này ở [phần 08](08-chuc-nang-bo-sung-va-frontend.md), coupon ở [phần 03](03-checkout-va-tinh-tien.md).

## 5. Tra cứu không đăng nhập

Cần đúng **cả mã đơn và số điện thoại nhận hàng**. Mã được chuẩn hóa hoa/thường, bỏ khoảng trắng/`#`/`-`; điện thoại bỏ ký tự phân cách và quy đổi đầu số Việt Nam theo code. Sai một trong hai trả 404 giống không tồn tại.

Sau 5 lần sai trên một mã đơn trong cửa sổ 15 phút, mã đó bị chặn tạm với 429, kể cả cặp đúng. Bộ giới hạn hiện nằm trong bộ nhớ **từng process**, tối đa 10.000 key; chưa phải giới hạn dùng chung giữa các replica.

TrackedOrder chỉ trả mã/trạng thái đơn, tiền, tên người nhận rút gọn, tên/số lượng/thành tiền items, lịch sử gồm trạng thái và thời gian. Không trả địa chỉ, điện thoại, note, UUID hoặc lý do nội bộ; không cung cấp action sửa đơn.

## 6. Nhóm lỗi và cách client xử lý

| HTTP / code tiêu biểu | Ý nghĩa / xử lý |
| --- | --- |
| 400 `VALIDATION_ERROR` | Sửa input trước khi gửi lại |
| 401 `AUTH_INVALID` | Phiên/token không hợp lệ |
| 403 `FORBIDDEN`, `EMAIL_NOT_VERIFIED` | Sai quyền, tài khoản không được phép hoặc cần xác minh email |
| 404 `NOT_FOUND` | Không có tài nguyên trong phạm vi được xem; không tiết lộ đơn người khác |
| 409 `PRICE_CHANGED` | Đọc `details.quote`, yêu cầu khách xác nhận giá mới |
| 409 `IDEMPOTENCY_CONFLICT` | Cùng key nhưng khác ý định; không tiếp tục đổi body dưới key đó |
| 409 `ORDER_STATE_CONFLICT` | Đọc lại đơn và allowedActions |
| 409 `COUPON_*` | Coupon hết hạn/hết lượt/không đạt điều kiện; cập nhật báo giá |
| 429 `RATE_LIMITED` | Tôn trọng thời gian chờ của tra cứu |
| 503 `AUTH_UNAVAILABLE`, `DEPENDENCY_UNAVAILABLE`, `ORDER_STATE_UNAVAILABLE` | Phụ thuộc hoặc dữ liệu trạng thái chưa sẵn sàng |
| Gateway 502/504, mất mạng, response không hợp lệ | Kết quả ghi có thể chưa rõ; giữ pending request và key |

Lỗi chuẩn có `code`, `message`, `requestId` và `details` nếu cần. Danh sách trên là nhóm tiêu biểu; schema/router và store từng tính năng là nguồn chi tiết.

Nguồn: [`api/`](../../apps/order-service/src/commerce_order/api), [`clients/identity.py`](../../apps/order-service/src/commerce_order/clients/identity.py), [`services/lookup.py`](../../apps/order-service/src/commerce_order/services/lookup.py), [Gateway](../../apps/api-gateway/src/commerce_gateway/orders.py).
