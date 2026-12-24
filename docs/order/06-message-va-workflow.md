# 06 — Message và workflow xuyên service

[Mục lục](README.md) · Trước: [Database](05-database.md) · Tiếp: [Độ tin cậy](07-do-tin-cay-va-phuc-hoi.md)

## 1. Danh tính của một công việc

| Trường | Dùng để làm gì? |
| --- | --- |
| `orderId` | Đơn chịu tác động |
| `operationId` | Một thao tác nghiệp vụ cụ thể, ví dụ lần giữ kho của đơn |
| `messageId` | Định danh envelope để chống message lặp |
| `correlationId` | Nối chuỗi xử lý của workflow để truy vết |
| `causationId` | Message trực tiếp gây ra kết quả; event kho/tiền phải trỏ command gốc |
| `version` | Phiên bản cấu trúc message; khác `paymentVersion` và version DB |

Không thay ID để “thử lại” một công việc chưa rõ kết quả. Chi tiết replay ở phần 07.

## 2. Order phát gì?

Command gửi qua exchange `commerce.commands`; bảng dưới là mapping hiện có trong `messaging/schemas.py`.

| Command | Routing key | Mục đích |
| --- | --- | --- |
| `ReserveStock` | `inventory.reserve` | Giữ đủ items cho đơn |
| `ReleaseStock` | `inventory.release` | Trả reservation khi hủy |
| `CommitStock` | `inventory.commit` | Xuất phần đã giữ khi bàn giao |
| `InitializeCodPayment` | `payment.initialize-cod` | Tạo giao dịch chờ thu COD |
| `InitializePayOsPayment` | `payment.initialize-payos` | Tạo giao dịch/link chuyển khoản payOS |
| `ProcessPayment` | `payment.process` | Xử lý thanh toán mô phỏng |
| `RecordCodCollection` | `payment.collect-cod` | Ghi nhận admin xác nhận đã thu COD |
| `CancelCodPayment` | `payment.cancel-cod` | Hủy nghĩa vụ thu COD |
| `RefundPayment` | `payment.refund` | Hoàn toàn bộ số tiền theo nhánh được hỗ trợ |

Order còn phát `OrderStatusChanged` qua `commerce.events`, route `order.status-changed` (hằng `ORDER_STATUS_CHANGED_ROUTE` trong package dùng chung). Event ghi cùng transaction đổi status, chứa mã đơn, email khách, locale, trạng thái trước/sau, tổng tiền và phương thức. Notification xử lý gửi email ở worker riêng; lỗi email không phải bằng chứng đơn thất bại.

## 3. Checkout thành công

```mermaid
sequenceDiagram
    participant C as Client
    participant O as Order API/worker
    participant I as Inventory worker
    participant P as Payment worker
    C->>O: POST /orders + key + giá kỳ vọng
    O-->>C: 202 PROCESSING sau commit
    O->>I: ReserveStock qua outbox/broker
    I-->>O: StockReserved
    O->>P: InitializeCodPayment / ProcessPayment / InitializePayOsPayment
    P-->>O: PaymentInitialized hoặc PaymentSucceeded
    Note over O,P: PAYOS Initialized chỉ là PENDING; tiếp tục đợi Succeeded
    O->>O: AWAITING_CONFIRMATION khi payment đủ điều kiện
```

Sau `StockReserved`, Order kiểm tra items đúng đơn, lưu `reservationId`, tạo operation thanh toán rồi phát command tương ứng. COD Initialized → `COD_READY` và đơn chờ admin. Mô phỏng/PAYOS Succeeded → `PAID` và đơn chờ admin. PAYOS Initialized → `PENDING`, giữ phase CHECKOUT/WAITING.

Nếu `StockReservationFailed`: đơn `REJECTED`, workflow idle, không khởi tạo payment. Nếu `PaymentFailed`: đơn `CANCELLING`, payment step FAILED, phát `ReleaseStock`; nhận trả hàng xong thì `CANCELLED`.

