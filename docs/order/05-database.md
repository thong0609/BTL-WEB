# 05 — Database, snapshot và transaction

[Mục lục](README.md) · Trước: [HTTP](04-http-api.md) · Tiếp: [Workflow](06-message-va-workflow.md)

## 1. Các bảng trong `commerce_orders`

| Bảng | Vai trò / trường quan trọng |
| --- | --- |
| `orders` | Header: mã đơn, khách/email/locale, status, payment ID/status/version, địa chỉ, tiền, coupon snapshot, cờ chú ý, các mốc thời gian, version |
| `order_items` | Các dòng snapshot: productId, SKU, tên, catalogVersion, giá, số lượng, thành tiền |
| `order_status_history` | Từ/đến status, actor, lý do, thời gian, correlation/message ID |
| `order_workflows` | Một dòng mỗi đơn: phase/state, bước kho/tiền, reservationId, operation ID từng bước, retry, last error, version |
| `idempotency_requests` | Key/hash và response đã chấp nhận khi tạo đơn |
| `order_action_requests` | Key/hash/response action và body audit, actor, đơn |
| `outbox_messages` | Envelope/payload cần phát, route, trạng thái, lease, số lần thử/lỗi |
| `processed_messages` | Dấu xử lý inbox theo consumer/messageId, loại/version/hash |
| `coupons` | Quy tắc giảm, hiệu lực, giới hạn, version; lượt dùng tính từ đơn |
| `product_reviews` | Review riêng mỗi khách/sản phẩm, sao, nội dung, tên rút gọn, cờ ẩn |
| `product_questions` | Câu hỏi, khách/sản phẩm, tên snapshot, trả lời và cờ ẩn |

```mermaid
erDiagram
    orders ||--|{ order_items : contains
    orders ||--|| order_workflows : coordinates
    orders ||--|{ order_status_history : records
    orders ||--o{ order_action_requests : audits
    orders ||--o{ idempotency_requests : accepts
    coupons o|--o{ orders : applied_to
```

Outbox tham chiếu aggregate bằng type/id; inbox dùng ID message. Không suy diễn mọi liên kết logic đều là foreign key. Các ID service ngoài không có FK xuyên schema.

## 2. Snapshot giữ sự thật tại lúc mua

Đơn giữ nguyên tên/SKU/giá/version sản phẩm, tổng tiền, giảm giá/mã coupon và địa chỉ đã chốt. Sau này Catalog đổi tên/giá hay admin sửa coupon, đơn cũ không được tính lại. Email và locale của khách được lưu phục vụ thông báo; locale `vi`/`en`, mặc định `vi`.

`orders.payment_status` là góc nhìn Order đã ghi nhận về Payment; số tiền/giao dịch gốc vẫn do Payment sở hữu. `order_workflows.stock_step` mô tả tiến trình, không phải bảng tồn kho.

## 3. Những gì phải commit cùng nhau

| Thao tác | Ghi nguyên tử trong cùng transaction |
| --- | --- |
| Tạo đơn | Header + items + workflow + history + response idempotency + outbox giữ hàng và đổi trạng thái |
| Action | Khóa đơn/workflow → kiểm tra/replay → thay đổi dữ liệu + history nếu đổi status + command/event outbox + audit/response action |
| Nhận event | Dấu inbox + thay đổi đơn/workflow + history + công việc outbox tiếp theo |

Nếu transaction thất bại, cả nhóm thay đổi rollback. Nếu commit xong nhưng process chết trước khi gửi message, outbox vẫn còn. Không gọi service ngoài trong transaction nghiệp vụ để tránh giữ khóa trong lúc chờ mạng.

## 4. Đồng thời và ràng buộc

- Repository khóa đơn và workflow trước khi action hoặc event làm thay đổi chúng. Version tăng khi tiến trình thay đổi; recovery dùng version để loại kết quả đã lỗi thời.
- Hai request tạo cùng key: unique constraint chọn một kết quả thắng; phần ghi thử nằm trong savepoint, request thua đọc lại response đã commit. Chỉ conflict đúng constraint idempotency mới được chuyển thành replay.
- Đếm coupon dưới khóa dòng coupon khi tạo đơn; tránh vượt lượt cuối.
- Đọc danh sách/count và chi tiết dùng `REPEATABLE READ` để các truy vấn trong response nhìn cùng snapshot dữ liệu.
- DB kiểm tra tiền không âm, tổng tiền đúng công thức, giảm không quá subtotal, VND, số lượng 1–999, SKU/product không trùng trong đơn và mã đơn unique.
- Inbox còn dùng advisory lock theo consumer/messageId để chặn cùng message ID được xử lý đồng thời, kể cả payload bị đổi orderId.

Lịch sử status và audit action phục vụ hai mục đích khác nhau. Một lần bấm dispatch có audit nhưng status chưa đổi cho tới event xuất kho; một lần ghi ngoại lệ có audit nhưng không có history chuyển trạng thái.

## 5. Migration hiện có trên main

| Revision | Nội dung |
| --- | --- |
| `0001_base` | Nền service |
| `0002_order_tables` | Bảng đơn/workflow/idempotency/message |
| `0003_action_audit` | Body input action phục vụ audit |
| `0004_customer_email` | Email nhận thông báo |
| `0005_customer_locale` | Ngôn ngữ thông báo |
| `0006_payment_method_payos` | Bổ sung phương thức PAYOS |
| `0007_coupons` | Coupon và snapshot giảm giá |
| `0008_shipping_place` | Mã tỉnh/phường giao hàng |
| `0009_product_reviews` | Review sản phẩm |
| `0010_product_questions` | Hỏi đáp sản phẩm; head của code tại mốc tài liệu |

Head trong repository không chứng minh DB đang chạy đã nâng đến head. Kiểm tra `current/check` trước; API/worker không tự migrate. Runtime dùng `order_runtime`, migration dùng `order_migrator`.

Nguồn: [`models/`](../../apps/order-service/src/commerce_order/models), [`repositories/`](../../apps/order-service/src/commerce_order/repositories), [`migrations/versions/`](../../apps/order-service/migrations/versions).
