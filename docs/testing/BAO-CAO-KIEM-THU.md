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
- Đăng nhập Google thật qua popup (COOP, `window.opener`) và thanh toán payOS `live`: cần tài khoản thật, chưa thử.
- Kiểm tra bất biến ở mục 4 của kế hoạch: được kiểm bên trong các test cạnh tranh và lỗi (tồn không âm, một reservation, một lần thu, một lần hoàn). Chưa có script đối chiếu chạy riêng trên database sau demo.
- Chưa đo tải; báo cáo không đưa ra con số hiệu năng.

## 5. Cách chạy lại

```powershell
.\.venv\Scripts\python.exe -m pytest tests --run-postgres --run-rabbitmq --junitxml=at-junit.xml
cd apps/web; npm test; npx playwright test
```

Cần Docker đang chạy. Playwright mặc định dùng `next dev`; lần chạy trong báo cáo dùng bản build production (`npm run build`, sau đó cấu hình Playwright với `next start`).

## 6. Kiểm tra bổ sung tại phiên bản `97b5cb9` (sau PR #75–#96)

Sau đợt nâng cấp Đợt 1 và Đợt 2 (PR #75–#96), bộ kiểm thử tự động đã mở rộng lên **83 tệp Python** (`tests/`, 1.016 hàm `test_*`), **33 tệp Web unit** (`apps/web/tests/*.test.ts`) và **24 tệp Playwright E2E** (`apps/web/tests/browser/*.spec.ts`).

### Kết quả chạy kiểm chứng cục bộ ngày 23/12/2026 tại `97b5cb9`

| Hạng mục | Lệnh / phạm vi | Kết quả thực tế | Ghi chú |
| --- | --- | --- | --- |
| Kiểm tra tĩnh Python | `ruff check` + `ruff format --check` (`apps`, `packages`, `scripts`, `tests`) | **Đạt (305 tệp, 0 lỗi)** | |
| Kiểm tra tĩnh Web | `eslint . --max-warnings 0` (`apps/web`) | **Đạt (0 lỗi, 0 cảnh báo)** | |
| Kiểm tra repo & bí mật | `python scripts/check_repository.py` | **Đạt** | Không lộ secret, link Markdown hợp lệ |
| Web unit test | `npm --prefix apps/web test` (33 tệp) | **270/270 đạt** | Tăng từ 208 (18 tệp) lên 270 (33 tệp) |
| Backend unit (không Docker) | Catalog, Inventory, Order, Payment, Gateway, HTTP conventions | **559 đạt**, 0 lỗi nghiệp vụ | Các ca tích hợp DB/broker và Identity/Notification cần chạy đầy đủ trên môi trường đã `uv sync --locked --all-packages` kèm Docker (`--run-postgres --run-rabbitmq`) |

### Đối chiếu tệp kiểm thử tự động cho các ca bổ sung (AT-33 → AT-46)

| Mã | Phạm vi tính năng (PR #75–#96) | Tệp kiểm thử backend | Tệp kiểm thử web (unit / Playwright) |
| --- | --- | --- | --- |
| AT-33 | Mã giảm giá (#80) | `tests/order/test_coupons.py` | `apps/web/tests/coupons.test.ts`, `tests/browser/coupons.spec.ts` |
| AT-34 | Sổ địa chỉ Tỉnh → Phường/Xã (#81) | `tests/test_identity_addresses.py` | `apps/web/tests/addresses.test.ts`, `tests/browser/address-book.spec.ts` |
| AT-35 | Phí ship theo vùng (#82) | `tests/order/test_shipping.py` | `apps/web/tests/browser/shipping.spec.ts` |
| AT-36 | Đánh giá sản phẩm (#83) | `tests/order/test_reviews.py` | `apps/web/tests/reviews.test.ts`, `tests/browser/reviews.spec.ts` |
| AT-37 | SEO, slug lịch sử, sitemap (#84) | `tests/test_catalog_slugs.py` | `apps/web/tests/seo.test.ts`, `tests/browser/seo.spec.ts` |
| AT-38 | Báo cáo doanh thu admin (#85) | `tests/order/test_reports.py` | `apps/web/tests/reports.test.ts`, `tests/browser/reports.spec.ts` |
| AT-39 | Kệ sản phẩm trang chủ (#86) | `tests/test_catalog_featured.py`, `tests/order/test_best_sellers.py` | `apps/web/tests/home.test.ts`, `tests/browser/home.spec.ts` |
| AT-40 | Lọc theo thông số kỹ thuật (#87) | `tests/test_catalog_specs.py` | `apps/web/tests/specs.test.ts`, `tests/browser/spec-filters.spec.ts` |
| AT-41 | Sản phẩm tương tự & mua kèm (#88) | `tests/test_catalog_related.py`, `tests/order/test_bought_together.py` | `apps/web/tests/related.test.ts`, `tests/browser/related.spec.ts` |
| AT-42 | Hỏi đáp dưới sản phẩm (#89) | `tests/order/test_questions.py` | `apps/web/tests/questions.test.ts`, `tests/browser/questions.spec.ts` |
| AT-43 | Tra cứu đơn không đăng nhập (#90) | `tests/order/test_order_lookup.py` | `apps/web/tests/track.test.ts`, `tests/browser/track.spec.ts` |
| AT-44 | Xác minh email trước khi đặt đơn (#91) | `tests/test_identity_email_verification.py` | `apps/web/tests/email-verification.test.ts`, `tests/browser/email-verification.spec.ts` |
| AT-45 | Nút chat Zalo / Messenger (#92) | — | `apps/web/tests/chat.test.ts`, `tests/browser/chat.spec.ts` |
| AT-46 | Chính sách & đồng ý dữ liệu cá nhân (#93) | `tests/test_identity_privacy_consent.py` | `apps/web/tests/policies.test.ts`, `tests/browser/policies.spec.ts` |

*(Ghi chú: các hạng mục AT-33 → AT-46 được xác minh đầy đủ qua CI GitHub Actions ở mỗi PR; lần kiểm tra tổng hợp bằng Docker + Playwright trên commit chốt cuối cần chạy theo lệnh ở mục 5 trước khi đóng băng báo cáo nộp.)*
