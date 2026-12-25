# 07 — Chống trùng, retry và recovery

[Mục lục](README.md) · Trước: [Workflow](06-message-va-workflow.md) · Tiếp: [Chức năng bổ sung và web](08-chuc-nang-bo-sung-va-frontend.md)

## 1. Vì sao cần nhiều cơ chế?

HTTP có thể timeout sau khi DB đã commit. Broker có thể phát lại message sau khi consumer đã xử lý. Một worker có thể chết giữa publish và lưu kết quả publish. Các cơ chế dưới đây cùng bảo vệ nghiệp vụ; không có giả định message chỉ đến đúng một lần.

| Cơ chế | Bảo vệ trước tình huống |
| --- | --- |
| HTTP idempotency | Người dùng/network gửi lại thao tác |
| Outbox | DB đã ghi nhưng message chưa gửi, hoặc chưa rõ broker đã nhận |
| Inbox | Broker gửi lại cùng message hoặc message ID bị đổi payload |
| Kiểm tra event | Kết quả sai operation, cũ, lệch số tiền hoặc trái tiến trình |
| Khóa và version | Hai action/event/recovery chạy đồng thời |
| Recovery | Kết quả đã có ở service sở hữu nhưng Order chưa nhận được |

## 2. Idempotency HTTP

Key dài 1–128 ký tự. Tạo đơn lưu theo khách/scope/key; action theo actor/đơn/action/key. Hash tính từ DTO đã chuẩn hóa; thứ tự dòng sản phẩm không làm thay đổi ý định tạo đơn. Một số field mặc định mới được bỏ khỏi hash để tương thích request cũ.

- **Cùng key, cùng body:** trả lại status/body đã lưu. Có thể là `PROCESSING` từ lần chấp nhận đầu dù đơn hiện tại đã đi xa hơn; GET detail để đọc hiện tại.
- **Cùng key, khác body:** 409 `IDEMPOTENCY_CONFLICT`.
- **Key mới:** là ý định mới, có thể tạo thêm đơn. Không dùng sau timeout chưa rõ kết quả của ý định trước.

Frontend lưu `{ key, path, body }` theo user/path **trước khi gửi**. Thành công thì xóa. Mất mạng, timeout, 5xx hoặc response không hợp lệ thì giữ. Lỗi HTTP xác định 400/401/403/404/409 được xóa theo logic `order-intent.ts`, trừ `INVALID_RESPONSE`. Nếu body mới khác pending body thì chặn `PENDING_REQUEST_CHANGED` để không vô tình đổi yêu cầu đang chờ.

## 3. Outbox

1. Ghi công việc cùng transaction với đơn/action/event.
2. Publisher claim một batch dưới lease, kiểm tra message/route/payload.
3. Publish ngoài transaction DB và đợi kết quả xác nhận broker.
4. Chỉ đánh đã phát khi còn sở hữu claim và publish thành công.
5. Chưa rõ xác nhận thì retry cùng envelope; có thể phát lặp, phía nhận phải chống trùng.

Lease giúp công việc được lấy lại khi worker chết; claim token/version ngăn worker cũ đánh dấu kết quả của claim mới. Lỗi payload/route vĩnh viễn hoặc quá số lần thử chuyển NEEDS_ATTENTION. Đã publish không đồng nghĩa Inventory/Payment đã thực hiện xong.

## 4. Inbox và event cũ

Consumer xử lý inbox và thay đổi nghiệp vụ trong cùng transaction, rồi mới ACK. Cùng consumer/messageId và cùng hash → duplicate, không làm lại. Cùng ID khác hash → `MESSAGE_ID_CONFLICT`.

Ngay cả message mới, handler vẫn kiểm tra kết quả đã áp dụng, operation/correlation/causation, dữ liệu và bước hiện tại. Payment version thấp hơn bản đã biết bị bỏ qua; bằng version phải nhất quán trạng thái; nhảy quá một version cần bằng chứng recovery, bình thường gây `PAYMENT_VERSION_GAP` để retry.

Consumer phân biệt lỗi tạm thời có thể thử lại và message không hợp lệ. Retry có trì hoãn và giới hạn; message không xử lý được đi dead queue thay vì vòng lặp requeue vô hạn. Xem [`consumer.py`](../../apps/order-service/src/commerce_order/messaging/consumer.py) để biết phân loại chi tiết.

## 5. Recovery thực sự làm gì?

Recovery mặc định tắt trong cấu hình. Mode `all` chỉ chạy recovery khi `ORDER_RECOVERY_ENABLED=true`; mode `recovery` chạy riêng job một cách tường minh.

1. Claim các workflow không idle, đơn chưa terminal và đã đến hạn/stale; ghi version và lease.
2. Kết thúc transaction claim rồi gọi hai API có xác thực: Inventory `/internal/reservations/by-order/{orderId}`, Payment `/internal/payments/by-order/{orderId}`.
3. Kiểm tra snapshot đúng đơn/reservation/payment/phương thức/tiền.
4. Lấy **receipt/event gốc** từ snapshot, áp qua cùng inbox/handler; có thể kèm bằng chứng paymentVersion đã đối chiếu.
5. Trước khi ghi luôn kiểm tra version claim. Nếu event/action khác đã thay đổi workflow, kết quả recovery cũ bị bỏ qua (`superseded`).
6. Đối chiếu pending và retry command theo điều kiện trong job. Quá giới hạn hoặc bằng chứng sai thì cần chú ý; không tự tạo event thành công.

Không tìm thấy snapshot hoặc service timeout chưa chứng minh command thất bại. Recovery giữ sự chưa chắc chắn thay vì tự hủy đơn/hoàn tiền theo phỏng đoán. Retry của job dùng lại công việc đã có; không sinh operation kho/tiền mới chỉ để vượt qua lỗi.

Riêng refund có receipt `PaymentRefundFailed` đánh dấu retryable và khớp version/command, job có thể tạo **outbox message mới**, giữ nguyên payload/operation nghiệp vụ và nối causation tới event thất bại. Đây là lần thử transport mới có kiểm soát, không phải một yêu cầu hoàn tiền mới. Các trường hợp phát lại do chưa rõ broker xác nhận vẫn giữ envelope cũ.

## 6. Giá trị mặc định của code

| Nhóm cấu hình | Mặc định |
| --- | --- |
| Outbox batch / lease / max attempts | 20 / 60 giây / 10 |
| Poll worker | 0,5 giây |
| Event max attempts / các delay | 4 / 1.000, 5.000, 30.000 ms |
| Recovery enabled | false |
| Recovery batch / stale / lease / poll | 10 / 300 / 60 / 10 giây |
| Recovery max attempts | 5 |

Đây là default của `Settings`, không phải khẳng định env đang dùng các giá trị đó.

Nguồn: [`services/idempotency.py`](../../apps/order-service/src/commerce_order/services/idempotency.py), [`messaging/inbox.py`](../../apps/order-service/src/commerce_order/messaging/inbox.py), [`messaging/outbox.py`](../../apps/order-service/src/commerce_order/messaging/outbox.py), [`repositories/messaging.py`](../../apps/order-service/src/commerce_order/repositories/messaging.py), [`services/recovery.py`](../../apps/order-service/src/commerce_order/services/recovery.py).
