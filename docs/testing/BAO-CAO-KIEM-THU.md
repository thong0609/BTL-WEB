# Báo cáo kiểm thử nghiệm thu

Kết quả chạy thật các ca AT trong [Kế hoạch kiểm thử](KE-HOACH-KIEM-THU.md). Mỗi ca AT được kiểm bằng các test tự động liệt kê bên dưới. Kết quả lấy từ báo cáo JUnit (pytest) và JSON (Playwright) của lần chạy, không suy ra từ việc đọc code.

## 1. Lần chạy

| Mục | Giá trị |
| --- | --- |
| Ngày chạy | 14–15/12/2026 |
| Mã nguồn | `main` tại `5cedabf`, cộng hai PR sửa lỗi phát hiện trong lúc chạy: #70 (`8986d36`) và #72 (`83bdcd1`), ghép cục bộ thành `6cd6587` |
| Máy | Windows 11, Python 3.12.8, Node 22.19.0, npm 10.9.3, Docker 29.8.2 |
| Hạ tầng test | PostgreSQL 16.16 và RabbitMQ 4 trong container Docker riêng cho lần chạy (`--run-postgres --run-rabbitmq`), không dùng database dev hay Supabase |
| Backend | `pytest tests` toàn bộ trong một lần: **2428 đạt, 1 lỗi** (giải thích ở mục 3) |
| Web, unit | `npm test`: **208/208 đạt** (18 file) |
| Web, trình duyệt | Playwright 1.65.1 trên bản build production (`next start`): **85/85 đạt**, API giả lập trong trình duyệt |

Kiểm tra tĩnh: ruff, mypy, tsc và eslint đều đạt.

## 2. Kết quả từng ca

PASS: mọi test gắn với ca đều đạt. PARTIAL: test đạt nhưng chưa phủ hết điều ca yêu cầu; phần thiếu ghi ở cột cuối.

| Mã | Kết quả | Test tự động (số test đạt) | Ghi chú |
| --- | --- | --- | --- |
| AT-01 | PASS | `test_identity_auth_api` phần đăng ký (23); web `auth-forms` | Email trùng khác chữ hoa, đăng ký song song chỉ tạo một User, lỗi không lặp lại mật khẩu |
| AT-02 | PASS | `test_identity_auth_api` phần đăng nhập, `test_identity_session_api`, `test_identity_refresh_tokens` (150) | Rotate, dùng lại token cũ thu hồi cả family, logout, DISABLED |
| AT-03 | PASS | `test_catalog_api`, `test_catalog_availability` (16); web `search.spec` (3) | Gồm tìm không dấu |
| AT-04 | PARTIAL | web `orders.test` (giỏ), `orders.spec`: thêm vào giỏ, gộp số lượng, giỏ rỗng | Chưa có test riêng cho "giỏ giữ nguyên sau khi đăng nhập"; giỏ nằm ở trình duyệt nên không giữ tồn |
| AT-05 | PASS | `test_lifecycle_api` COD, `test_checkout_api`, `test_payment_commands` (4) | 400.000 + 30.000, AWAITING_COLLECTION |
| AT-06 | PASS | `test_lifecycle_api` mô phỏng và độ trễ, `test_payment_commands` (5); web `orders.spec` 202 | Chậm thì vẫn PROCESSING, không tự coi thất bại |
| AT-07 | PASS | `test_lifecycle_api` hủy chờ cả hai nhánh, `test_payment_commands` (5) | |
| AT-08 | PASS | `test_payment_commands` hoàn đúng số tiền, `test_lifecycle_api` (5) | |
| AT-09 | PASS | `test_lifecycle_api`, `test_worker_database`, `test_recovery_database` phần hoàn tiền lỗi rồi thử lại (3) | Chỉ một lần hoàn thành công |
| AT-10 | PASS | `test_persistence_and_queries`, `test_lifecycle_api`, `test_payment_api` (3); web `orders.spec` | Đơn người khác trả 404 |
| AT-11 | PASS | `test_catalog_api` (5); web `admin-language.spec` | File ảnh sai bị chặn, SKU trùng |
| AT-12 | PASS | `test_inventory_api` (10) | Từ chối làm âm số bán được; adjustment lặp không cộng hai lần |
| AT-13 | PASS | `test_lifecycle_api`, `test_persistence_and_queries` (5); web `orders.spec` | |
| AT-14 | PASS | `test_lifecycle_api`, `test_payment_commands` (3); web `orders.spec` COD và mô phỏng | |
| AT-15 | PASS | `test_lifecycle_api` ngoại lệ giao hàng (1) | |
| AT-16 | PASS | `test_inventory_commands::test_twenty_buyers_last_item_and_duplicate_operation_race` (1) | 20 người mua món cuối: một reservation |
| AT-17 | PASS | `test_inventory_commands` (5) | Không giữ một phần |
| AT-18 | PASS | `test_checkout_api`, `test_persistence_and_queries`, `test_idempotency_and_auth` (5) | |
| AT-19 | PASS | `test_checkout_api`, `test_worker_rabbitmq`, `test_messaging` khởi động lại broker, `test_outbox_resilience` (6) | RabbitMQ thật |
| AT-20 | PASS | `test_recovery_database` (5) | |
| AT-21 | PASS | `test_persistence_and_queries`, `test_inventory_commands` (2) | |
| AT-22 | PASS | `test_worker_database` (5) | |
| AT-23 | PASS | `test_checkout_api` (3); web `orders.spec` đổi giá | |
| AT-24 | PASS | `test_worker_rabbitmq`, `test_inventory_commands`, `test_messaging` (6) | Phiên bản lạ và lỗi lặp vào dead-letter queue |
| AT-25 | PASS | `test_worker_database`, `test_recovery_database`, `test_worker_rabbitmq` (3) | |
| AT-26 | PARTIAL | `test_release_checks::test_order_backup_restore_keeps_inbox_outbox_and_resumes_pending_payment` (1) | Chỉ sao lưu và khôi phục database Order; chưa thử database của service khác và ảnh sản phẩm |
| AT-27 | PASS | `test_identity_google_id_tokens`, `test_identity_google_oauth`, `test_identity_security_google` (203); web `google-auth.spec` (38) | Google giả lập bằng khóa RSA test; popup với Google thật chưa thử tay |
| AT-28 | PASS | `test_identity_google_api` phần liên kết (25); web `google-auth.spec` G5 | |
| AT-29 | PASS | `test_payos` (15), `test_lifecycle_api` payOS (2); web `payments.test`, `orders.spec` payOS | Chế độ `stub`; chưa thử với tài khoản payOS thật (`live`) |
| AT-30 | PASS | `test_notification` (24) | Cần PR #70: trên `main` chưa có #70, 3 test này lỗi ngẫu nhiên (mục 3) |
| AT-31 | PASS | `test_persistence_and_queries`, `test_idempotency_and_auth` (2); web `admin-overview.spec` (3), `admin-shell.spec` (3) | |
| AT-32 | PASS | `test_identity_rate_limit_api`, `_store`, `_postgres` (79); web `auth-forms` A3f | |

Tổng: 30 PASS, 2 PARTIAL, không có FAIL.

## 3. Lỗi gặp khi chạy và cách xử lý

Lần chạy đầy đủ đầu tiên trên `main` có 83 test lỗi, lần thứ hai còn 18. Không lỗi nào nằm ở chức năng: cả ba nhóm đều do test hoặc worker dùng lẫn đồng hồ máy với đồng hồ database.

1. **Identity, 401 trong lần chạy dài (PR #72).** Test Identity cố định giờ `NOW` lúc nạp module, còn PyJWT so hạn token với đồng hồ thật. Cả bộ test chạy khoảng 30 phút, nên các module chạy sau 15 phút (thời hạn access token) nhận token đã hết hạn. CI không gặp vì chia nhỏ lần chạy. #72 đặt lại `NOW` khi mỗi module bắt đầu. Đã tái hiện bằng cách lùi `NOW` 20 phút: trước khi sửa lỗi đúng các test ấy, sau khi sửa thì đạt.
2. **Notification và Inventory outbox (PR #70).** `next_attempt_at` do database đặt (`now()`) nhưng worker so với đồng hồ của máy chạy worker. Đồng hồ máy ảo Docker lệch vài phần mười giây, lúc nhanh lúc chậm. Khi nó chạy trước, dòng mới bị coi là "chưa tới hạn": 3 test notification và 3 test inventory lỗi lúc có lúc không. Trong ứng dụng thật, email và message bị gửi chậm. #70 cho cả hai worker dùng đồng hồ database, giống Order đã làm.
3. **Một test còn lỗi trong lần chạy cuối:** `test_identity_security_input::test_no_secret_reaches_the_logs_in_any_flow` trả 401. Trong JUnit, một test cùng file mất 1434 giây và file `test_gateway` mất 908 giây, trong khi bình thường cả file chỉ mất 60 giây. Máy đã tạm dừng giữa lần chạy (lúc nửa đêm), đồng hồ thật vẫn chạy nên token hết hạn. Chạy lại riêng hai file đó: 119/119 đạt, test chậm nhất 7 giây. Không coi đây là lỗi chức năng, nhưng cũng không đổi kết quả lần chạy thành đạt.

## 4. Chưa kiểm hoặc mới kiểm một phần

- Sao lưu và khôi phục cả hệ thống (AT-26): mới có database Order.
- Đăng nhập Google thật qua popup (COOP, `window.opener`): đã thử tay trên stack Docker ngày 18/12/2026 (mục 6); thanh toán payOS `live` cần tài khoản thật, chưa thử.
- Kiểm tra bất biến ở mục 4 của kế hoạch: được kiểm bên trong các test cạnh tranh và lỗi (tồn không âm, một reservation, một lần thu, một lần hoàn). Chưa có script đối chiếu chạy riêng trên database sau demo.
- Chưa đo tải; báo cáo không đưa ra con số hiệu năng.

## 5. Cách chạy lại

```powershell
.\.venv\Scripts\python.exe -m pytest tests --run-postgres --run-rabbitmq --junitxml=at-junit.xml
cd apps/web; npm test; npx playwright test
```

Cần Docker đang chạy. Playwright mặc định dùng `next dev`; lần chạy trong báo cáo dùng bản build production (`npm run build`, sau đó cấu hình Playwright với `next start`).

## 6. Kiểm thử thủ công bổ sung trên stack Docker (18/12/2026)

Thực hiện bởi `vq` và `browser` trên stack Docker local (`.\scripts\dev.ps1 local up`, `http://localhost:3100`):

- **Đăng ký / đăng nhập / đăng xuất qua Gateway:** `Register` trả `201`, `Login` trả `200`, `Logout` trả `204`.
- **Cookie `loginDevice`:** round-trip qua Gateway `http://localhost:3100` đạt (`Set-Cookie` ở `POST /api/v1/auth/login` và gửi lại ở lần gọi sau).
- **Google OAuth thật & Account Linking thật:** đăng nhập Google thật tạo tài khoản mới và liên kết tài khoản Google thật trên `/account` đạt.
- **Email SMTP thật:** gửi email qua cấu hình Gmail SMTP thật đạt.
