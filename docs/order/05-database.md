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

