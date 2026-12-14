# Hợp đồng command và event

Version 1 — bản thiết kế MVP. Command là yêu cầu; event là kết quả đã commit. Order điều phối, Inventory/Payment không tự quyết định kết thúc đơn. Liên quan [workflow](../design/THIET-KE-LUONG-XU-LY.md).

## 1. Envelope bắt buộc

```json
{
  "messageId":"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  "type":"ReserveStock",
  "version":1,
  "correlationId":"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  "causationId":null,
  "occurredAt":"2026-10-24T12:00:00Z",
  "payload":{
    "orderId":"cccccccc-cccc-4ccc-8ccc-cccccccccccc",
    "operationId":"dddddddd-dddd-4ddd-8ddd-dddddddddddd",
    "items":[{"productId":"11111111-1111-4111-8111-111111111111","quantity":2}]
  }
}
```

Tất cả ID UUID; occurredAt UTC; version là phiên bản schema, khác paymentVersion. causationId là message gây ra phản hồi; NULL nếu bắt đầu từ HTTP. Retry publish giữ messageId; retry nghiệp vụ giữ operationId. Không đưa địa chỉ/mật khẩu/token vào message khi consumer không cần.

## 2. Định tuyến

| Exchange durable | Loại | Routing key | Queue durable | Consumer |
| --- | --- | --- | --- | --- |
| commerce.commands | direct | inventory.reserve/release/commit | inventory.commands | Inventory |
| commerce.commands | direct | payment.initialize-cod/initialize-payos/process/collect-cod/cancel-cod/refund | payment.commands | Payment |
| commerce.events | topic | inventory.stock-reserved/stock-reservation-failed/stock-released/stock-release-failed/stock-committed/stock-commit-failed | order.events | Order |
| commerce.events | topic | payment.initialized/succeeded/failed/cod-collected/cod-cancelled/refunded/refund-failed/command-rejected | order.events | Order |
| commerce.events | topic | order.status-changed | notification.events | Notification |

Mỗi key trong ô có binding riêng; ký hiệu `/` rút gọn các lựa chọn, không phải một routing key chứa tất cả. Bổ sung exchange dead-letter và retry queues theo cấu hình triển khai. Consumer nhận các event riêng vào cùng order.events vẫn phải dispatch handler theo type.

## 3. Payload command

Mọi command có orderId và operationId. Các số tiền là chuỗi nguyên VND, quantity integer > 0. Bảng dưới là field bổ sung; không tùy ý thêm field từ client.

| type | Bên gửi → nhận | Field bổ sung | Điều kiện |
| --- | --- | --- | --- |
| ReserveStock | Order → Inventory | items[{productId,quantity}] | 1–50 dòng không trùng SKU; giữ toàn bộ hoặc không |
| ReleaseStock | Order → Inventory | reservationId, reason | RESERVED; RELEASED trả kết quả đã hoàn tất; COMMITTED từ chối |
| CommitStock | Order → Inventory | reservationId | RESERVED; COMMITTED trả kết quả cũ; RELEASED từ chối |
| InitializeCodPayment | Order → Payment | customerId, amount, currency | Một payment/order, chờ thu |
| InitializePayOsPayment | Order → Payment | customerId, amount, currency | Một payment/order, link QR payOS PENDING |
| ProcessPayment | Order → Payment | customerId, amount, currency | Kịch bản do Payment đọc config demo, không nằm trong command khách |
| RecordCodCollection | Order → Payment | paymentId, collectedBy | COD AWAITING_COLLECTION; actor ADMIN đã được Order kiểm tra |
| CancelCodPayment | Order → Payment | paymentId, reason | COD chưa thu |
| RefundPayment | Order → Payment | paymentId, amount, currency, reason | SIMULATED đã trả, hoàn toàn bộ gồm phí ship |

Lặp operationId cùng payload trả kết quả đã lưu; khác payload là OPERATION_CONFLICT. Reserve bị thiếu hàng vẫn lưu kết quả để lần gửi lại không bỗng giữ thành công sau nhập kho.

## 4. Payload event

Mọi event có orderId và operationId của command tương ứng. Event về tiền còn có paymentId, paymentVersion, paymentStatus; Order dùng version để chặn event cũ. Event không tự chứa lệnh đổi trạng thái đơn.

| type | Field bổ sung ngoài phần chung | Ý nghĩa |
| --- | --- | --- |
| StockReserved | reservationId, items[{productId,quantity}] | Đã giữ đủ, transaction commit |
| StockReservationFailed | code, shortages[{productId,requested,available}] | Không giữ mặt hàng nào; code có thể PRODUCT_NOT_STOCKED/INSUFFICIENT_STOCK |
| StockReleased | reservationId | Đã giải phóng hoặc đã giải phóng trước đó |
| StockReleaseFailed | reservationId, code | Trạng thái không hợp lệ, cần đối chiếu |
| StockCommitted | reservationId | Đã xuất hàng đúng một lần |
| StockCommitFailed | reservationId, code | Không xuất được, Order chưa chuyển SHIPPING |
| PaymentInitialized | method=COD hoặc PAYOS, amount, currency | COD: AWAITING_COLLECTION; PAYOS: PENDING, chờ webhook |
| PaymentSucceeded | method=SIMULATED hoặc PAYOS, amount, currency | SUCCEEDED. PAYOS: phát khi webhook payOS hợp lệ đến, với correlationId và causationId của lệnh `InitializePayOsPayment` |
| PaymentFailed | amount, currency, code | FAILED xác định; không dùng cho timeout kỹ thuật. PAYOS: `PAYOS_LINK_FAILED` (payOS từ chối tạo link) hoặc `PAYOS_LINK_EXPIRED` (khách không chuyển khoản kịp) |
| CodCollected | amount, currency, collectedBy | SUCCEEDED, thu COD được ghi nhận |
| CodPaymentCancelled | amount, currency | CANCELLED, không còn nghĩa vụ thu |
| PaymentRefunded | refundId, amount, currency | REFUNDED toàn bộ |
| PaymentRefundFailed | refundId, code, retryable | Vẫn REFUND_PENDING, Order chưa kết thúc hủy |
| PaymentCommandRejected | rejectedType, code | Lệnh không hợp lệ; có paymentId/version/status nếu đã tồn tại |

Đối với PaymentCommandRejected khi payment chưa tồn tại, paymentId/version/status có thể NULL và phải giữ orderId/operationId để tra cứu. Lỗi kỹ thuật tạm thời không được đổi thành PaymentFailed nghiệp vụ. Message sai schema/unknown version đi DLQ sau ghi thông tin cần thiết, không tạo event có dữ liệu bịa.

## 4A. Event của Order

Order là producer và sở hữu contract này ([order_events.py](../../packages/backend-common/src/commerce_backend_common/order_events.py)). Mỗi lần đơn đổi trạng thái, Order ghi một dòng `OrderStatusHistory` và một dòng outbox `OrderStatusChanged` **trong cùng transaction**: có trạng thái mới thì chắc chắn có event, rollback thì không có. Không có event cho thao tác không đổi trạng thái (ghi ngoại lệ, cập nhật payment). `causationId` là event Inventory/Payment gây ra chuyển trạng thái, NULL khi bắt đầu từ HTTP.

| type | Field payload | Ý nghĩa |
| --- | --- | --- |
| OrderStatusChanged | orderId, orderNumber, customerId, customerEmail, fromStatus, toStatus, reason, totalAmount, currency, paymentMethod, locale | Đơn vừa chuyển từ `fromStatus` (NULL khi tạo đơn) sang `toStatus` |

- `customerEmail`: email Identity trả về lúc khách đặt đơn, lưu ở `orders.customer_email`; NULL với đơn đặt trước khi có cột này. Chỉ có trong event vì Notification cần để gửi email; consumer không được ghi nó ra log.
- `locale`: `vi` hoặc `en`, ngôn ngữ khách dùng khi đặt (`orders.customer_locale`). Thêm sau version 1 nên không bắt buộc: event thiếu field này là đơn cũ, coi là `vi`.
- `reason`: mã từ chối hoặc lý do hủy, giống `reason` trong lịch sử trạng thái; có thể NULL.
- `totalAmount` là chuỗi số nguyên VND như các command. Event không có version của đơn: subscriber chống trùng theo `(orderId, toStatus)` và đọc trạng thái hiện tại qua API khi cần.
- Order publish với `mandatory=True`, nên queue `notification.events` được khai báo cùng topology của Order (`declare_topology(..., "order-service")`); event nằm chờ trong queue durable khi Notification chưa chạy.

**Consumer: notification-service** (`apps/notification-service`, schema `commerce_notifications`).

- Chỉ gửi email cho `toStatus` thuộc AWAITING_CONFIRMATION, PREPARING, SHIPPING, COMPLETED, CANCELLED, REJECTED; PROCESSING và CANCELLING là bước trung gian, bỏ qua. `customerEmail` NULL cũng bỏ qua. Message bị bỏ qua vẫn được ACK.
- Email viết theo `locale` của event (tiếng Việt hoặc tiếng Anh, kể cả cách viết số tiền).
- Nhận event thì render email và ghi một dòng `order_notifications` (PENDING) trong một transaction rồi mới ACK. Unique `(order_id, to_status)` làm event lặp (redelivery, hoặc outbox của Order publish lại với messageId mới) không tạo email thứ hai.
- Sai type, sai schema hoặc envelope lỗi: `reject(requeue=False)` vào `notification.events.dead`. Lỗi tạm thời (DB) thì requeue sau 1 giây.
- Vòng gửi riêng lấy từng dòng đến hạn bằng `FOR UPDATE SKIP LOCKED`, gửi SMTP, đánh dấu SENT. Lỗi SMTP thì lùi 30 giây, nhân đôi mỗi lần, tối đa 1 giờ; quá `NOTIFICATION_MAX_ATTEMPTS` lần thì FAILED. Chỉ lưu tên lớp exception, không lưu phản hồi SMTP (có thể chứa địa chỉ email).
- Đảm bảo at-least-once: nếu worker chết sau khi SMTP nhận thư nhưng trước khi ghi SENT, thư được gửi lại với cùng Message-ID.

## 5. Thứ tự, trùng và độ bền

Outbox + persistent + confirms/routing giúp gửi đáng tin cậy; inbox + unique operationId giúp xử lý lặp. Không bảo đảm exactly-once, không dựa vào thứ tự toàn cục của broker. Khi publish confirm bị mất, dùng lại messageId; consumer có thể ACK message đã xử lý sau khi xác minh record.

Version schema thay đổi tương thích: chỉ thêm field tùy chọn, consumer bỏ qua field chưa biết. Đổi tên/ý nghĩa/kiểu field cần version mới và kế hoạch chạy song song; thêm test contract trước merge. Mỗi hợp đồng có chủ sở hữu: command do cả sender/receiver review; event do producer sở hữu, Order review consumer.

## 6. Test contract tối thiểu

Producer tạo fixture cho mỗi type; consumer validate envelope, required fields, số tiền, enum, quantity và unknown version. Test message trùng, cùng operationId khác messageId, payload khác trên cùng operationId, event version cũ, event đến muộn và replay từ DLQ. Fixtures phải dùng ID cố định dễ đối chiếu, không dùng dữ liệu người thật.

## 7. Triển khai retry của Order (Step 9)

Order khai báo exchange direct durable `commerce.order.retry` và các quorum queue `order.events.retry.<milliseconds>`, mặc định 1000/5000/30000. Các queue có TTL, dead-letter qua default exchange về `order.events`, `x-dead-letter-strategy=at-least-once` và `x-overflow=reject-publish`. Không đổi arguments hoặc binding hiện có của `order.events`.

Lỗi kỹ thuật rollback inbox/nghiệp vụ rồi publish bản retry persistent có confirms và mandatory routing. ACK bản gốc sau confirm; body/messageId/correlation/type/timestamp giữ nguyên. Header `x-order-retry-count` tăng và `x-order-original-routing-key` giữ route để validate khi quay lại queue chính. Khi republish, bỏ header lịch sử dead-letter do broker quản lý để không bị nhận nhầm là vòng lặp TTL; số lần thử vẫn bị giới hạn bằng counter riêng.

Message sai/schema version chưa hỗ trợ hoặc hết lượt thử được publish có confirms tới `commerce.dead` / `order.events.dead`, có `x-order-dead-reason`, rồi mới ACK bản gốc. Nếu lưu retry/DLQ chưa được xác nhận thì không ACK; kết nối đóng sẽ cho phép nhận lại. Có thể nhận bản trùng khi mất confirm nên inbox vẫn bắt buộc. Xem [hướng dẫn Step 9](../order/step-9.md); đây là retry do Order sở hữu, không thay quy tắc event của producer.
