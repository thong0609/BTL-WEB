# Nhật ký quyết định Identity

Ngày lập 21/11/2026.
Người quyết định: vq (Identity Backend và Frontend).

File này ghi quyết định của riêng Identity. Quyết định chung của nhóm nằm ở
[CAC-QUYET-DINH-THIET-KE.md](CAC-QUYET-DINH-THIET-KE.md). Schema Identity vẫn nằm ở
`MO-TA-HE-THONG.md` (F.2, F.3, F.3A);
file này không giữ bản sao song song (DEC-09).

## Phân loại quyết định

Hỏi: **nếu quyết định này đổi, ai phải sửa code hoặc test?**

1. **Service-local:** chỉ mình Identity tự sửa. Chủ Identity tự quyết và ghi ở file này (mã `IDN-xx`).
2. **Cross-component:** chỉ các phần do chủ Identity phụ trách (Backend, Frontend), nhưng có chạm kiến trúc dùng chung. Ghi nhận và kiểm tra tương thích; nếu chạm thành phần dùng chung (như Gateway) thì ghi ở file chung.
3. **Cross-service:** có service hoặc thành phần khác phải sửa hoặc bị ảnh hưởng. Ghi ở `CAC-QUYET-DINH-THIET-KE.md` dạng PROPOSED, thông báo và xin review bên liên quan.

Luật cứng: thứ gì nhìn thấy được từ bên ngoài Identity thì không phải service-local. Gồm nội dung
`openapi.yaml` và `HTTP-API.md`, error code, response của `GET /users/me`, cookie hoặc header đi qua Gateway,
format hoặc claim của token nếu service khác verify, route Gateway, `packages/backend-common`, và schema
lệch với `MO-TA-HE-THONG.md`. Nếu một quyết định có cả phần local lẫn phần chạm ra ngoài, phần local ghi ở đây,
phần chạm ra ngoài đi theo kênh riêng và được ghi ở dòng "Chạm ra ngoài Identity".

Trạng thái: ACCEPTED hoặc SUPERSEDED. Không sửa đè quyết định cũ; muốn đổi thì tạo mã mới và chuyển mã cũ sang SUPERSEDED.

## Bảng tóm tắt

| Mã | Quyết định | Trạng thái |
| --- | --- | --- |
| IDN-01 | Hai phương thức đăng nhập; Identity tự cấp token nội bộ | ACCEPTED |
| IDN-02 | Google OIDC: Authorization Code + PKCE + state + nonce | ACCEPTED |
| IDN-03 | Email Google trùng: không auto-merge, đăng nhập tài khoản cũ rồi liên kết | ACCEPTED |
| IDN-04 | Bảng `user_identities`, định danh bằng Google `sub` | ACCEPTED |
| IDN-05 | `users.password_hash` nullable | ACCEPTED |
| IDN-06 | Access Token JWT RS256, TTL 15 phút | ACCEPTED |
| IDN-07 | Refresh Token opaque, chỉ lưu hash, rotation + reuse detection theo family | ACCEPTED |
| IDN-08 | Refresh TTL: idle 7 ngày, absolute 30 ngày | ACCEPTED |
| IDN-09 | Giữ lịch sử refresh sau rotation, dọn theo cấu hình vận hành | ACCEPTED |
| IDN-10 | Hoãn xác minh email khi đăng ký khỏi MVP | ACCEPTED |
| IDN-11 | Hoãn đặt mật khẩu cho tài khoản chỉ có Google khỏi MVP | ACCEPTED |
| IDN-12 | Bộ dependency xác thực và cách xác minh Google ID Token | ACCEPTED |
| IDN-13 | Cookie OAuth mã hóa bằng AES-256-GCM | ACCEPTED |
| IDN-14 | Argon2id t=3, m=64 MiB, p=1, pool riêng 4 worker | ACCEPTED |
| IDN-15 | Hình dạng Access Token và định dạng Refresh Token | ACCEPTED |
| IDN-18 | `AUTH_TRUSTED_ORIGINS`: danh sách origin tin cậy cho endpoint dùng cookie | ACCEPTED |
| IDN-19 | Bảy lựa chọn của refresh, logout, `/users/me` và các lựa chọn của register, login | ACCEPTED |
| IDN-20 | `create-admin`: kiểm đầu vào trước khi hỏi mật khẩu, không chặn ADMIN thứ hai, có hướng dẫn | ACCEPTED |
| IDN-21 | Xử lý NUL và surrogate lẻ trong email, họ tên, dữ liệu Google | ACCEPTED |
| IDN-22 | `proxy_headers=False`: không tin `X-Forwarded-*` | ACCEPTED |
| IDN-23 | `purge-sessions` và index `ix_refresh_sessions_replaced_by_id` (migration 0003) | ACCEPTED |
| IDN-24 | Giới hạn tần suất của Identity (D.1 đến D.10; D.5 sửa bằng cookie thiết bị) | ACCEPTED |
| IDN-25 | Quên mật khẩu: link một lần qua email, Identity tự gửi SMTP; mở cho tài khoản Google-only | ACCEPTED |
| IDN-26 | Siết chuẩn hóa/kiểm tra email đầu vào chống nhiều người nhận (BE-5) | ACCEPTED |
| IDN-27 | Cô lập bộ đếm `InMemoryRateLimitStore` theo từng rule (BE-6) | ACCEPTED |

Tham chiếu sang file chung: cookie (DEC-16), Origin/Referer (DEC-17), popup Google (DEC-18),
Gateway (DEC-15), bootstrap ADMIN (DEC-19), giới hạn tần suất và 429 (DEC-20).

---

**IDN-01 — Hai phương thức đăng nhập, Identity tự cấp token nội bộ**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Tài liệu hiện chỉ mô tả Email/Password. Yêu cầu bổ sung là đăng nhập bằng Google.
- **Quyết định:** Hỗ trợ Email/Password và Google. Dù đăng nhập bằng cách nào, Identity xác minh, tìm hoặc tạo User nội bộ rồi cấp Access Token và Refresh Token của BTL-WEB. Google chỉ xác thực danh tính. Không dùng Google token làm token hệ thống và không lưu Google token (MVP không gọi Google API).
- **Lý do và phương án đã cân nhắc:** Identity là nơi quản lý role, status và phiên. Đã loại: chỉ Email/Password, chỉ Google, dùng Google Access/Refresh Token thay token nội bộ.
- **Hệ quả / công việc phát sinh:** Thêm endpoint Google start/callback ngoài 5 endpoint hiện có.
- **Chạm ra ngoài Identity:** việc thêm endpoint vào `openapi.yaml` và `HTTP-API.md` là PR contract chung, ngoài file này.
- **Tài liệu, contract và test cần đổi:** `DAC-TA-NGHIEP-VU.md` (UC đăng nhập Google), `KE-HOACH-KIEM-THU.md`.

**IDN-02 — Google dùng OIDC Authorization Code + PKCE + state + nonce**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Cần luồng Google chống CSRF, replay và chặn authorization code.
- **Quyết định:** Dùng Authorization Code + PKCE, kèm `state` và `nonce`. Backend Identity trao đổi code và xác minh ID Token; frontend không xử lý Client Secret hay ID Token.
- **Lý do và phương án đã cân nhắc:** Đây là luồng chuẩn hiện hành cho ứng dụng web có backend.
- **Hệ quả / công việc phát sinh:** Cần cấu hình `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` (tên là đề xuất; không commit secret). Cần thư viện xác minh ID Token: chưa thêm dependency, chờ duyệt từng thư viện. Chi tiết kiểm tra claim ID Token để ở thiết kế Google OIDC.
- **Chạm ra ngoài Identity:** nơi lưu `state`/`nonce`/`code_verifier` và việc đi qua popup, Gateway thuộc DEC-18 và DEC-15.
- **Tài liệu, contract và test cần đổi:** `MO-TA-HE-THONG.md` mục G, `KE-HOACH-KIEM-THU.md` (state sai, nonce sai, code replay).

**IDN-03 — Email Google trùng tài khoản cũ: không auto-merge**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Người dùng đăng nhập Google bằng email đã có tài khoản Email/Password.
- **Quyết định:** Không cấp phiên và không tự gộp. Người dùng đăng nhập tài khoản cũ, xác thực lại mật khẩu, rồi chủ động liên kết. Điều kiện liên kết: Google identity đã xác minh, email Google đã xác minh và khớp email nội bộ, `sub` chưa gắn User khác. Mỗi User tối đa một Google identity trong MVP.
- **Lý do và phương án đã cân nhắc:** Tránh chiếm tài khoản và tài khoản trùng. Đã loại: tự liên kết khi email trùng.
- **Hệ quả / công việc phát sinh:** Cần endpoint và UI liên kết. Chưa chốt: request, response, error code của linking.
- **Chạm ra ngoài Identity:** endpoint linking đi vào contract chung (PR contract).
- **Tài liệu, contract và test cần đổi:** `DAC-TA-NGHIEP-VU.md`, `KE-HOACH-KIEM-THU.md` (email trùng, sai mật khẩu, `sub` đã gắn User khác, email Google chưa xác minh).

**IDN-04 — Bảng `user_identities`; định danh Google bằng `sub`**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Cần lưu danh tính từ provider mà không nhét vào `users`.
- **Quyết định:** Thêm bảng `user_identities` (`id`, `user_id`, `provider`, `provider_subject`, `provider_email` nullable, `created_at`). Định danh Google bằng `sub`, không dùng email. UNIQUE `(provider, provider_subject)` và UNIQUE `(user_id, provider)`. Không lưu Google token.
- **Lý do và phương án đã cân nhắc:** Tách danh tính provider khỏi User. Đã loại: lưu Google identity trong `users`.
- **Hệ quả / công việc phát sinh:** Migration `0002_identity_auth_schema` tạo bảng. Race khi liên kết dựa vào UNIQUE rồi bắt `IntegrityError`, không check-then-insert. Chi tiết cột, CHECK và tên constraint ở `MO-TA-HE-THONG.md` (F.2, F.3, F.3A).
- **Chạm ra ngoài Identity:** cập nhật `MO-TA-HE-THONG.md` (bảng `identity_db`, quan hệ F.1, mục mới F.3A) là sửa file chung, theo DEC-09 không để hai bản song song.
- **Tài liệu, contract và test cần đổi:** test DB cho hai UNIQUE, CHECK `provider` và FK RESTRICT.

**IDN-05 — `users.password_hash` nullable**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Tài khoản tạo bằng Google không có mật khẩu.
- **Quyết định:** `password_hash` cho phép NULL. Quy tắc "có password hoặc có ít nhất một identity" enforce bằng application validation, không dùng trigger và không CHECK xuyên bảng.
- **Lý do và phương án đã cân nhắc:** CHECK của PostgreSQL không tham chiếu bảng khác; trigger làm MVP nặng thêm. Đã loại: trigger hoặc CHECK xuyên bảng.
- **Hệ quả / công việc phát sinh:** Register luôn yêu cầu mật khẩu. Google signup tạo `users` và `user_identities` trong cùng một transaction. Login Email/Password với `password_hash` NULL phải trả lỗi chung. Cần test chứng minh invariant.
- **Chạm ra ngoài Identity:** sửa F.2 trong `MO-TA-HE-THONG.md`.
- **Tài liệu, contract và test cần đổi:** test application cho invariant; xem thêm IDN-11.

**IDN-06 — Access Token JWT RS256, TTL 15 phút**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Cần định dạng Access Token ngắn hạn.
- **Quyết định:** JWT ký RS256, TTL 15 phút, private key chỉ thuộc Identity. Quyết định này không chốt service nào verify token.
- **Lý do và phương án đã cân nhắc:** Theo quyết định RS256 đã duyệt trước đó. Topology verify để ngoài để không đụng DEC-14, nơi Inventory hiện xác minh qua `GET /api/v1/users/me`.
- **Hệ quả / công việc phát sinh:** Access Token đã phát hành còn hiệu lực đến `exp` (mục G). Cần thư viện ký JWT: chưa thêm dependency, chờ duyệt. Chưa có tên biến cấu hình key và issuer.
- **Chạm ra ngoài Identity:** `GET /users/me` phải tiếp tục trả `id`, `role`, `status` với ngữ nghĩa 401/403 đúng, vì Inventory phụ thuộc (`upstreams.py`, `require_admin`). Không thay đổi hành vi này nếu chưa thông báo. Nếu sau này service khác muốn tự verify JWT thì public key và claims trở thành contract và phải đi qua file chung.
- **Tài liệu, contract và test cần đổi:** `MO-TA-HE-THONG.md` mục G, test JWT (hết hạn, sai chữ ký, sai key) và test tương thích `/users/me`.

**IDN-07 — Refresh Token opaque, chỉ lưu hash, rotation và reuse detection theo family**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Cần phiên dài hạn an toàn, thu hồi được.
- **Quyết định:** Refresh Token là chuỗi ngẫu nhiên opaque; DB chỉ lưu SHA-256 hex (64 ký tự). Mỗi lần login tạo family mới. Rotation tạo record mới, không ghi đè. Xuất trình lại token đã rotate thì revoke cả family (reuse detection). Logout revoke family. Disable User revoke các session của User; User DISABLED không login và không refresh. Rotation chạy trong một transaction với `SELECT ... FOR UPDATE`, kèm partial unique index một family chỉ có một record chưa revoke.
- **Lý do và phương án đã cân nhắc:** Giảm thiệt hại khi lộ token, phát hiện đánh cắp. Không có grace window: hai request refresh song song cùng token sẽ bị coi là reuse, nên frontend phải single-flight (đã có trong `DAC-TA-NGHIEP-VU.md`).
- **Hệ quả / công việc phát sinh:** Thứ tự rotation: khóa record cũ, revoke, insert record mới, set `replaced_by_id`. Chi tiết schema (index, CHECK) ở `MO-TA-HE-THONG.md` F.3. Cách token đi qua cookie thuộc DEC-16 và DEC-17.
- **Tài liệu, contract và test cần đổi:** `MO-TA-HE-THONG.md` F.3, `KE-HOACH-KIEM-THU.md` (rotation, reuse, race, logout, disabled user).

**IDN-08 — Refresh TTL: idle 7 ngày, absolute 30 ngày**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Cần giới hạn tuổi thọ phiên kể cả khi người dùng hoạt động liên tục.
- **Quyết định:** Mỗi refresh token có idle TTL 7 ngày; mỗi family có absolute TTL 30 ngày. Thêm cột `family_expires_at`, bất biến trong family; `expires_at` không vượt `family_expires_at`.
- **Lý do và phương án đã cân nhắc:** Idle TTL tự trượt theo rotation nên cần mốc tuyệt đối để phiên không sống vô hạn.
- **Hệ quả / công việc phát sinh:** Record mới có `expires_at = min(now + 7 ngày, family_expires_at)`. DB có CHECK `expires_at <= family_expires_at`.
- **Chạm ra ngoài Identity:** sửa F.3 trong `MO-TA-HE-THONG.md`.
- **Tài liệu, contract và test cần đổi:** test hết hạn idle và absolute.

**IDN-09 — Giữ lịch sử refresh sau rotation; thời gian dọn theo cấu hình vận hành**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Reuse detection cần biết token đã rotate; nếu xóa ngay sẽ không phân biệt được token đã dùng với token không tồn tại.
- **Quyết định:** Không xóa record sau rotation. Thời gian lưu và cách dọn không cố định trong schema mà do cấu hình vận hành.
- **Lý do và phương án đã cân nhắc:** Cần cho reuse detection; chưa có yêu cầu lưu trữ dài hạn.
- **Hệ quả / công việc phát sinh:** Cần job dọn. Hướng thiết kế: xóa cả family khi `family_expires_at` đã qua mốc cắt (có index `ix_refresh_sessions_family_expires_at`). Self-FK `replaced_by_id` để NO ACTION để xóa cả chuỗi trong một câu lệnh và đã có test trong `tests/test_identity_models.py`.
- **Tài liệu, contract và test cần đổi:** test dọn family.

**IDN-10 — Hoãn xác minh email khi đăng ký khỏi MVP**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Xác minh email cần gửi mail, ngoài phạm vi MVP.
- **Quyết định:** Đăng ký không xác minh email trong MVP; sẽ gửi mail về email đăng ký sau MVP.
- **Lý do và phương án đã cân nhắc:** Giữ MVP gọn.
- **Hệ quả / công việc phát sinh:** Email nội bộ chưa được xác minh. Rủi ro: ai đó có thể đăng ký trước bằng email của người khác; khi chủ email đăng nhập Google, IDN-03 chặn thay vì gộp, nên không bị chiếm tài khoản nhưng bị kẹt. Cần ghi vào giới hạn MVP.
- **Tài liệu, contract và test cần đổi:** `MO-TA-HE-THONG.md` mục 8 (giới hạn MVP), `DAC-TA-NGHIEP-VU.md`.

**IDN-11 — Hoãn đặt mật khẩu cho tài khoản chỉ có Google khỏi MVP**

- **Ngày / người đề xuất / người duyệt:** 21/11/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Tài khoản chỉ có Google không có mật khẩu (IDN-05).
- **Quyết định:** MVP không có chức năng đặt mật khẩu cho tài khoản chỉ có Google. Tài khoản này chỉ đăng nhập bằng Google. Chức năng đặt mật khẩu làm sau MVP, kèm re-authentication.
- **Lý do và phương án đã cân nhắc:** Giữ MVP gọn, tránh mở thêm luồng nhạy cảm.
- **Hệ quả / công việc phát sinh:** Frontend phải xử lý trường hợp đăng nhập Email/Password vào tài khoản Google-only bằng lỗi chung.
- **Tài liệu, contract và test cần đổi:** `MO-TA-HE-THONG.md` mục 8, `KE-HOACH-KIEM-THU.md`.

**IDN-12 — Bộ dependency xác thực và cách xác minh Google ID Token**

- **Ngày / người đề xuất / người duyệt:** 03/12/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Identity cần băm mật khẩu, ký và verify JWT, mã hóa cookie OAuth và gọi Google. `main` chưa có thư viện nào cho việc này.
- **Quyết định:** Thêm bốn dependency cho `commerce-identity-service`: `argon2-cffi>=25.1,<26` (Argon2id), `PyJWT[crypto]>=2.15,<3` (ký và verify JWT RS256, verify Google ID Token), `cryptography>=50.0,<51` (khóa RSA và AES-GCM), `httpx>=0.28,<1` (tải JWKS của Google, đổi code lấy token). Chỉ nhận version đã upload từ 2 tuần trở lên, kể cả package kéo theo; specifier dạng cận dưới minor cộng trần major. `argon2-cffi-bindings` được ghim 26.1.0 trong `uv.lock` vì 26.2.0 (upload 13/11/2026) chưa đủ 2 tuần. Google ID Token được xác minh bằng PyJWT với JWKS của Google tải bằng httpx, luôn truyền `algorithms=["RS256"]`.
- **Lý do và phương án đã cân nhắc:** Cần kiểm `nonce` và chạy bất đồng bộ. Đã loại `google-auth` (`verify_oauth2_token` không có tham số nonce, code đồng bộ, kéo nhiều package), `authlib` (nặng, đụng thiết kế cookie của DEC-18), `python-jose` và `passlib`.
- **Hệ quả / công việc phát sinh:** `uv sync --locked` trong CI cần `uv.lock` khớp; `uv lock --upgrade` sẽ kéo lại `argon2-cffi-bindings` 26.2.0 hoặc mới hơn, nếu muốn giữ phải ghim lại. Dependency thêm sau này vẫn phải được chủ Identity duyệt từng thư viện.
- **Chạm ra ngoài Identity:** `uv.lock` là file chung của workspace; đã đi qua review ở PR #6.
- **Tài liệu, contract và test cần đổi:** không; code ở #6 (dependency), #12 (băm mật khẩu), #13 (Access Token), #14 (Refresh Token), #15 (Google ID Token), #16 (cookie OAuth).

**IDN-13 — Cookie OAuth mã hóa bằng AES-256-GCM**

- **Ngày / người đề xuất / người duyệt:** 03/12/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** DEC-18 để backend lưu `state`, `nonce` và `code_verifier` của luồng Google trong cookie ngắn hạn. Cookie này vừa không được lộ nội dung, vừa không được sửa hoặc dùng chéo.
- **Quyết định:** Cookie `googleOAuth` (TTL 10 phút) và `googleLinkTicket` (TTL 5 phút) được mã hóa AES-256-GCM. AAD là tên cookie, nonce 12 byte ngẫu nhiên mới mỗi lần mã hóa, thời điểm hết hạn `exp` nằm trong payload và được kiểm sau khi giải mã. Khóa là biến `OAUTH_COOKIE_SECRET`, bằng base64url của 32 byte ngẫu nhiên (43 ký tự); sai độ dài hoặc định dạng thì lỗi ngay khi khởi động.
- **Lý do và phương án đã cân nhắc:** Cần cả giữ kín lẫn xác thực, và AAD gắn giá trị với đúng tên cookie nên cookie này không dùng được ở chỗ của cookie kia. Đã loại: chỉ HMAC (không giấu nội dung), lưu phía server (cần kho lưu trữ, MVP không có Redis), Fernet (không có AAD).
- **Hệ quả / công việc phát sinh:** Hiện chỉ có một khóa, chưa có cơ chế xoay khóa; đổi khóa làm cookie đang dùng mất hiệu lực, chấp nhận được vì TTL ngắn. Tầng route còn phải đặt và xóa cookie với thuộc tính theo `HTTP-API.md` mục 5A.
- **Chạm ra ngoài Identity:** thuộc tính cookie đi qua Gateway nằm ở DEC-15, DEC-16 và DEC-18.
- **Tài liệu, contract và test cần đổi:** test của module ở #16; test route cho cookie hết hạn, sai tên, bị sửa thuộc task route.

**IDN-14 — Argon2id t=3, m=64 MiB, p=1, pool riêng 4 worker**

- **Ngày / người đề xuất / người duyệt:** 03/12/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Argon2 tốn bộ nhớ và CPU; chạy trong event loop sẽ chặn request khác, còn chạy trong executor mặc định có thể dùng quá nhiều bộ nhớ khi nhiều người đăng nhập cùng lúc.
- **Quyết định:** Argon2id với `time_cost=3`, `memory_cost=65536` KiB (64 MiB), `parallelism=1`. Băm và kiểm tra chạy trong `ThreadPoolExecutor` riêng 4 worker, tức bộ nhớ đỉnh khoảng 4 × 64 MiB. Khi không có User hoặc User không có mật khẩu, login vẫn kiểm một hash giả cố định để chi phí hash gần như không đổi.
- **Lý do và phương án đã cân nhắc:** `asyncio.to_thread` dùng executor mặc định tới 32 luồng, tức khoảng 2 GiB bộ nhớ đỉnh. Chọn `p=1` vì mỗi hash không sinh thêm luồng nội bộ nên các lần đăng nhập đồng thời ít tranh CPU; nhận định này chưa đối chiếu lại với RFC 9106 và OWASP. Phương án dự phòng là giữ mặc định thư viện `p=4`. Đo trên môi trường kiểm 1 CPU: khoảng 191 ms với `p=4`, 160 ms với `p=1`; chưa đo trên máy thật hoặc CI.
- **Hệ quả / công việc phát sinh:** Dùng `needs_rehash` để nâng cấp hash cũ khi đổi tham số. Hash giả chỉ cân bằng chi phí băm, không cân bằng thời gian truy vấn DB; phần đó thuộc task login. Độ dài mật khẩu 10–128 do schema của request kiểm, không do module.
- **Tài liệu, contract và test cần đổi:** test của module ở #12; test login không lộ email tồn tại thuộc task login.

**IDN-15 — Hình dạng Access Token và định dạng Refresh Token**

- **Ngày / người đề xuất / người duyệt:** 03/12/2026 / vq / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** IDN-06 và IDN-07 chốt thuật toán và vòng đời; chưa ghi rõ nội dung token.
- **Quyết định:** Access Token có header `alg=RS256`, `typ=JWT`, `kid`, và payload chỉ gồm `iss`, `sub`, `iat`, `exp`; không có `role` hay `status`. `kid` là base64url của SHA-256 trên SubjectPublicKeyInfo DER của khóa công khai. Khóa riêng nạp từ nội dung PEM trong biến `JWT_PRIVATE_KEY_PEM` (RSA, từ 2048 bit, không mã hóa); `JWT_ISSUER` mặc định `commerce-identity-service`. Refresh Token là 32 byte ngẫu nhiên mã hóa base64url (43 ký tự), chỉ lưu SHA-256 hex 64 ký tự, không dùng muối vì đã đủ 256 bit ngẫu nhiên; token sai dạng bị từ chối trước khi hash và trước khi truy vấn DB.
- **Lý do và phương án đã cân nhắc:** Role và status có thể đổi khi token còn hiệu lực nên không đưa vào token; Inventory đọc `GET /users/me` (IDN-06). Nhận PEM trực tiếp thay vì đường dẫn file để cấu hình qua biến môi trường như các secret khác.
- **Hệ quả / công việc phát sinh:** Đổi `JWT_ISSUER` làm mọi Access Token đang sống mất hiệu lực. Hiện chỉ có một khóa, chưa có JWKS hay endpoint công khai cho public key.
- **Chạm ra ngoài Identity:** nếu service khác tự verify JWT thì `iss`, `kid` và claims thành contract chung; việc đó chưa được quyết.
- **Tài liệu, contract và test cần đổi:** test của module ở #13 và #14.

**IDN-18 — Danh sách origin tin cậy cho endpoint dùng cookie: `AUTH_TRUSTED_ORIGINS`**

- **Ngày / người đề xuất / người duyệt:** chưa ghi trong tài liệu bàn giao (vq bổ sung khi review) / AI manager (đề xuất) / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** `POST /auth/refresh`, `POST /auth/logout` và `POST /auth/google/link/begin` dựa vào cookie nên cần chặn request do trang khác khởi tạo (DEC-17). DEC-17 chưa đặt tên biến cấu hình.
- **Quyết định:** Biến môi trường `AUTH_TRUSTED_ORIGINS`: danh sách phân tách dấu phẩy, mỗi phần tử có dạng `scheme://host[:port]`, không path, không `*`; scheme và host viết thường, cổng mặc định bị bỏ (`apps/identity-service/src/commerce_identity/origins.py:22-51`, `:64-77`). Để trống thì mọi request tới ba endpoint trên bị từ chối (`apps/identity-service/src/commerce_identity/settings.py:32-34`, mặc định `()`). Giá trị sai làm service không khởi động (`origins.py:73-74` ném `ValueError` trong validator `settings.py:39-42`). Request có `Origin` thì `Origin` phải khớp; chỉ khi không có `Origin` mới dùng origin của `Referer`; `Origin` có mặt nhưng không dùng được (kể cả `null`) không được thay bằng `Referer`; nhiều header `Origin` hoặc `Referer` bị từ chối; thiếu cả hai thì 403 `FORBIDDEN` "Request origin is not allowed" (`origins.py:80-94`). Kiểm tra là dependency ở mức route nên chạy trước khi đọc cookie hoặc chạm database (`apps/identity-service/src/commerce_identity/api.py:43-45`, dùng ở `api.py:121`, `api.py:144` và `apps/identity-service/src/commerce_identity/google_api.py:287`). `GET /auth/google/start`, `GET /auth/google/callback`, `register`, `login` không kiểm origin.
- **Lý do và phương án đã cân nhắc:** Bổ sung cho SameSite=Lax (DEC-16, DEC-17); MVP chưa dùng CSRF token riêng. Biến này khác `CORS_ORIGINS` của `packages/backend-common`, hai biến không dùng chung. Chưa ghi phương án khác được cân nhắc.
- **Hệ quả / công việc phát sinh:** Môi trường nào chạy Identity cũng phải đặt `AUTH_TRUSTED_ORIGINS` (ví dụ `http://localhost:3100`), nếu không thì refresh, logout và link/begin luôn trả 403. Gateway phải chuyển nguyên `Origin` và `Referer`; việc này Gateway đã làm (`apps/api-gateway/src/commerce_gateway/identity.py:23`, DEC-15).
- **Chạm ra ngoài Identity:** 403 `FORBIDDEN` nhìn thấy từ ngoài, đã mô tả ở `HTTP-API.md` mục 5B (đoạn "Kiểm tra nguồn gốc"). Cross-service: DEC-17.
- **Tài liệu, contract và test cần đổi:** văn bản DEC-17 trong `CAC-QUYET-DINH-THIET-KE.md` được sửa cùng PR này. Test: `tests/test_identity_origins.py`, `tests/test_identity_security_origin.py`, `tests/test_identity_settings.py`.

**IDN-19 — Bảy lựa chọn của refresh, logout, `/users/me` và các lựa chọn của register, login**

- **Ngày / người đề xuất / người duyệt:** chưa ghi trong tài liệu bàn giao (vq bổ sung khi review) / AI manager (đề xuất) / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Contract mô tả register, login, refresh, logout và `GET /users/me` nhưng chưa chốt mã lỗi và hành vi biên khi hiện thực.
- **Quyết định:** *Bảy lựa chọn của session.* (1) `/auth/refresh` lỗi trả 401 `AUTH_INVALID` cho cookie thiếu, sai dạng, không có trong database, token đã bị thay thế (dùng lại) hoặc User DISABLED; `SESSION_EXPIRED` chỉ cho token quá hạn idle hoặc tuyệt đối (`apps/identity-service/src/commerce_identity/auth_service.py:212-213`, `:258-268`). (2) User DISABLED refresh: thu hồi cả family rồi 401 (`auth_service.py:273-275`). (3) `/auth/logout` luôn trả 204 và xóa cookie, kể cả khi cookie thiếu, sai dạng hoặc token không tồn tại (`auth_service.py:308-333`, `api.py:144-160`). (4) Logout bằng token đã rotate vẫn thu hồi cả family (`auth_service.py:324-333`, thu hồi theo `family_id` của dòng tìm được). (5) Chưa có khóa ký: `/auth/refresh` và `GET /users/me` trả 503 `DEPENDENCY_UNAVAILABLE`, logout vẫn 204 vì không cần khóa (`api.py:48-51`, `:129`, `:171`). (6) Thiếu cả `Origin` lẫn `Referer` thì 403 (`origins.py:93-94`, xem IDN-18). (7) `GET /users/me` trả 401 `AUTH_INVALID` khi User trong token không còn tồn tại (`auth_service.py:336-357`); User DISABLED vẫn nhận 200 kèm `status` để người gọi tự kiểm.
  *Lựa chọn của register và login (PR #24).* Email trùng: 409 `CONFLICT` (`auth_service.py:108-130`). User DISABLED đăng nhập: 403 `FORBIDDEN` chỉ sau khi mật khẩu đúng, sai mật khẩu vẫn 401 (`auth_service.py:186-190`). Mật khẩu đăng nhập dài 1 đến 128 ký tự, mật khẩu đăng ký 10 đến 128 (`apps/identity-service/src/commerce_identity/schemas.py:17-18`, `:45-54`). Thiếu `JWT_PRIVATE_KEY_PEM` thì service vẫn chạy và login trả 503 `DEPENDENCY_UNAVAILABLE` (`apps/identity-service/src/commerce_identity/components.py:46-52`, `api.py:105`). Băm và kiểm tra Argon2 nằm ngoài transaction (`auth_service.py:113`, `:179-191`). Email lạ hoặc User không có `password_hash` thì chạy `verify_against_dummy` rồi trả đúng 401 như sai mật khẩu (`auth_service.py:179-182`). Đăng nhập tự nâng hash cũ bằng `needs_rehash` (`auth_service.py:191-199`). User-Agent lưu tối đa 512 ký tự (`auth_service.py:39`, `:73-74`). Response có `Cache-Control: no-store` (`api.py:92`, `:117`, `:140`, `:159`, `:173`).
- **Lý do và phương án đã cân nhắc:** Lý do ghi trong code và contract: logout luôn 204 để không dùng được để dò token (`auth_service.py:311-316`, `HTTP-API.md` mục 5B); chỉ người đã chứng minh mật khẩu mới biết tài khoản bị khóa (`auth_service.py:188`); cùng chi phí băm cho email lạ (`auth_service.py:180`). Role và status không đưa vào token nên `/users/me` là nguồn sự thật (IDN-06, IDN-15). Chưa ghi phương án khác được cân nhắc cho từng điểm.
- **Hệ quả / công việc phát sinh:** Access Token đã cấp vẫn dùng được tối đa 15 phút sau logout (IDN-06). Chưa có giới hạn tần suất cho login và register (IDN-24). Hai việc còn để ngỏ, chưa phải quyết định: refresh trả 401 chưa xóa cookie chết; token hết hạn idle chưa bị đánh dấu thu hồi.
- **Chạm ra ngoài Identity:** Mã lỗi, 503, cookie và nội dung `/users/me` nhìn thấy từ ngoài, đã mô tả ở `HTTP-API.md` mục 5B. Bốn service gọi `GET /api/v1/users/me`: Inventory (`apps/inventory-service/src/commerce_inventory/dependencies.py:33`), Catalog (`apps/catalog-service/src/commerce_catalog/upstreams.py:43`), Payment (`apps/payment-service/src/commerce_payment/security.py:47`) và Order (`apps/order-service/src/commerce_order/clients/identity.py:38-58`, không cache; mã khác 200 và 401 thì 503 `AUTH_UNAVAILABLE`).
- **Tài liệu, contract và test cần đổi:** không cần đổi thêm khi `HTTP-API.md` mục 5B khớp. Test: `tests/test_identity_session_api.py`, `tests/test_identity_auth_api.py`, `tests/test_identity_auth_wiring.py`.

**IDN-20 — `create-admin`: kiểm đầu vào trước khi hỏi mật khẩu, không chặn ADMIN thứ hai, có hướng dẫn**

- **Ngày / người đề xuất / người duyệt:** 10/12/2026 / AI manager (đề xuất) / vq (xác nhận ba điểm phụ)
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Đăng ký công khai chỉ tạo CUSTOMER; cần cách an toàn tạo ADMIN đầu tiên (DEC-19). Ngoài phần lõi, có ba điểm phụ cần chốt.
- **Quyết định:** Lệnh `python -m commerce_identity create-admin --email EMAIL --full-name NAME` (`apps/identity-service/src/commerce_identity/__main__.py:29-32`, `apps/identity-service/src/commerce_identity/admin_cli.py:29`, `:38-44`). Chạy không đối số vẫn là chạy service (`__main__.py:37-39`). Mật khẩu nhập ở prompt ẩn hai lần, từ chối khi stdin không phải TTY, không nhận qua tham số hay biến môi trường (`admin_cli.py:63-67`, `:81-84`). Dùng hàm riêng `create_admin_user`, không thêm `role` vào `register_user` (`auth_service.py:132-158`). Email đã có tài khoản, kể cả CUSTOMER, bị từ chối và không bị nâng quyền (`auth_service.py:153-157`, `admin_cli.py:92-94`). In `Created ADMIN <id> <email>`, không in mật khẩu (`admin_cli.py:98`). Mã thoát 0 hoặc 1 từ lệnh, 2 khi sai tham số hoặc lệnh lạ (`admin_cli.py:30-31`, `__main__.py:42-47`). Chạy bằng `DATABASE_URL` runtime của service (`admin_cli.py:5-8`, `:102-110`). Ba điểm phụ: (a) kiểm email và họ tên trước khi hỏi mật khẩu (`admin_cli.py:71-81`: hai phép kiểm đứng trước dòng `prompt`); (b) không chặn tạo ADMIN thứ hai (`admin_cli.py:9`); (c) có hướng dẫn trong `docs/development/HUONG-DAN-CHAY-DU-AN.md:267-273`.
- **Lý do và phương án đã cân nhắc:** Người chạy lệnh đã giữ `DATABASE_URL` nên lệnh không cấp thêm quyền (`admin_cli.py:6-9`). Đã loại: seed ADMIN trong migration hoặc từ biến môi trường lúc khởi động; mật khẩu qua argv, biến môi trường hoặc pipe (`admin_cli.py:64-65`: mật khẩu sẽ nằm trong script hoặc log CI); thêm `role` vào `register_user`; tự nâng CUSTOMER lên ADMIN.
- **Hệ quả / công việc phát sinh:** Chưa thử prompt ẩn với TTY thật và chưa chạy trên Supabase thật. Git Bash/mintty có thể làm `isatty()` trả False nên lệnh từ chối; dùng cmd.exe hoặc PowerShell.
- **Chạm ra ngoài Identity:** Cách tạo ADMIN ảnh hưởng người kiểm thử của Inventory, Order và các service khác (DEC-19). Văn bản DEC-19 được cập nhật cùng PR này.
- **Tài liệu, contract và test cần đổi:** `HUONG-DAN-CHAY-DU-AN.md` đã có đoạn hướng dẫn. Test: `tests/test_identity_admin_cli.py`.

**IDN-21 — Xử lý NUL (U+0000) và surrogate lẻ**

- **Ngày / người đề xuất / người duyệt:** chưa ghi trong tài liệu bàn giao (vq bổ sung khi review) / AI manager (từ phát hiện của task kiểm thử bảo mật) / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** NUL hoặc surrogate lẻ (U+D800 đến U+DFFF) trong email hoặc `fullName` qua được validation nhưng PostgreSQL không lưu được, dẫn tới 500. Claim `name` của Google chứa NUL làm callback trả 500.
- **Quyết định:** "Không lưu được" chỉ gồm U+0000 và surrogate lẻ; không từ chối emoji, dấu kết hợp hay chữ viết phải sang trái (`apps/identity-service/src/commerce_identity/text_safety.py:1-22`). Email và `fullName` chứa ký tự đó bị từ chối ở schema, thành 400 `VALIDATION_ERROR` (`apps/identity-service/src/commerce_identity/schemas.py:21-32`, `:38-44`; login dùng cùng kiểu `Email` ở `schemas.py:62-64`). Tên từ Google: ký tự xấu bị cắt bỏ, rỗng thì lấy phần trước `@` của email Google, vẫn rỗng thì `GOOGLE_AUTH_FAILED` (`apps/identity-service/src/commerce_identity/google_service.py:68-76`). `sub` hoặc email Google chứa ký tự xấu thì `GOOGLE_AUTH_FAILED` (`google_service.py:79-81`, `:101-102`, `:176`). Mật khẩu không đổi: mật khẩu chứa NUL vẫn hợp lệ vì chỉ đi vào hàm băm.
- **Lý do và phương án đã cân nhắc:** Tên Google chỉ là nhãn nên được làm sạch thay vì từ chối (`google_service.py:72`); `sub` và email đi vào database nguyên dạng nên bị từ chối (`google_service.py:80`). Không làm: sửa User-Agent chứa NUL (không tới được từ mạng); `/docs`, `/openapi.json`, giới hạn kích thước body (thuộc `backend-common` và Gateway); marker pytest `slow` (cần sửa `pyproject.toml`, đang bật `--strict-markers`).
- **Hệ quả / công việc phát sinh:** Có thêm đường 400 ở `schemas.py`; không thêm thông báo riêng ở frontend vì người dùng không gõ được NUL.
- **Chạm ra ngoài Identity:** Không đổi contract: `VALIDATION_ERROR` và `GOOGLE_AUTH_FAILED` đã có. `HTTP-API.md` không nhắc riêng trường hợp này.
- **Tài liệu, contract và test cần đổi:** không bắt buộc. Test: `tests/test_identity_text_safety.py`, `tests/test_identity_security_input.py`, `tests/test_identity_security_google.py`.

**IDN-22 — `proxy_headers=False`: không tin `X-Forwarded-*`**

- **Ngày / người đề xuất / người duyệt:** 08/12/2026 / AI manager (đề xuất) / vq (chọn "theo khuyến nghị" trong lô quyết định)
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** uvicorn mặc định tin `X-Forwarded-For` và `X-Forwarded-Proto` từ peer loopback. Sau Next rewrite và Gateway, mọi request tới Identity đến từ cùng một địa chỉ, nên header này do client gửi có thể làm `request.client` sai.
- **Quyết định:** `serve()` chạy uvicorn với `proxy_headers=False` (`apps/identity-service/src/commerce_identity/__main__.py:15-26`, comment ở `:23-24`). `request.client` luôn là peer thật. Cờ `Secure` của cookie lấy từ cấu hình `refresh_cookie_secure`, không từ header (`apps/identity-service/src/commerce_identity/settings.py:29-31`).
- **Lý do và phương án đã cân nhắc:** Hai lý do ghi ở comment trong `__main__.py:23-24`. Hệ quả cho rate limit: khóa theo IP không dùng được (IDN-24).
- **Hệ quả / công việc phát sinh:** Identity không thấy địa chỉ client thật; khi cần bucket theo IP phải có nguồn IP tin cậy riêng.
- **Chạm ra ngoài Identity:** Không đổi contract. Gateway giữ nguyên danh sách header chiều vào (`apps/api-gateway/src/commerce_gateway/identity.py:23`, không có `X-Forwarded-*`).
- **Tài liệu, contract và test cần đổi:** không. Test: `tests/test_identity_hardening.py:186-187`.

**IDN-23 — `purge-sessions` và index `ix_refresh_sessions_replaced_by_id`**

- **Ngày / người đề xuất / người duyệt:** 08/12/2026 cho `purge-sessions`; ngày duyệt index (migration 0003) chưa ghi trong tài liệu bàn giao / AI manager (đề xuất) / vq (duyệt phương án index)
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** `refresh_sessions` chỉ lớn lên (mỗi login hoặc refresh thêm một dòng; IDN-09 giữ lịch sử). Khóa ngoại tự tham chiếu `replaced_by_id` là NO ACTION nên không xóa theo `LIMIT` hay theo `family_id` được. Khóa ngoại đó không có index, nên mỗi dòng bị xóa làm PostgreSQL quét tuần tự cả bảng để kiểm tra khóa.
- **Quyết định:** Lệnh `python -m commerce_identity purge-sessions [--older-than-days 7] [--batch-size 1000] [--dry-run]` (`apps/identity-service/src/commerce_identity/purge_sessions.py:1-14`, `:40-45`, `:67-69`). Chỉ xóa dòng có `family_expires_at` sớm hơn `now - N ngày`. Cắt lô theo *giá trị* `family_expires_at`, không dùng `LIMIT` hay `family_id`, nên một family không bị cắt đôi (`purge_sessions.py:101-118`). Mỗi lô một transaction, commit trước lô sau (`purge_sessions.py:12-14`). Tham số ngoài khoảng (`--older-than-days` 1 đến 3650, `--batch-size` 1 đến 100000) thoát mã 2. Thêm index thường `ix_refresh_sessions_replaced_by_id` trên `refresh_sessions(replaced_by_id)` bằng migration `0003_identity_replaced_by_index`, `down_revision` là `0002_identity_auth_schema` (`apps/identity-service/migrations/versions/0003_identity_replaced_by_index.py:5-17`).
- **Lý do và phương án đã cân nhắc:** Số đo trên PostgreSQL 16 dựng trong sandbox của agent, **không phải Supabase**, do verifier và worker báo, chưa chạy lại khi viết mục này. Không có index: 10.000 dòng, lô 1000 mất 3,7 s; 20.000 dòng 15,4 s; 40.000 dòng 60 s; 100.000 dòng quá timeout 5,02 s ở lô đầu và xóa 0 dòng. Có index: 20.000 dòng từ 14,98 s xuống 0,24 s; 100.000 dòng từ timeout xuống 2,5 s; khoảng 87.000 dòng từ timeout 5,04 s xuống xóa hết 87.328 dòng trong 88 lô, 6,28 s; `EXPLAIN` một lô 1000 dòng: kiểm tra khóa ngoại từ 1318 ms xuống 7,4 ms. Đã loại: xóa theo `LIMIT` hoặc `family_id` (vi phạm khóa ngoại tự tham chiếu); chỉ giảm cỡ lô hoặc chỉ nâng timeout (vẫn bậc hai hoặc không co giãn).
- **Hệ quả / công việc phát sinh:** Chi phí ghi tăng khoảng 10 đến 25% ở một lần đo nhiễu, chưa kết luận; bảng có 6 index. `CREATE INDEX` thường khóa ghi (khoảng 0,12 đến 0,21 s ở 87.000 dòng). Trên bảng lớn phải áp migration 0003 trước khi chạy lệnh; migration 0003 **chưa được áp** lên Supabase dev hay môi trường triển khai, và **chưa có ai lập lịch** `purge-sessions`: không lập lịch trước khi 0003 được áp. Hạn chế đã biết: lỗi DB giữa chừng (không phải timeout) không nêu số dòng đã xóa; cổng trong `DATABASE_URL` lớn hơn 65535 gây `OverflowError` chưa bắt.
- **Chạm ra ngoài Identity:** Migration thuộc schema `commerce_identity`; người phụ trách DB áp lên DB dùng chung. Không đổi contract.
- **Tài liệu, contract và test cần đổi:** `docs/development/HUONG-DAN-CHAY-DU-AN.md:286-293` mô tả lệnh. Test: `tests/test_identity_purge_sessions.py`, `tests/test_identity_replaced_by_index.py`, `tests/test_identity_models.py`.

**IDN-24 — Giới hạn tần suất của Identity (thiết kế D.1 đến D.10)**

- **Ngày / người đề xuất / người duyệt:** 10/12/2026 / AI manager (đề xuất, tài liệu thiết kế D bản 3-1) / vq (chọn "theo khuyến nghị")
- **Trạng thái:** ACCEPTED. Đã triển khai ở PR #58 (`rate_limit.py`) và PR sửa kèm theo (`login_devices.py`, nhánh 429 ở web). D.5 được sửa ngày 14/12/2026, xem phần sửa đổi bên dưới.
- **Bối cảnh và vấn đề:** Login, register và `link/begin` cho phép đoán mật khẩu không giới hạn; hàng đợi Argon2 cũng không giới hạn (ngoài phạm vi giai đoạn này).
- **Quyết định:** (D.1) Giai đoạn 1 chỉ giới hạn `POST /auth/login`, `POST /auth/register`, `POST /auth/google/link/begin`; không giới hạn refresh, logout, Google start/callback, `/users/me`, `/users/me/identities`. (D.2) Bộ đếm trong bộ nhớ từng process, có giao diện sẵn để thay bằng Postgres; chuyển Postgres khi có từ 2 instance Identity (giả định hiện tại: 1 instance). (D.3) Khóa đếm: email đã băm (login, register) và `user_id` (link/begin); không dùng `request.client` vì sau Next và Gateway mọi người chung một địa chỉ (IDN-22); bucket theo IP tắt cho tới khi có nguồn IP tin cậy. (D.4) Ngưỡng mặc định, đưa vào `Settings`, là ước đoán chưa đo: login 10 lần trong 15 phút, register 5 lần trong 1 giờ, link/begin 5 lần trong 15 phút. Login chỉ đếm 401 `AUTH_INVALID`, không đếm 403 (đã nêu ở contract). (D.5) Chấp nhận việc kẻ tấn công khóa một tài khoản tối đa 15 phút mỗi lần; bộ đếm đặt lại khi thành công; giai đoạn 2 kết hợp IP. (D.6, D.7) Lỗi 429 `RATE_LIMITED` "Too many requests", `details.retryAfterSeconds`, kèm `Retry-After`; không sửa `backend-common`; thí nghiệm D.7 (do manager báo, chưa chạy lại khi viết mục này) cho thấy handler `ServiceError` cục bộ đăng ký sau `build_app` ghi đè handler chung cho mọi `ServiceError`, nên dùng lớp con `RateLimitedError(ServiceError)` để handler chỉ áp cho 429 và phải chạy lại trên `create_app` thật. (D.8) Xong: IDN-22. (D.9) Xong: IDN-23. (D.10) Giữ nguyên việc `AuthProvider` restore ở mỗi lần tải trang, ghi giới hạn (đã có purge và index). (D.11) Contract tách PR docs: xong (PR #31).
  **`GET /users/me` không bao giờ bị giới hạn**, cho mọi khóa kể cả IP.
- **Lý do và phương án đã cân nhắc:** Bốn service gọi `/users/me` ở mọi request có Bearer: Inventory, Catalog, Payment và Order (Order không cache, mã khác 200 và 401 trả 503 `AUTH_UNAVAILABLE`; `apps/order-service/src/commerce_order/clients/identity.py:38-58`). Nếu `/users/me` trả 429 thì cả hệ thống báo không xác minh được người dùng. Khóa theo email băm thay cho IP vì IP không phân biệt được người dùng (IDN-22). Không dùng Redis (MVP). Bảng bộ đếm Postgres hoãn: nếu làm phải là migration từ 0004 trở đi.
- **Sửa đổi D.5 (14/12/2026, review PR #58):** Không chấp nhận việc người khác khóa được chủ tài khoản nữa. Dùng IP thì không được: Next giữ nguyên `X-Forwarded-For` do client gửi (`??=`), nên IP giả được. Thay vào đó dùng cookie thiết bị (cách OWASP khuyên cho kiểu tấn công khóa tài khoản): đăng nhập thành công thì trình duyệt nhận cookie `loginDevice` (AES-GCM, HttpOnly, SameSite=Lax, path `/api/v1/auth/login`, 180 ngày) ghi email đã băm và một mã thiết bị ngẫu nhiên. Lần đăng nhập sau có cookie đúng email thì đếm theo mã thiết bị (cùng ngưỡng 10 lần/15 phút), không đếm vào bộ đếm chung của email. Người đoán mật khẩu không có cookie chỉ làm đầy bộ đếm chung. Còn hở: chủ tài khoản trên trình duyệt mới hoặc đã xóa cookie vẫn gặp bộ đếm chung. Khóa niêm phong lấy từ `OAUTH_COOKIE_SECRET`; không có thì tạo ngẫu nhiên lúc khởi động (khởi động lại thì cookie cũ hết tác dụng, người dùng quay về bộ đếm chung). Gateway cho cookie `loginDevice` đi qua.
- **Hệ quả / công việc phát sinh:** Web hiện câu "thử quá nhiều lần, thử lại sau N phút" cho login và register (N làm tròn lên từ `details.retryAfterSeconds`). Cấu hình ngưỡng sẽ thêm vào `Settings`. Hàng đợi Argon2 không giới hạn (D.13) và các điểm D.12 đến D.14 chỉ là đề xuất, chưa phải quyết định.
- **Chạm ra ngoài Identity:** Contract 429 đã merge ở dạng đề xuất (`docs/contracts/HTTP-API.md:110`, `:201-208`; `docs/contracts/openapi.yaml`, ba endpoint). Gateway chuyển tiếp `Retry-After` (`apps/api-gateway/src/commerce_gateway/identity.py:29`, `:31`). Phần cross-service ghi ở DEC-20.
- **Tài liệu, contract và test cần đổi:** khi triển khai: test race (`asyncio.Barrier`), test 429 cho ba endpoint, test `/users/me` không bao giờ 429; cập nhật `HTTP-API.md` mục 5B bỏ nhãn "đề xuất" khi chạy thật.

**IDN-25 — Quên mật khẩu**

- **Ngày / người đề xuất / người duyệt:** 15/12/2026 (duyệt 18/12/2026) / Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1) / vq
- **Trạng thái:** ACCEPTED
- **Bối cảnh và vấn đề:** Khách quên mật khẩu không có đường nào lấy lại tài khoản. Tài khoản chỉ đăng nhập Google muốn thêm mật khẩu cũng không có đường.
- **Quyết định:**
  - `POST /auth/password/forgot` luôn trả 202, gửi email chứa link `/reset-password#token=...` cho tài khoản ACTIVE.
  - `POST /auth/password/reset` đặt mật khẩu mới và thu hồi mọi refresh session.
  - Tài khoản Google-only (`users.password_hash IS NULL`) được phép đặt mật khẩu thông qua luồng quên mật khẩu (`POST /auth/password/forgot` → `POST /auth/password/reset`). Thao tác reset thành công đồng thời đánh dấu `email_verified_at` nếu đang `NULL` (`apps/identity-service/src/commerce_identity/password_reset.py:131-134`), vì người dùng đã chứng minh kiểm soát hộp thư (xem thêm DEC-33).
  - Bảng `password_reset_tokens` (`apps/identity-service/migrations/versions/0004_identity_password_reset.py`) chỉ lưu SHA-256 của token 256 bit. Link dùng một lần, hết hạn sau 30 phút (`RESET_LINK_TTL_MINUTES`, mặc định 30 tại `apps/identity-service/src/commerce_identity/settings.py:56`). Link mới làm link cũ hết dùng được: hàng user bị khóa trong lúc đó.
  - Giới hạn 3 yêu cầu mỗi giờ cho mỗi email, đếm mọi request (IDN-24).
- **Lý do và phương án đã cân nhắc:**
  - **Identity tự gửi SMTP sau response**, không qua notification-service: service đó lưu nội dung email vào database, mà nội dung này chứa link còn dùng được. Không cần outbox hay broker cho Identity.
  - Đổi lại, email gửi lỗi thì mất, không thử lại; người dùng yêu cầu link mới.
  - Token đặt sau `#` để không lọt vào log web hay `Referer`.
  - Mọi lỗi của link trả chung 400 `RESET_LINK_INVALID`.
- **Hệ quả / công việc phát sinh:**
  - Thời gian trả lời của `forgot` có khác chút giữa email có và không có tài khoản: thêm một lần ghi database. Đây là cùng mức chấp nhận như tra cứu email lúc login.
  - `purge-sessions` xóa cả link đã hết hạn trước mốc `--older-than-days`.
  - Bộ đếm nằm trong bộ nhớ, cùng giới hạn như IDN-24 (D.2).
- **Chạm ra ngoài Identity:**
  - Gateway thêm hai route và nhận 202 không body.
  - Web thêm trang `/forgot-password`, `/reset-password` và link "Quên mật khẩu?".
  - Docker: Identity dùng chung cấu hình SMTP với notification; Mailpit chạy mặc định.
- **Tài liệu, contract và test:**
  - Tài liệu: `docs/contracts/HTTP-API.md` mục 5B, `docs/contracts/openapi.yaml`.
  - Test: `tests/test_identity_password_reset.py`, `tests/test_gateway_identity.py`, `apps/web/tests/password-reset.test.ts`, `apps/web/tests/browser/password-reset.spec.ts`.

**IDN-26 — Siết chuẩn hóa/kiểm tra email đầu vào chống nhiều người nhận (BE-5)**

- **Ngày / người đề xuất / người duyệt:** 17/12/2026 (duyệt 18/12/2026) / vq / vq
- **Trạng thái:** ACCEPTED (triển khai trên nhánh `fix/identity-be-5-email-validation`, commit `1e013cd`, đang chờ merge vào `main`)
- **Bối cảnh và vấn đề:** `_EMAIL_SHAPE` trước đây chỉ kiểm có một `@`, không whitespace và có dấu chấm ở domain, nên có thể lọt ký tự phân tách hoặc cấu trúc nhiều người nhận / display-name khi đưa vào header email.
- **Quyết định:**
  - Siết `_normalized_email` (`apps/identity-service/src/commerce_identity/schemas.py`): từ chối các ký tự phân tách/đặc biệt `_EMAIL_FORBIDDEN_CHARS` (`,;:<>()"\[]`), whitespace (`ch.isspace()`) và ký tự điều khiển/format Unicode (`unicodedata.category(ch).startswith("C")`, gồm nhóm `Cf`, `Cc`).
  - Kiểm tra bằng `email.utils.parseaddr(email, strict=True)`: từ chối nếu có `display_name` hoặc `addr_spec != email`.
  - Với email ASCII (`email.isascii()`), kiểm tra thêm bằng `email.headerregistry.Address(addr_spec=email)` (bắt `ValueError`, `MessageError` và kiểm `not parsed.display_name and parsed.addr_spec == email`).
  - Mọi lỗi chuẩn hóa đều ném `ValueError("Email is not valid")`.
  - Giữ nguyên `normalize_email` trong `apps/identity-service/src/commerce_identity/emails.py` và giữ hỗ trợ local-part Unicode hợp lệ (non-ASCII bỏ qua bước `Address`, vẫn qua `_has_forbidden_email_char`, `_EMAIL_SHAPE` và `parseaddr(..., strict=True)`).
- **Lý do và phương án đã cân nhắc:** Chặn sớm ở schema (400 `VALIDATION_ERROR`) để ngăn tiêm nhiều người nhận hoặc display-name vào header email mà không làm hỏng tài khoản có local-part Unicode hợp lệ.
- **Hệ quả / công việc phát sinh:** Các schema đăng ký, đăng nhập và đầu vào dùng kiểu `Email` đều dùng chung `_normalized_email`.
- **Chạm ra ngoài Identity:** Không đổi contract HTTP (`400 VALIDATION_ERROR` đã có).
- **Tài liệu, contract và test:**
  - Không cần đổi contract.
  - Test (commit `1e013cd`): `tests/test_identity_emails.py`, `tests/test_identity_security_input.py`.

**IDN-27 — Cô lập bộ đếm `InMemoryRateLimitStore` theo từng rule (BE-6)**

- **Ngày / người đề xuất / người duyệt:** 17/12/2026 (duyệt 18/12/2026) / vq / vq
- **Trạng thái:** ACCEPTED (triển khai trên nhánh `fix/identity-be-6-per-rule-rate-limit`, commit `22866be`, đang chờ merge vào `main`)
- **Bối cảnh và vấn đề:** `InMemoryRateLimitStore` trước đây dùng chung một ngưỡng `max_keys` cho mọi rule; flood một rule (như `forgot-password`) với nhiều key khác nhau có thể đẩy (evict) bộ đếm của `login`, `login-device`, `register` hoặc `link-begin`.
- **Quyết định:**
  - Tách `InMemoryRateLimitStore` (`apps/identity-service/src/commerce_identity/rate_limit.py`) thành `_RuleEntries` độc lập theo `rule.name` (mỗi rule có `entries` và `by_window` riêng).
  - Giữ eviction `O(1)` (xóa entry hết hạn ở đầu `by_window` trước, rồi mới xóa entry lâu chưa cập nhật nhất ở đầu `entries`) và giữ `rate_limit_max_keys` làm ngưỡng mặc định cho từng rule.
  - Thêm tham số tùy chọn `max_keys_by_rule` trên `InMemoryRateLimitStore.__init__` và trường `Reservation.rule_name` (mặc định `""`, tương thích ngược: `release` fallback sang `reservation.bucket.split(":", 1)[0]`).
  - Flood một rule (như `forgot-password`) không làm mất bộ đếm của `login`, `login-device`, `register` hay `link-begin`.
- **Lý do và phương án đã cân nhắc:** Cô lập theo rule giúp một luồng bị spam không làm vô hiệu hóa giới hạn của luồng đăng nhập/đăng ký, đồng thời vẫn giữ thao tác `O(1)` trong bộ nhớ.
- **Giới hạn còn lại:**
  - Flood trên cùng một rule vượt quá `max_keys` của rule đó vẫn có thể đẩy key khác trong chính rule đó.
  - Bộ nhớ tối đa là `R * max_keys` (với `R` là số rule hoạt động).
  - Vẫn là bộ đếm per-process trong bộ nhớ (xem IDN-24 D.2).
- **Chạm ra ngoài Identity:** Không đổi contract hay schema.
- **Tài liệu, contract và test:**
  - Không cần đổi contract.
  - Test (commit `22866be`): `tests/test_identity_rate_limit_store.py`.
