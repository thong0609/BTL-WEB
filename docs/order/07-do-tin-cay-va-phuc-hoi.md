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

