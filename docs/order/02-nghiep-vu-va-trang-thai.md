# 02 — Nghiệp vụ, trạng thái và quyền thao tác

[Mục lục](README.md) · Trước: [Tổng quan](01-tong-quan.md) · Tiếp: [Checkout](03-checkout-va-tinh-tien.md)

## 1. Bốn loại trạng thái

| Nhóm | Trả lời câu hỏi | Ví dụ |
| --- | --- | --- |
| `OrderStatus` | Đơn đang ở giai đoạn kinh doanh nào? | `PREPARING`, `SHIPPING` |
| `PaymentStatus` | Payment đã xác nhận kết quả gì? | `AWAITING_COLLECTION`, `SUCCEEDED` |
| `StockStep` / `PaymentStep` | Order đang đợi bước kỹ thuật nào? | `COMMIT_PENDING`, `REFUND_PENDING` |
| Workflow `phase` / `state` | Đang điều phối việc gì và có đang chạy không? | `CANCELLATION` / `WAITING` |

`paymentStatus = null` nghĩa là Order chưa có trạng thái được Payment xác nhận. `IDLE / DONE` nghĩa là không có workflow đang chờ, **không có nghĩa đơn đã giao xong**: đơn `AWAITING_CONFIRMATION` cũng có thể ở `IDLE / DONE`.

Phase gồm `CHECKOUT`, `IDLE`, `CANCELLATION`, `DISPATCH`, `COMPLETION`. State gồm `RUNNING`, `WAITING`, `DONE`, `NEEDS_ATTENTION`. Cờ `requiresAttention` báo cần kiểm tra; có thể được đặt bởi workflow lỗi hoặc admin ghi ngoại lệ giao hàng.

## 2. Vòng đời đơn

```mermaid
stateDiagram-v2
    [*] --> PROCESSING: chấp nhận tạo đơn
    PROCESSING --> AWAITING_CONFIRMATION: đã giữ hàng và payment sẵn sàng
    PROCESSING --> REJECTED: giữ hàng thất bại
    PROCESSING --> CANCELLING: thanh toán thất bại
    AWAITING_CONFIRMATION --> PREPARING: admin xác nhận
    AWAITING_CONFIRMATION --> CANCELLING: hủy hợp lệ
    PREPARING --> CANCELLING: admin hủy hợp lệ
    PREPARING --> SHIPPING: nhận StockCommitted
    SHIPPING --> COMPLETED: xác nhận giao và đủ điều kiện tiền
    CANCELLING --> CANCELLED: kho và tiền đã xử lý xong
```

| Trạng thái | Ý nghĩa chính xác |
| --- | --- |
| `PROCESSING` | Đã ghi nhận đơn; đang giữ hàng/khởi tạo hoặc đợi thanh toán |
| `AWAITING_CONFIRMATION` | Kho đã giữ, payment đủ điều kiện, chờ cửa hàng xác nhận |
| `PREPARING` | Admin đã xác nhận; có thể đang chờ kết quả xuất kho |
| `SHIPPING` | Đã có bằng chứng xuất kho, đang giao |
| `COMPLETED` | Đã xác nhận giao; COD đã có kết quả thu tiền |
| `CANCELLING` | Đang bù trừ, chưa được kết luận hủy xong |
| `CANCELLED` | Đã giải phóng hàng và xử lý nhánh tiền cần thiết |
| `REJECTED` | Không giữ được hàng; không đi tiếp khởi tạo payment |

