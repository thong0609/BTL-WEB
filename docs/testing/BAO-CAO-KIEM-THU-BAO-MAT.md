# Báo cáo rà soát và kiểm thử bảo mật

Tài liệu tổng hợp các cơ chế bảo mật đã cài đặt trong mã nguồn tại commit `97b5cb9`, đối chiếu với OWASP Top 10 (2021) và phạm vi kiểm thử bảo mật hiện có, phục vụ Chương 6 của báo cáo đồ án.

## 1. Biện pháp xác thực, quản lý phiên và phân quyền

| Mã | Hạng mục | Cơ chế đã triển khai | Vị trí cài đặt |
| --- | --- | --- | --- |
| BM-01 | Băm mật khẩu | Argon2id (`time_cost=3`, `memory_cost=65536` KiB, `parallelism=1`) chạy trên thread pool giới hạn (`MAX_WORKERS=4`); chống timing attack khi email không tồn tại bằng `DUMMY_HASH` | `apps/identity-service/src/commerce_identity/passwords.py` |
| BM-02 | Access Token | JWT ký bất đối xứng **RS256** (khóa RSA tối thiểu 2048-bit), TTL **900 giây** (15 phút), kiểm tra chặt `iss`, `sub` (canonical UUID), `iat`, `exp`; không nhúng `role`/`status` vào token để tránh lệch quyền khi bị khóa tài khoản | `apps/identity-service/src/commerce_identity/access_tokens.py` |
| BM-03 | Refresh Token & thu hồi phiên | Lưu refresh token trong cookie `HttpOnly`, `SameSite`, tùy chọn `Secure` (`REFRESH_COOKIE_SECURE`); xoay vòng token mỗi lần làm mới và thu hồi toàn bộ chuỗi phiên (token family) nếu phát hiện tái sử dụng | `apps/identity-service/src/commerce_identity/refresh_tokens.py`, `auth_service.py` |
| BM-04 | Chống CSRF & Origin check | Kiểm tra `Origin` đối chiếu danh sách `AUTH_TRUSTED_ORIGINS` (mặc định rỗng = từ chối mọi yêu cầu) cho các endpoint dựa trên cookie phiên | `apps/identity-service/src/commerce_identity/origins.py` |
| BM-05 | Đăng nhập Google OAuth | Xác minh ID Token (RS256 qua JWKS, kiểm `aud`, `iss`, `exp`, `nonce`, từ chối `HS256`/`none`); cookie OAuth mã hóa AEAD; redirect path cố định theo cấu hình, không nhận URL mở từ client | `apps/identity-service/src/commerce_identity/google_id_tokens.py`, `oauth_cookies.py` |
| BM-06 | Phân quyền & kiểm tra sở hữu | Mỗi service nghiệp vụ kiểm tra vai trò (`ADMIN` / `CUSTOMER`) và trạng thái `ACTIVE` qua `GET /api/v1/users/me`; đơn hàng, địa chỉ, thanh toán kiểm tra quyền sở hữu `customer_id`, trả `404` khi truy cập bản ghi người khác | `apps/catalog-service/src/commerce_catalog/upstreams.py`, `apps/order-service/src/commerce_order/api/dependencies.py` |
| BM-07 | Giới hạn tần suất (Rate Limiting) | Bộ đếm cửa sổ cố định theo hash SHA-256 của email hoặc device id (bảo vệ chủ tài khoản không bị khóa bởi thiết bị lạ): Login 10 lần / 15 phút, Register 5 lần / 60 phút, Forgot 3 lần / 60 phút, Google link 5 lần / 15 phút; tra cứu đơn `/order-lookup` chặn sau 5 lần sai / 15 phút (trả `429` kèm `Retry-After`) | `apps/identity-service/src/commerce_identity/rate_limit.py`, `apps/order-service/src/commerce_order/services/lookup.py` |
| BM-08 | Lưu trữ token phía trình duyệt | Access token chỉ giữ trong bộ nhớ tiến trình JS (`createSessionManager`), không lưu trong `localStorage` hay `sessionStorage`; gateway dùng `no_cookie_jar()` để không rò cookie giữa các yêu cầu | `apps/web/src/lib/auth/session.ts`, `apps/api-gateway/src/commerce_gateway/main.py` |

## 2. Đối chiếu OWASP Top 10 (2021) và các lỗ hổng web phổ biến

| Lỗ hổng | Nhóm OWASP | Vị trí có thể phát sinh | Biện pháp hiện có | Kiểm chứng |
| --- | --- | --- | --- | --- |
| Truy cập sai quyền / IDOR | A01 | Xem/hủy đơn hàng, địa chỉ, thanh toán theo UUID | Kiểm tra `customer_id == principal.id` tại tầng nghiệp vụ/truy vấn; endpoint nội bộ tách khỏi gateway và yêu cầu service token riêng | `tests/order/test_idempotency_and_auth.py`, `tests/test_identity_addresses.py`, `tests/test_catalog_api.py` |
| SQL Injection | A03 | Tìm kiếm sản phẩm, lọc thông số, phân trang, sắp xếp | Toàn bộ truy vấn dùng SQLAlchemy ORM/bind parameters; ký tự wildcard `%`, `_`, `\` trong tìm kiếm được escape bằng `_like_escape`; `sort` bị giới hạn bởi enum `SortOrder` | `tests/test_catalog_api.py`, `tests/test_catalog_specs.py` |
| XSS & chèn thẻ script | A03 | Tên sản phẩm, câu hỏi, đánh giá, JSON-LD SEO | React thoát chuỗi mặc định; dữ liệu văn bản kiểm tra ký tự điều khiển (`text_safety`); JSON-LD SEO thoát `<` để không đóng được thẻ `<script>` | `tests/test_identity_text_safety.py`, `apps/web/tests/seo.test.ts`, `apps/web/tests/browser/seo.spec.ts` |
| CSRF | A01 / A05 | Endpoint dùng cookie refresh (`/auth/refresh`, `/auth/logout`) | Kiểm tra `Origin` đối chiếu `AUTH_TRUSTED_ORIGINS` (BM-04) kết hợp thuộc tính `SameSite` | `tests/test_identity_security_origin.py` |
| Mass Assignment | A04 | Đăng ký, cập nhật hồ sơ, tạo đơn hàng | Schema Pydantic tường minh, không nhận `role`, `status`, `userId`, `totalAmount` từ client; giá và phí ship luôn tính lại ở Order Service từ Catalog & quy tắc vùng | `tests/order/test_checkout_api.py`, `tests/test_identity_security_input.py` |
| Tải tệp độc hại & Path Traversal | A01 / A04 | Upload và đọc ảnh sản phẩm (`/admin/products/{id}/images`, `/catalog/images/...`) | Kiểm tra chữ ký byte thật (magic bytes + cấu trúc PNG/JPEG/WebP), giới hạn 5 MiB; lưu theo tên UUID; chặn `..`, `\`, tên file không khớp UUID tại cả Gateway và Catalog | `tests/test_catalog_api.py` (`test_image_path_traversal_is_blocked`, kiểm tra ảnh giả) |
| Lộ thông tin lỗi & bí mật | A05 / A09 | Phản hồi lỗi API, log hệ thống, tệp cấu hình Git | `ServiceError` chuẩn hóa phản hồi lỗi và ẩn exception nội bộ; `SecretStr` cho mật khẩu/khóa; `scripts/check_repository.py` chặn commit tệp `.env`, khóa `.pem`/`.key` và giá trị bí mật trong `.env.example` | `tests/test_identity_security_input.py` (`test_no_secret_reaches_the_logs_in_any_flow`), `scripts/check_repository.py` |
| Thanh toán & gian lận giá | A04 | Checkout, mã giảm giá, webhook payOS | Giá/giảm giá/phí ship tính tại server, kiểm tra xung đột giá (`409 PRICE_CHANGED`), khóa `Idempotency-Key`; webhook payOS xác minh chữ ký HMAC và đối chiếu số tiền trước khi cập nhật trạng thái | `tests/order/test_checkout_api.py`, `tests/test_payos.py` |

## 3. Phạm vi bộ kiểm thử bảo mật tự động

Tại commit `97b5cb9`, kho mã nguồn có **11 tệp kiểm thử chuyên biệt về bảo mật, giới hạn tần suất và dữ liệu cá nhân** với tổng cộng **205 hàm `test_*`**:

- `tests/test_identity_security_google.py`, `tests/test_identity_security_input.py`, `tests/test_identity_security_origin.py`, `tests/test_identity_security_tokens.py`
- `tests/test_identity_hardening.py`, `tests/test_identity_origins.py`, `tests/test_identity_text_safety.py`, `tests/test_identity_privacy_consent.py`
- `tests/test_identity_rate_limit_api.py`, `tests/test_identity_rate_limit_store.py`, `tests/test_identity_rate_limit_postgres.py`

Kiểm tra tĩnh trên mã nguồn ngày 23/12/2026:
- `python scripts/check_repository.py`: **Đạt** (không phát hiện tệp `.env` thật, chứng chỉ/khóa riêng hay trường bí mật có giá trị trong các tệp mẫu).
- `ruff check` (305 tệp Python) và `eslint --max-warnings 0` (`apps/web`): **Đạt (0 lỗi)**.

## 4. Rủi ro còn tồn tại và giới hạn đã ghi nhận

1. **HTTP Security Headers phía frontend (`apps/web/next.config.ts`)**: mã ứng dụng Next.js hiện chưa thiết lập tường minh `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` và `Permissions-Policy` (nếu nền tảng triển khai/reverse proxy không tự bổ sung thì cần ghi nhận ở Mục 6.5 & 6.8 và xem xét bổ sung ở phiên bản tiếp theo).
2. **Bộ đếm rate limit trong tiến trình (`InMemoryRateLimitStore`)**: giới hạn tần suất hiện lưu trong bộ nhớ từng tiến trình `identity-service`; nếu mở rộng chạy nhiều replica song song cần chuyển sang kho dùng chung (PostgreSQL/Redis) qua giao diện `RateLimitStore` đã tách sẵn.
3. **Quét lỗ hổng phụ thuộc & quét động trên bản demo online**: chưa ghi nhận kết quả chạy `npm audit`, `pip-audit` và quét chủ động (ví dụ OWASP ZAP) trên URL triển khai thật trong tài liệu này; cần thực hiện và đính kèm ảnh chụp header phản hồi thực tế trước khi hoàn thiện Chương 6 của báo cáo nộp.
