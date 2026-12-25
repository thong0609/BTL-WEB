# Hiểu toàn bộ Order Service

Bộ hướng dẫn này mô tả **code trên `main`, mốc `4c22a9c`**, được đối chiếu ngày 25/12/2026. Mục tiêu: đọc theo thứ tự để hiểu nghiệp vụ, cách thực thi và cách tìm lỗi mà không cần lần theo các nhật ký triển khai cũ.

Đây là mô tả triển khai trong repository, không phải xác nhận môi trường dev/production đã cấu hình hoặc chạy thành công. Lần cập nhật này chỉ kiểm tra tài liệu và code, không chạy luồng thanh toán thật.

## Lộ trình đọc

| Phần | Nội dung | Sau khi đọc, bạn trả lời được |
| --- | --- | --- |
| [01 — Tổng quan](01-tong-quan.md) | Trách nhiệm, kiến trúc, thuật ngữ, bản đồ code | Order quản lý gì và phụ thuộc ai? |
| [02 — Nghiệp vụ và trạng thái](02-nghiep-vu-va-trang-thai.md) | Vòng đời đơn, quyền, COD/mô phỏng/payOS | Khi nào được chuyển trạng thái? |
| [03 — Checkout và tính tiền](03-checkout-va-tinh-tien.md) | Quote, giá, địa chỉ, ship, coupon, tạo đơn | Một đơn được chấp nhận như thế nào? |
| [04 — HTTP API](04-http-api.md) | Toàn bộ nhóm endpoint, dữ liệu, lỗi và auth | Client gọi gì và xử lý kết quả ra sao? |
| [05 — Database](05-database.md) | Bảng, snapshot, transaction, khóa và migration | Dữ liệu nào được ghi cùng nhau? |
| [06 — Message và workflow](06-message-va-workflow.md) | Command/event, các luồng xuyên service, email | Sau HTTP 202 hệ thống làm gì? |
| [07 — Độ tin cậy và phục hồi](07-do-tin-cay-va-phuc-hoi.md) | Idempotency, inbox/outbox, retry, recovery | Gửi trùng, mất kết nối, event muộn thì sao? |
| [08 — Chức năng bổ sung và frontend](08-chuc-nang-bo-sung-va-frontend.md) | Review, hỏi đáp, báo cáo, gợi ý, UI | Ngoài vòng đời đơn, Order còn phục vụ gì? |
| [09 — Chạy, kiểm thử và tìm lỗi](09-van-hanh-va-kiem-thu.md) | Cấu hình, worker, test, chẩn đoán | Làm sao chạy và biết lỗi ở đâu? |

Đọc lần đầu theo 01 → 09. Khi cần hiểu nhanh luồng cốt lõi, ưu tiên 01 → 02 → 03 → 06 → 07. Các phần đều giải thích khái niệm tại chỗ; liên kết code dùng để kiểm chứng hoặc sửa tính năng.

## Ví dụ xuyên suốt

Khách mua 2 sản phẩm, mỗi sản phẩm 100.000đ; giảm 10%; phí giao 30.000đ. Tổng thanh toán là **210.000đ**. Đây là số giả định để giải thích, không phải cấu hình giá/ship mặc định của hệ thống.

Điều cần nhớ: **Order chỉ kết luận kho/tiền đã xử lý khi nhận bằng chứng hợp lệ.** Gửi yêu cầu giữ hàng chưa có nghĩa là đã giữ hàng; HTTP 202 chưa có nghĩa là đơn đã sẵn sàng xác nhận.

## Tài liệu cũ và nguồn đối chiếu

- `plan.md`, `step-1.md` … `step-16.md`: kế hoạch và nhật ký từng thời điểm; các câu “chưa ghép”, số lượng endpoint/test hoặc revision ở đó có thể đã cũ.
- `test-results.md`, `demo.md`, `frontend-handoff.md`: bằng chứng/hướng dẫn của đợt bàn giao trước, không thay thế mô tả hiện tại trong bộ 01–09.
- [runbook.md](runbook.md): lệnh vận hành chi tiết; các mốc cũ đã được chú thích để tránh hiểu nhầm.
- [HTTP chung](../contracts/HTTP-API.md), [OpenAPI](../contracts/openapi.yaml), [message chung](../contracts/MESSAGES.md): tài liệu tích hợp toàn hệ thống. Khi phát hiện lệch với code, ghi rõ cả hai phía và sửa đồng bộ; không coi thiết kế cũ là hành vi đã chạy.

Khi thay code, cập nhật phần tương ứng của bộ này cùng thay đổi. Khi nói “đã kiểm thử”, ghi lệnh, môi trường và kết quả thực tế; không sao chép số liệu lịch sử thành kết quả mới.
