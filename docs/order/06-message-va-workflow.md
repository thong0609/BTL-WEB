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

## 4. Xác nhận, xuất kho, hoàn tất

1. **Confirm:** admin xác nhận → đơn `PREPARING`, ghi history/event; không gọi kho để xuất ngay.
2. **Dispatch:** ghi phase DISPATCH, stock COMMIT_PENDING và command `CommitStock`. Đơn vẫn PREPARING.
3. **StockCommitted:** stock COMMITTED → đơn SHIPPING, ghi thời điểm bàn giao; workflow idle.
4. **Complete tiền trả trước:** admin xác nhận `delivered: true` → COMPLETED trong transaction.
5. **Complete COD:** cần thêm `codCollected: true`; ghi phase COMPLETION, gửi `RecordCodCollection`. Chỉ `CodCollected` hợp lệ mới cập nhật SUCCEEDED/PAID và COMPLETED.

`StockCommitFailed` hoặc command bị từ chối: đánh dấu cần chú ý; không tự chuyển SHIPPING. Ghi ngoại lệ chỉ lưu thông tin, không tự hoàn tất/hoàn tiền.

## 5. Hủy đơn

Khi action hủy được phép, Order đổi sang CANCELLING và phát hai nhánh:

- Kho: `ReleaseStock` → `StockReleased` → stock RELEASED.
- Tiền COD: `CancelCodPayment` → `CodPaymentCancelled` → payment CANCELLED.
- Tiền mô phỏng đã trả: `RefundPayment` → `PaymentRefunded` → payment REFUNDED.

Hai nhánh có thể về trước/sau nhau. Chỉ kết thúc khi **stock RELEASED** và payment step thuộc **CANCELLED / REFUNDED / FAILED**. FAILED là nhánh checkout thanh toán thất bại nên không cần hoàn khoản đã thành công.

`PaymentRefundFailed` để đơn tiếp tục CANCELLING và chuyển workflow NEEDS_ATTENTION. Nhánh kho đã xong không bị làm lại chỉ vì tiền còn lỗi. Action hủy PAYOS bị chặn theo guard hiện tại, như phần 02.

## 6. Event nhận và kiểm tra

| Nhóm | Event được hỗ trợ |
| --- | --- |
| Giữ kho | `StockReserved`, `StockReservationFailed` |
| Trả/xuất kho | `StockReleased`, `StockReleaseFailed`, `StockCommitted`, `StockCommitFailed` |
| Thanh toán | `PaymentInitialized`, `PaymentSucceeded`, `PaymentFailed` |
| COD/hủy/hoàn | `CodCollected`, `CodPaymentCancelled`, `PaymentRefunded`, `PaymentRefundFailed` |
| Từ chối command | `PaymentCommandRejected` |

Handler đối chiếu operation, correlation, causation và command gốc trong outbox; kiểm tra phase/bước hiện tại. Kho phải đúng reservation/items. Tiền phải đúng paymentId, phương thức, số tiền, VND và paymentVersion; thu COD còn kiểm tra người thu. Vì thế một event có tên “Succeeded” chưa đủ để đổi đơn.

Nguồn: [`messaging/schemas.py`](../../apps/order-service/src/commerce_order/messaging/schemas.py), [`handlers.py`](../../apps/order-service/src/commerce_order/messaging/handlers.py), [`status_events.py`](../../apps/order-service/src/commerce_order/messaging/status_events.py), [`services/actions.py`](../../apps/order-service/src/commerce_order/services/actions.py).
