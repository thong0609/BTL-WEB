# Nhật ký quyết định thiết kế

Ngày lập 24/10/2026. Phân biệt **đã xác nhận bởi người dùng** và **đề xuất kỹ thuật để nhóm review**. Mỗi quyết định mới ghi ngày, người chốt, lý do, hệ quả và tài liệu cần sửa; chưa có tên người review thì không tự ghi là đã được cả nhóm duyệt.

| Mã | Quyết định | Trạng thái | Lý do / hệ quả |
| --- | --- | --- | --- |
| DEC-01 | Một cửa hàng, không sàn nhiều người bán | Người dùng xác nhận | Không có shop, hoa hồng hoặc chia đơn theo người bán |
| DEC-02 | Nhóm 5 người, định hướng microservices | Người dùng xác nhận | Cần contract và tích hợp sớm |
| DEC-03 | Payment riêng, mô phỏng thuộc MVP | Người dùng xác nhận | 5 service nghiệp vụ; test thành công/thất bại/chậm và hoàn mô phỏng |
| DEC-04 | Next.js/TypeScript + FastAPI/Python; PostgreSQL/SQLAlchemy/Alembic/RabbitMQ/Compose | Frontend Next.js/TypeScript và backend FastAPI được người dùng xác nhận; thư viện phụ trợ là đề xuất | Thay frontend Vite và backend NestJS trước đây; khóa phiên bản và kiểm tra tích hợp |
| DEC-05 | Một kho, VND, COD và phí ship cố định | Đề xuất kế thừa | Giảm biến thể quy trình; phần phí ship được DEC-24 thay bằng phí theo vùng |
| DEC-06 | Một payment/order, một refund toàn phần/payment | Đề xuất | Retry cùng ID; thất bại đặt đơn mới sau hủy xong; không trả một phần |
| DEC-07 | Order điều phối, không có Saga service riêng | Đề xuất | Workflow lưu DB và outbox, không chỉ giữ RAM |
| DEC-08 | Outbox/inbox + unique operationId | Đề xuất cần thiết cho luồng | Gửi/nhận có thể trùng; không tuyên bố exactly-once |
| DEC-09 | Bản chính docs/, README ở gốc | Đề xuất tổ chức | Không sửa song song hai bản mô tả |
| DEC-10 | Quote không giữ giá/tồn; kiểm tra lại lúc tạo | Đề xuất mới | Thêm endpoint quote; PRICE_CHANGED yêu cầu xác nhận lại |
| DEC-11 | Khách chưa hủy khi PENDING; không tự hết hạn giữ | Đề xuất MVP | Cần job cảnh báo/đối chiếu để không mất dấu tiến trình |
| DEC-12 | Kubernetes/tracing nâng cao sau MVP | Đề xuất | Chỉ đổi nếu môn học bắt buộc, phải điều chỉnh thời gian |
| DEC-21 | Giá gạch ngang tự tính từ lịch sử giá, không nhập tay | Đề xuất | Chặn "giảm giá ảo"; sản phẩm mới phải đủ 30 ngày lịch sử mới hiện giảm |
| DEC-22 | Mã giảm giá thuộc Order, lượt dùng đếm từ đơn | Đề xuất | Chỉ trừ tiền hàng; khóa dòng mã khi tạo đơn; đơn hủy trả lại lượt |
| DEC-23 | Sổ địa chỉ thuộc Identity; đơn bắt buộc chọn Tỉnh → Phường/Xã | Đề xuất | Đơn chép địa chỉ và mã; tối đa 10 địa chỉ; admin không xem được sổ của khách |
| DEC-24 | Phí ship theo ba vùng, miễn phí từ một mức tiền hàng | Đề xuất | Cấu hình bằng env của Order; chưa có tỉnh thì báo mức cao nhất; mã giảm giá không đổi phí |
| DEC-25 | Đánh giá sản phẩm thuộc Order, chỉ người đã nhận hàng | Đề xuất | Mỗi khách một đánh giá mỗi sản phẩm; admin ẩn/hiện; đánh giá ẩn không tính điểm |
| DEC-26 | SEO: trang sản phẩm theo slug, dựng ở server | Đề xuất | Link cũ (id, slug cũ) chuyển 308; gateway không trả lời thì trang vẫn tải ở trình duyệt; cần `SITE_URL` |
| DEC-27 | Báo cáo doanh thu từ đơn COMPLETED, theo ngày hoàn thành giờ Việt Nam | Đề xuất | Tính lúc đọc trong Order; doanh thu = tổng khách trả; bán chạy tính tiền hàng trước giảm giá |
| DEC-28 | Trang chủ: cờ nổi bật ở Catalog, bán chạy công khai chỉ là danh sách id, đã xem lưu ở trình duyệt | Đề xuất | Bán chạy 30 ngày từ đơn COMPLETED; không lộ số lượng; đã xem chỉ giữ id trong localStorage |
| DEC-29 | Lọc theo thông số: khớp đúng giá trị, giá trị lọc tính từ thông số đang có | Đề xuất | `spec=Key:Value`; cùng key là "hoặc", khác key là "và"; không tách giá trị; không thêm bảng |
| DEC-30 | Sản phẩm tương tự ở Catalog; mua kèm ở Order, chỉ khi ít nhất 2 đơn có cả hai | Đề xuất | Tương tự: cùng danh mục, nhiều thông số trùng, giá gần; mua kèm: đơn COMPLETED 180 ngày, chỉ trả id |
| DEC-31 | Hỏi đáp sản phẩm ở Order, chỉ hiện khi cửa hàng đã trả lời | Đề xuất | Khách đăng nhập mới hỏi; tối đa 3 câu chờ mỗi sản phẩm; Catalog xác nhận sản phẩm đang bán; admin trả lời, ẩn |
| DEC-32 | Tra cứu đơn không cần đăng nhập bằng mã đơn và số điện thoại | Đề xuất | Trả lời giống nhau khi sai mã hoặc sai số; 5 lần sai mỗi mã trong 15 phút; chỉ trả thông tin không riêng tư |
| DEC-33 | Xác minh email trước khi đặt đơn | Đề xuất | Link trong email (24 giờ, chỉ lưu SHA-256); Order chặn `POST /orders` khi `emailVerified` false; Google, đặt lại mật khẩu, ADMIN xác nhận hộ cũng tính; tài khoản cũ coi như đã xác minh |
| DEC-34 | Nút chat Zalo / Messenger là link thường, không nhúng widget | Đề xuất | Link `zalo.me`, `m.me` mở tab mới; cấu hình ở server bằng biến môi trường; không script bên thứ ba, không lộ dữ liệu khách |
| DEC-35 | Trang chính sách trong web, đồng ý xử lý dữ liệu lưu ở Identity theo phiên bản | Đề xuất | Bốn trang song ngữ; ô đồng ý bắt buộc khi đăng ký; lưu thời điểm và ngày phiên bản; tài khoản cũ được hỏi, không bị chặn; nội dung cần chủ cửa hàng duyệt |
| DEC-36 | Giao diện cửa hàng theo bố cục siêu thị điện tử, thương hiệu riêng | Đề xuất | Header xanh có menu danh mục, banner kèm cột danh mục và ô phụ, dải cam kết, kệ sản phẩm trong khối trắng; không sao chép logo, màu, ảnh hay chữ của cửa hàng khác |

## Các mục cần chốt trong buổi khởi động

**DEC-13 — Supabase PostgreSQL cho dev chung (28/10/2026, ACCEPTED, đã làm rõ):** dev hằng ngày của nhóm dùng một project, database `postgres`, 5 schema và role runtime/migration riêng. Thành viên chạy backend trên laptop kết nối DB dev này, không bắt buộc DB local cá nhân. Test reset dùng DB riêng cùng schema; local độc lập là tùy chọn. Broker dev chung, worker/service chạy theo phân công trên máy thành viên hoặc host dev. Production chưa quyết định. Tên *_db là miền dữ liệu logic; cấm truy cập chéo/FK xuyên service. Chưa tạo tài nguyên thực tế. Xem [chi tiết](../infrastructure/PHUONG-AN-SUPABASE.md).

Tên/ngành hàng; thời hạn và giờ mỗi người; phí ship; quyền ADMIN có cần tách không; giới hạn ảnh/số dòng; khoảng polling/retry/cảnh báo; cách triển khai HTTPS/service credential; tiêu chí môi trường demo. Kiểm tra yêu cầu giảng viên trước khi biến Kubernetes hoặc thanh toán thật thành đầu việc.

## Mẫu quyết định mới

**DEC-14 — Tích hợp INV-01 (07/11/2026, PROPOSED cho review liên service):**
Inventory xác minh token qua Identity `GET /api/v1/users/me` và kiểm tra ADMIN/ACTIVE,
không tin header danh tính do client truyền. Catalog lookup dùng service credential
riêng theo [contract nội bộ](../contracts/catalog-internal.openapi.yaml).
Thêm operation type INITIALIZE để đáp ứng Idempotency-Key của API khởi tạo, giữ
7 bảng hiện tại và thêm revision thay CHECK thay vì sửa migration cũ. Chủ Identity,
Catalog và Order cần review phần giao tiếp liên quan; chưa xác nhận tích hợp thật.
Xem [triển khai và kiểm thử INV-01](../development/INV-01.md).

## Quyết định Identity cần review liên service

### DEC-15 — Gateway forward route Identity, hỗ trợ Cookie, Redirect và HTML

- **Ngày:** 21/11/2026
- **Người đề xuất:** Identity
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED
- **Ghi chú hiện thực (11/12/2026):** đã hiện thực ở PR #36 (`apps/api-gateway/src/commerce_gateway/identity.py`) và PR #45 (client của Gateway không dùng chung cookie jar). Trạng thái vẫn PROPOSED: chưa có người duyệt.

#### Bối cảnh và vấn đề

Gateway chưa có `identity_base_url` và chưa có route Identity.

Hàm `forward()` trong `apps/api-gateway/src/commerce_gateway/inventory.py` hiện tại:
- Chỉ chuyển tiếp các header `Authorization`, `Idempotency-Key`, `Content-Type` và `X-Request-Id`.
- Chỉ trả về response body dạng JSON.
- Chỉ cho phép các HTTP status: `{200, 201, 400, 401, 403, 404, 409, 429, 503}`.

Không thể sử dụng nguyên trạng hàm này cho Identity vì luồng đăng nhập cần hỗ trợ Cookie, HTTP 204, Redirect và HTML.

Ngoài ra, Gateway hiện chưa có test.

#### Quyết định

Thêm route Identity vào Gateway, do chủ Identity triển khai.

**Chiều request vào Identity:**
- Chuyển tiếp thêm các header `Cookie`, `Origin`, `Referer`, `User-Agent`.

**Chiều response từ Identity:**
- Chuyển tiếp `Set-Cookie` (có thể có nhiều cookie).
- Chuyển tiếp `Cache-Control`, `Content-Type`, `Referrer-Policy` (trang callback của DEC-18 cần `no-store` và HTML).
- Hỗ trợ HTTP 204.
- Hỗ trợ HTTP 302 kèm header `Location`.
- Hỗ trợ response body dạng HTML.

Gateway không tin tưởng các header danh tính do client gửi lên.

#### Lý do và phương án đã cân nhắc

Browser chỉ nhìn thấy một origin thông qua Next rewrite:

`/api/v1/:path*` → Gateway.

Không tái sử dụng hàm `forward()` hiện tại vì thiếu các khả năng cần thiết cho Identity.

Thay vào đó, tạo router và hàm forward riêng cho Identity để không làm thay đổi hành vi của route Inventory.

#### Hệ quả / công việc phát sinh

Gateway là thành phần dùng chung nên chủ Inventory, Catalog và các service khác cần review thay đổi này.

Các công việc cần thực hiện:
- Bổ sung `identity_base_url` trong `settings.py`, sử dụng cùng validator origin như Catalog và Inventory.
- Khởi tạo HTTP client trong lifespan của `main.py`.
- Tạo router Identity mới.
- Viết test mới cho Gateway.

Không sửa route Inventory.

Gateway không lưu trữ trạng thái đăng nhập.

#### Tài liệu, contract và test cần đổi

- `MO-TA-HE-THONG.md`: cập nhật bảng route.
- `HTTP-API.md`: cập nhật mô tả API.
- Test Gateway:
  - Chuyển tiếp Cookie.
  - Chuyển tiếp User-Agent.
  - Chuyển tiếp Set-Cookie, bao gồm nhiều cookie.
  - Chuyển tiếp Cache-Control, Content-Type, Referrer-Policy.
  - Hỗ trợ HTTP 204.
  - Hỗ trợ HTTP 302 và Location.
  - Hỗ trợ response HTML.
  - Đảm bảo không rò rỉ header danh tính.

---

### DEC-16 — Refresh Cookie: HttpOnly, SameSite=Lax, Path `/api/v1/auth`

- **Ngày:** 21/11/2026
- **Người đề xuất:** Identity
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Refresh Token phải nằm ngoài phạm vi truy cập của JavaScript.

Access Token chỉ được lưu trong bộ nhớ frontend.

Cookie này đi qua Gateway nên ảnh hưởng đến cơ chế chuyển tiếp request/response dùng chung.

#### Quyết định

Refresh Token được lưu trong cookie với cấu hình:

- **Tên cookie:** `refreshToken` (theo `openapi.yaml`).
- **HttpOnly:** `true`.
- **SameSite:** `Lax`.
- **Path:** `/api/v1/auth`.
- **Secure:** Bật khi chạy HTTPS.

#### Lý do và phương án đã cân nhắc

- HttpOnly giúp giảm rủi ro XSS đọc được Refresh Token.
- Path hẹp giúp giảm phạm vi request gửi kèm cookie.
- SameSite=Lax là mức cân bằng cho MVP, kết hợp kiểm tra Origin/Referer (DEC-17). Chưa kiểm chứng việc Strict có chạy được với luồng popup Google (DEC-18).

#### Hệ quả / công việc phát sinh

Gateway phải chuyển tiếp:
- `Cookie` ở chiều request.
- `Set-Cookie` ở chiều response.

Nội dung này phụ thuộc DEC-15.

Các service khác không đọc cookie này.

#### Tài liệu, contract và test cần đổi

- `openapi.yaml`: cập nhật `refreshCookie`.
- `HTTP-API.md`: cập nhật cấu hình cookie.
- Test cookie:
  - Kiểm tra các thuộc tính cookie.
  - Kiểm tra Path.
  - Kiểm tra cookie bị xóa khi logout.

---

### DEC-17 — Endpoint sử dụng Cookie phải kiểm tra Origin/Referer

- **Ngày:** 21/11/2026
- **Người đề xuất:** Identity
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Các endpoint sử dụng cookie có nguy cơ bị tấn công CSRF.

Mục G của `MO-TA-HE-THONG.md` yêu cầu kiểm tra Origin.

#### Quyết định

Các endpoint dựa vào cookie, chẳng hạn:
- `/auth/refresh`
- `/auth/logout`
- `POST /auth/google/link/begin` (đặt cookie `googleLinkTicket` để bắt đầu liên kết Google; xem `HTTP-API.md` mục 5A)

Phải kiểm tra nguồn gốc request theo thứ tự:

1. Kiểm tra header `Origin`.
2. Nếu thiếu `Origin`, sử dụng `Referer`.
3. Đối chiếu với danh sách origin đáng tin cậy.

Danh sách origin đáng tin cậy lấy từ biến cấu hình `AUTH_TRUSTED_ORIGINS` (phân tách dấu phẩy, dạng `scheme://host[:port]`, xem IDN-18). Để trống thì ba endpoint từ chối mọi request; giá trị sai thì Identity không khởi động. `Origin` có mặt nhưng không dùng được (kể cả `null`) không được thay bằng `Referer`; nhiều header `Origin` hoặc `Referer`, hoặc thiếu cả hai, trả 403 `FORBIDDEN`.

Danh sách đã hiện thực gồm đúng ba endpoint trên (`apps/identity-service/src/commerce_identity/api.py:121`, `api.py:144`, `google_api.py:287`), mỗi endpoint có dependency kiểm origin chạy trước khi đọc cookie hoặc chạm database. `POST /auth/register` và `POST /auth/login` không kiểm origin vì không dùng cookie.

Hai endpoint điều hướng `GET /auth/google/start` và `GET /auth/google/callback` không thuộc danh sách này.

#### Lý do và phương án đã cân nhắc

Đây là cơ chế bổ sung cho SameSite=Lax nhằm giảm nguy cơ CSRF.

Trong MVP, chưa cần triển khai CSRF token riêng.

#### Hệ quả / công việc phát sinh

- Cần đặt `AUTH_TRUSTED_ORIGINS` ở mọi môi trường chạy Identity (ví dụ `http://localhost:3100`); nếu không thì ba endpoint luôn trả 403.

#### Tài liệu, contract và test cần đổi

- `HTTP-API.md`: cập nhật yêu cầu kiểm tra Origin/Referer.
- Test:
  - Origin không nằm trong danh sách tin cậy.
  - Thiếu cả Origin và Referer.
  - Referer hợp lệ khi thiếu Origin.
  - `POST /auth/google/link/begin` bị từ chối khi Origin không hợp lệ.

---

### DEC-18 — Đăng nhập Google bằng Popup, Backend Identity điều khiển Callback

- **Ngày:** 21/11/2026
- **Người đề xuất:** Identity
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Backend cần giữ các giá trị `state`, `nonce`, `code_verifier` giữa thời điểm chuyển hướng sang Google và thời điểm callback quay trở lại.

MVP không sử dụng Redis.

Luồng đăng nhập này đi qua Next rewrite và Gateway nên phụ thuộc vào DEC-15.

#### Quyết định

Đăng nhập Google được thực hiện trong popup.

Backend Identity điều khiển cả hai bước:
- Khởi tạo đăng nhập (start).
- Xử lý callback.

Các giá trị `state`, `nonce`, `code_verifier` được lưu trong cookie ngắn hạn, có mã hóa và xác thực tính toàn vẹn.

#### Lý do và phương án đã cân nhắc

Không cần triển khai kho lưu trữ phiên phía server.

Phương án lưu trạng thái phía server được hoãn do cần bổ sung hạ tầng.

#### Hệ quả / công việc phát sinh

Các nội dung dưới đây mới là đề xuất chi tiết, chưa được chốt:

**1. Redirect URI đề xuất**

`http://localhost:3100/api/v1/auth/google/callback`

**2. Cookie lưu trạng thái OAuth**

- Path: `/api/v1/auth/google`.
- TTL: Vài phút.
- SameSite: Lax.
- Nội dung: `state`, `nonce`, `code_verifier`.
- Cần chốt tên cookie, phương thức mã hóa và secret.

**3. Luồng callback**

1. Google redirect về callback của Identity.
2. Identity xác thực callback và xử lý đăng nhập.
3. Identity tạo Refresh Cookie theo DEC-16.
4. Identity trả về một trang HTML nhỏ sử dụng `postMessage` để thông báo kết quả cho cửa sổ mở popup.
5. Frontend kiểm tra origin của message.
6. Frontend gọi `POST /auth/refresh` để lấy Access Token.
7. Access Token không truyền qua URL.

**4. Rủi ro cần kiểm chứng**

COOP có thể làm mất `window.opener`.

Cần kiểm tra và chuẩn bị phương án dự phòng, ví dụ `BroadcastChannel`.

Cần có test cho:
- Popup bị trình duyệt chặn.
- Mất `window.opener`.
- Cookie hết hạn.
- Callback không hợp lệ.

**5. Các nội dung chưa chốt**

- Path endpoint Google start.
- Tên cookie OAuth.
- Phương thức mã hóa và xác thực.
- Secret sử dụng để mã hóa cookie.
- Phương án dự phòng khi không sử dụng được `window.opener`.

#### Tài liệu, contract và test cần đổi

- `openapi.yaml`.
- `HTTP-API.md`.
- `THIET-KE-GIAO-DIEN.md`.
- `KE-HOACH-KIEM-THU.md`.

Phần đi qua Gateway cần review theo DEC-15; chưa xác nhận tích hợp thật (chưa chạy thử popup và cookie qua Gateway).

Xem [quyết định phía Identity (IDN-02)](NHAT-KY-QUYET-DINH-IDENTITY.md).

---

### DEC-19 — Bootstrap ADMIN bằng One-off CLI

- **Ngày:** 21/11/2026
- **Người đề xuất:** Identity
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Hệ thống không cho phép đăng ký tài khoản ADMIN công khai.

Theo `DAC-TA-NGHIEP-VU.md`, tài khoản ADMIN được cấp sẵn.

Tuy nhiên, Inventory, Order và các service khác cần có tài khoản ADMIN để kiểm thử.

#### Quyết định

Tạo tài khoản ADMIN đầu tiên bằng một lệnh CLI chạy một lần (one-off CLI).

Không triển khai API công khai để tạo ADMIN.

#### Lý do và phương án đã cân nhắc

Tránh tạo ra endpoint có thể bị lạm dụng để cấp quyền ADMIN trái phép.

#### Hệ quả / công việc phát sinh

Người kiểm thử các service khác cần biết cách tạo và sử dụng tài khoản ADMIN.

Đã hiện thực trong Identity (chi tiết ở IDN-20):
- Lệnh: `python -m commerce_identity create-admin --email EMAIL --full-name NAME` (`apps/identity-service/src/commerce_identity/admin_cli.py`, đăng ký ở `__main__.py:29-32`). Chạy không kèm lệnh vẫn là chạy service.
- Cách nhập mật khẩu: prompt ẩn hai lần ở terminal thật; không nhận qua tham số, biến môi trường hay pipe; từ chối khi stdin không phải TTY (`admin_cli.py:63-67`, `:81-84`).
- Không idempotent theo nghĩa "chạy lại cho cùng email": email đã có tài khoản, kể cả CUSTOMER, bị từ chối và không bị nâng quyền (`admin_cli.py:92-94`, `auth_service.py:153-157`). Không chặn tạo ADMIN thứ hai (`admin_cli.py:9`).
- Vị trí trong source: `admin_cli.py` và hàm `create_admin_user` trong `auth_service.py:132`, tách khỏi `register_user` để không đường HTTP nào nêu được `role`.
- Hướng dẫn người kiểm thử: `docs/development/HUONG-DAN-CHAY-DU-AN.md:267-273`.

#### Tài liệu, contract và test cần đổi

- Các tài liệu `HUONG-DAN-*.md`.
- `DAC-TA-NGHIEP-VU.md`: xác nhận quy định ADMIN được cấp sẵn.
- Test CLI.
---

### DEC-20 — Giới hạn tần suất của Identity: 429 `RATE_LIMITED` và `Retry-After` qua Gateway

- **Ngày:** 11/12/2026
- **Người đề xuất:** Identity
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

`POST /auth/login`, `POST /auth/register` và `POST /auth/google/link/begin` hiện không giới hạn số lần gọi, nên cho phép đoán mật khẩu. Identity dự định thêm giới hạn tần suất (thiết kế trong IDN-24, **chưa triển khai**: chưa có mã rate limit trong Identity). Phần nhìn thấy từ ngoài Identity gồm mã lỗi, header và cách Gateway và các service gọi `GET /users/me` xử lý 429, nên ghi ở đây.

Contract đã được merge ở PR #31 dạng đề xuất, chưa triển khai: `docs/contracts/HTTP-API.md` mục 5 (dòng RATE_LIMITED) và mục 5B (đoạn "Giới hạn tần suất"), `docs/contracts/openapi.yaml` (ba endpoint).

#### Quyết định

- Chỉ ba endpoint trên có thể trả 429. `GET /users/me` và `GET /users/me/identities` không bao giờ trả 429. `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/google/start`, `GET /auth/google/callback` không có 429 ở giai đoạn đầu; thêm sau này là thay đổi contract riêng.
- Response 429 theo Error envelope: `code` = `RATE_LIMITED`, `message` = `Too many requests`, `details.retryAfterSeconds` (số nguyên >= 1). Kèm header `Retry-After` (số nguyên giây) và `Cache-Control: no-store`.
- `POST /auth/login` chỉ tính các lần trả 401 `AUTH_INVALID`; 403 `FORBIDDEN` không được tính. Giới hạn áp cho mọi email như nhau, kể cả email chưa đăng ký, nên 429 không cho biết email có tồn tại hay không.
- Gateway chuyển tiếp `Retry-After`, nhận status 429 và giữ `code`, `message`, `details` của lỗi JSON. Kênh đáng tin cậy là `details.retryAfterSeconds` trong body; client không được chỉ dựa vào header.
- Ngưỡng, cửa sổ thời gian và cách đếm là cấu hình service-local của Identity (IDN-24), không thuộc contract.

#### Lý do và phương án đã cân nhắc

`/users/me` được Inventory, Catalog, Payment và Order gọi ở mỗi request có Bearer từ cùng một địa chỉ. Order coi mọi mã khác 200 và 401 là 503 `AUTH_UNAVAILABLE` (`apps/order-service/src/commerce_order/clients/identity.py:49-51`), nên một 429 ở `/users/me` sẽ làm cả hệ thống báo không xác minh được người dùng. Header `Retry-After` không đủ làm kênh duy nhất vì một lớp trung gian có thể làm rơi header; `details` nằm trong body, và Gateway giữ `details` của lỗi JSON.

#### Hệ quả / công việc phát sinh

- Gateway: phần chuyển `Retry-After` và status 429 đã có (`apps/api-gateway/src/commerce_gateway/identity.py:29`, `:31`; test `tests/test_gateway_identity.py:202-218`). Test hiện tại chưa kiểm `details.retryAfterSeconds` đi xuyên qua Gateway; code giữ `details` ở `apps/api-gateway/src/commerce_gateway/identity.py:129`.
- Identity: viết mã giới hạn và test (chưa làm).
- Frontend: thêm nhánh 429 vào `describeAuthError` để đọc `details.retryAfterSeconds` (chưa làm).
- Consumer của `/users/me` không cần đổi nếu giữ nguyên quy tắc không bao giờ 429.

#### Tài liệu, contract và test cần đổi

- Khi triển khai: bỏ nhãn "đề xuất" ở `HTTP-API.md` mục 5 và 5B và ở `openapi.yaml`.
- Test: 429 cho ba endpoint; `/users/me` không bao giờ 429; `details.retryAfterSeconds` đi qua Gateway.
---


```text
DEC-xx — Tên
Ngày / người đề xuất / người duyệt:
Trạng thái: PROPOSED / ACCEPTED / SUPERSEDED
Bối cảnh và vấn đề:
Quyết định:
Lý do và phương án đã cân nhắc:
Hệ quả / công việc phát sinh:
Tài liệu, contract và test cần đổi:
Thay thế quyết định nào (nếu có):
```

### DEC-21 — Giá gạch ngang lấy từ lịch sử giá

- **Ngày:** 15/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Trang bán hàng thường hiện giá cũ gạch ngang và phần trăm giảm. Nếu admin tự gõ giá cũ thì có thể ghi một con số bịa ra cho mức giảm trông lớn ("giảm giá ảo"). Đây là quảng cáo gian dối, bị cấm theo quy định về khuyến mại và bảo vệ người tiêu dùng.

#### Quyết định

- Catalog ghi lịch sử mỗi lần đổi giá vào bảng `product_prices`.
- Khi hạ giá, giá gạch ngang là giá thấp nhất trong 30 ngày trước đó, giống cách luật EU định nghĩa giá trước khi giảm. Chỉ hiện khi cao hơn giá mới và sản phẩm có đủ 30 ngày lịch sử. Nhãn hiện tối đa 30 ngày; tăng giá thì mất.
- Không có API nào cho client đặt giá gạch ngang. Database kiểm tra giá gạch ngang luôn lớn hơn giá bán.
- Order, giỏ hàng và thanh toán không đổi: tiền khách trả vẫn là `priceAmount`.

#### Hệ quả

- Dữ liệu demo tạo qua API không có lịch sử 30 ngày, nên không hiện giảm giá. Muốn demo thì phải lùi lịch sử giá bằng SQL trên database dev.
- Thời gian sản phẩm ở trạng thái DRAFT vẫn tính vào lịch sử.
- Chưa có bộ lọc "đang giảm giá".
- Tài liệu: `docs/contracts/HTTP-API.md` (mục Catalog), `docs/contracts/openapi.yaml`. Test: `tests/test_catalog_pricing.py`, web `tests/pricing.test.ts`, `tests/browser/price.spec.ts`.

### DEC-22 — Mã giảm giá thuộc Order, lượt dùng đếm từ đơn

- **Ngày:** 15/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Các shop thật cho khách nhập mã giảm giá khi đặt hàng. Mã có thể hết hạn, có tổng lượt dùng và số lượt mỗi khách. Tiền khách trả do Order tính và chốt, nên phần mã giảm giá phải nằm ở chỗ tính tiền. Hai khách đặt cùng lúc không được cùng lấy lượt cuối, và đơn bị hủy phải trả lại lượt.

#### Quyết định

- Bảng `coupons` nằm trong schema của Order. Không có service mới; Catalog, Inventory và Payment không đổi.
- Mỗi mã giảm theo % (làm tròn xuống, có thể giới hạn mức tối đa) hoặc một số tiền cố định. Mã chỉ trừ vào tiền hàng, không trừ phí giao, và không bao giờ lớn hơn tiền hàng. Mỗi đơn dùng tối đa một mã.
- Quote báo mức giảm; tạo đơn gửi lại mức giảm đã thấy (`expectedDiscountAmount`). Order khóa dòng mã (`SELECT … FOR UPDATE`) trong transaction tạo đơn, kiểm tra lại toàn bộ điều kiện bằng đồng hồ database. Mức giảm đổi thì trả `PRICE_CHANGED`, mã không còn dùng được thì trả `COUPON_*`.
- Không có bộ đếm lượt dùng. Một lượt là một đơn đã ghi mã và chưa CANCELLED hoặc REJECTED. Đơn hủy hoặc bị từ chối tự trả lại lượt, workflow không cần thêm bước nào.
- Đơn lưu `coupon_id`, `coupon_code` và `discount_amount`. Database kiểm tra `total = subtotal − discount + phí` và `0 ≤ discount ≤ subtotal`. Payment và email vẫn dùng `total_amount`.
- Admin tạo, xem và tắt hoặc sửa mã. Không sửa được mã và kiểu giảm; muốn ưu đãi khác thì tạo mã mới.

#### Hệ quả

- Đếm lượt bằng `count(*)` trên `orders` (có index `coupon_id, customer_id`). Với số đơn của đồ án thì đủ nhanh; nếu một mã có rất nhiều đơn thì cần bộ đếm riêng.
- Khóa dòng mã làm các đơn dùng cùng một mã tạo tuần tự. Đơn không dùng mã không bị ảnh hưởng.
- Đơn đang CANCELLING vẫn giữ lượt cho tới khi hủy xong.
- Chưa có: mã chỉ áp dụng cho danh mục hoặc sản phẩm, mã miễn phí ship, mã riêng cho từng khách, nhiều mã trong một đơn.
- Downgrade migration `0007_coupons` thất bại khi đã có đơn được giảm giá.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 2, 3, 5), `docs/contracts/openapi.yaml`, `docs/order/fixtures/http.json`. Test: `tests/order/test_coupons.py`, web `tests/coupons.test.ts`, `tests/browser/coupons.spec.ts`.

### DEC-23 — Sổ địa chỉ thuộc Identity; đơn bắt buộc chọn Tỉnh → Phường/Xã

- **Ngày:** 15/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Trước đây khách gõ địa chỉ tự do, mỗi lần đặt phải gõ lại, và địa chỉ có thể thiếu phường hoặc tỉnh. Từ 1/7/2025, Việt Nam dùng hai cấp đơn vị hành chính (34 tỉnh/thành, 3.321 phường/xã/đặc khu; không còn cấp huyện), nên các shop đang chuyển sang chọn Tỉnh → Phường/Xã.

#### Quyết định

- Danh mục đơn vị là một file JSON (mã GSO, tỉnh 2 chữ số, phường/xã 5 chữ số) lấy từ `provinces.open-api.vn` (API v2). Một bản cho backend (`packages/backend-common/.../data/vn_divisions.json`), một bản giống hệt cho web (`apps/web/public/data/vn-divisions.json`, web tải một lần khi cần). `scripts/update_divisions.py` tải lại, kiểm tra (34 tỉnh, mã không trùng) và ghi cả hai; test kiểm tra hai file giống nhau.
- Đơn mới bắt buộc gửi `provinceCode`, `wardCode`, `streetAddress`. Order kiểm tra phường/xã thuộc tỉnh, rồi chép địa chỉ đầy đủ dạng chữ cùng hai mã vào đơn. Đơn cũ giữ địa chỉ chữ, hai mã là `null`.
- Sổ địa chỉ là bảng `user_addresses` trong schema Identity, vì địa chỉ là dữ liệu cá nhân của tài khoản. Tối đa 10 địa chỉ, đúng một địa chỉ mặc định (unique index một phần). Giới hạn 10 được kiểm khi đang khóa dòng `users`, nên request đồng thời không vượt được.
- Đơn không trỏ tới địa chỉ trong sổ. Sửa hoặc xóa địa chỉ không đổi đơn đã đặt.
- Chỉ chủ tài khoản xem và sửa sổ của mình (địa chỉ người khác trả 404). Admin không có route xem sổ; admin chỉ thấy địa chỉ đã chép vào đơn.
- Checkout điền sẵn địa chỉ mặc định, cho chọn địa chỉ khác trong sổ hoặc nhập địa chỉ mới và tùy chọn lưu lại. Lưu vào sổ thất bại không chặn việc đặt hàng.

#### Hệ quả

- Khi danh mục thay đổi (sáp nhập, đổi tên), chạy lại script. Địa chỉ trong sổ có mã không còn trong danh mục được trả với `current: false`; web yêu cầu sửa trước khi dùng. Đơn đã đặt không bị ảnh hưởng vì đã chép địa chỉ chữ.
- Danh mục nguồn ghi 9 đơn vị là "thành phố trung ương", trong đó có Quảng Ninh, Bắc Ninh và Đồng Nai; nhóm cần đối chiếu với Nghị quyết của Quốc hội trước khi dùng thông tin này. Web và đơn chỉ dùng tên, không dùng loại.
- Mã tỉnh trên đơn được dùng để tính phí theo vùng (DEC-24).
- Chưa có: kiểm tra số nhà/tên đường có thật, bản đồ, địa chỉ quốc tế.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 2, 3, 5, 5D), `docs/contracts/openapi.yaml`. Test: `tests/test_identity_addresses.py`, `tests/order/test_schemas.py`, web `tests/addresses.test.ts`, `tests/browser/address-book.spec.ts`.

### DEC-24 — Phí ship theo ba vùng, miễn phí từ một mức tiền hàng

- **Ngày:** 15/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED (thay phần "phí ship cố định" của DEC-05)

#### Bối cảnh và vấn đề

Trước đây mọi đơn có cùng một phí ship. Các shop thật tính phí theo nơi nhận (giao trong tỉnh rẻ hơn giao ra miền khác) và miễn phí cho đơn từ một mức tiền. Đơn đã có mã tỉnh từ DEC-23.

#### Quyết định

- Ba vùng so với tỉnh của cửa hàng (`SHIPPING_ORIGIN_PROVINCE`, mặc định `79`): cùng tỉnh, cùng miền, khác miền. 34 tỉnh/thành được chia thành miền Bắc (15), Trung (11), Nam (8) trong `commerce_order/domain/shipping.py`; test kiểm tra đủ 34 tỉnh của danh mục.
- Mỗi vùng một mức phí cấu hình bằng env. Mức không đặt thì lấy `SHIPPING_FEE_AMOUNT`, nên cấu hình cũ vẫn chạy với phí phẳng như trước. Không có phí nào thì quote trả 503 như trước.
- Tiền hàng trước mã giảm giá từ `FREE_SHIPPING_MIN_SUBTOTAL` thì phí là 0. Mã giảm giá không làm đổi phí, nên phần mã (DEC-22) không cần sửa.
- Quote nhận `provinceCode` (không bắt buộc). Chưa có tỉnh thì báo mức cao nhất, `shippingZone: null`, nên khách chọn tỉnh không bao giờ thấy phí tăng. Tạo đơn tính phí theo tỉnh của người nhận; phí khách đã thấy khác thì trả `PRICE_CHANGED` như với giá.
- Web gửi tỉnh đang chọn khi xem giá, tự xem giá lại khi đổi tỉnh, ghi vùng cạnh phí ("nội tỉnh", "cùng miền", "khác miền") và cho biết còn thiếu bao nhiêu để được miễn phí.

#### Hệ quả

- Không cần migration: đơn đã lưu `shipping_fee_amount`. Vùng của đơn suy ra được từ `shipping_province_code`.
- Đổi phí chỉ cần đổi env và khởi động lại Order. Đơn đang xem giá sẽ gặp `PRICE_CHANGED` một lần.
- Chưa có: phí theo cân nặng hoặc kích thước, phí theo phường/xã, admin sửa phí trên giao diện, phí thật từ GHN/GHTK (đợt 2).
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 2), `docs/contracts/openapi.yaml`, `apps/order-service/.env.example`. Test: `tests/order/test_shipping.py`, web `tests/orders.test.ts`, `tests/browser/shipping.spec.ts`.

### DEC-25 — Đánh giá sản phẩm thuộc Order, chỉ người đã nhận hàng

- **Ngày:** 15/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Khách cần điểm sao và nhận xét để chọn hàng. Đánh giá của người chưa mua dễ bị dùng để quảng cáo hoặc chê bừa, nên chỉ người đã nhận hàng mới được viết. Biết ai đã nhận hàng là việc của Order; Catalog không biết đơn hàng.

#### Quyết định

- Bảng `product_reviews` nằm trong schema của Order (migration `0009_product_reviews`). Order đã có đơn và dòng đơn nên kiểm tra quyền viết không cần gọi service khác và không có khóa ngoại xuyên service.
- Được viết khi khách có ít nhất một đơn `COMPLETED` chứa sản phẩm đó. Đơn đang giao, bị hủy hay bị từ chối đều không tính. Không đủ điều kiện thì trả 403 `REVIEW_NOT_ALLOWED`.
- Mỗi khách một đánh giá cho mỗi sản phẩm (UNIQUE `product_id, customer_id`). Viết lại là sửa (PUT, upsert trong một câu lệnh nên hai request cùng lúc không tạo hai dòng). Khách xóa được đánh giá của mình.
- Gồm số sao 1–5 và nhận xét không bắt buộc, tối đa 1.000 ký tự. Nhận xét chỉ có khoảng trắng coi như không có.
- Tên người viết được chép lúc viết từ `fullName` của Identity (có trong token đã xác minh) và rút gọn, ví dụ "Tô Huy Thông" thành "T. H. Thông", để không lộ họ tên đầy đủ. Không có tên thì web ghi "Khách hàng". Không trả `customerId` ra trang công khai.
- Tên sản phẩm được chép từ dòng đơn `COMPLETED` mới nhất, để trang admin hiện tên mà không cần gọi Catalog.
- Admin ẩn hoặc hiện lại một đánh giá, không sửa nội dung và không xóa. Đánh giá ẩn không có trong danh sách, không tính vào số lượng và điểm trung bình; người viết vẫn thấy nó cùng dòng báo đã bị ẩn. Viết lại không tự bỏ ẩn.
- Điểm trung bình tính lúc đọc từ các đánh giá đang hiện, làm tròn 1 chữ số thập phân (nửa lên), trả dạng chuỗi. Thẻ sản phẩm lấy điểm của tối đa 100 sản phẩm trong một request.
- Đọc là công khai, Order trả `Cache-Control: public, max-age=60`; Gateway chỉ giữ header này cho route công khai trả 200. Web luôn gọi `no-store` nên người viết thấy ngay đánh giá của mình.

#### Hệ quả

- Cần chạy migration Order `0009` trên mọi database dùng chung (Supabase dev) trước khi chạy bản này.
- Đơn chuyển về `COMPLETED` là đủ, không cần event mới. Đơn đã hoàn thành rồi bị hoàn tiền hay đổi trả (chưa có trong hệ thống) vẫn giữ đánh giá.
- Tính điểm lúc đọc dùng index `(product_id, created_at)`; với số đánh giá của đồ án là đủ nhanh. Nhiều dữ liệu hơn thì chuyển sang bảng tổng hợp cập nhật khi ghi.
- Chưa có: ảnh trong đánh giá, trả lời của cửa hàng, bình chọn "hữu ích", lọc theo số sao, báo cáo đánh giá xấu, đánh giá theo từng đơn.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5, 5E), `docs/contracts/openapi.yaml`. Test: `tests/order/test_reviews.py`, web `tests/reviews.test.ts`, `tests/browser/reviews.spec.ts`.

### DEC-26 — SEO: trang sản phẩm theo slug, dựng ở server

- **Ngày:** 15/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Trang sản phẩm có địa chỉ `/products/{uuid}` và chỉ tải dữ liệu ở trình duyệt. Công cụ tìm kiếm và trang chia sẻ link (Zalo, Facebook) nhận một trang chưa có tên, giá hay mô tả. Không có sitemap, không có thẻ mô tả riêng cho từng sản phẩm.

#### Quyết định

- Địa chỉ sản phẩm là `/products/{slug}` (slug admin đặt, đã duy nhất). Catalog thêm `GET /products/by-slug/{slug}`: tìm theo slug hiện tại, không có thì theo slug sản phẩm từng có.
- Admin đổi slug thì Catalog lưu slug cũ vào bảng `product_slugs` (migration Catalog `0005_product_slugs`). Một slug cũ dẫn tới sản phẩm rời nó gần nhất; sản phẩm đang giữ slug luôn được ưu tiên.
- Next.js đọc sản phẩm ở server qua `GATEWAY_URL` để trả HTML có sẵn nội dung, kèm `title`, `description`, link canonical, Open Graph và dữ liệu schema.org `Product` (giá, còn hàng, điểm sao khi có đánh giá). Link cũ theo id hoặc theo slug cũ được chuyển 308 sang địa chỉ hiện tại. Slug không có trả 404 thật, kèm `noindex`.
- Gateway không trả lời trong 3 giây thì trang vẫn hiện như trước: trình duyệt tự tải sản phẩm và đổi địa chỉ trên thanh URL sang slug (không tải lại trang). Như vậy SEO không làm trang hỏng khi gateway chậm.
- `sitemap.xml` liệt kê trang chủ, danh sách và mọi sản phẩm đang bán (đọc lúc được hỏi, tối đa 5.000 sản phẩm). `robots.txt` chặn khu admin, tài khoản, đặt hàng, đơn hàng, đăng nhập và `/api/`.
- Địa chỉ công khai của shop lấy từ `SITE_URL` (chỉ origin). Không đặt thì dùng `http://localhost:3100`.

#### Hệ quả

- Cần chạy migration Catalog `0005` trên database dùng chung. Image web giữ `GATEWAY_URL` lúc chạy; đặt `SITE_URL` đúng tên miền khi đưa lên mạng.
- Mỗi lần mở trang sản phẩm, server gọi thêm Catalog và Order (điểm sao). Hai lời gọi này không cache, vì trang đã render theo từng request (ngôn ngữ lấy từ cookie).
- Chưa có: trang danh mục có địa chỉ riêng, slug cho danh mục, `hreflang` cho bản tiếng Anh (hai ngôn ngữ dùng chung địa chỉ), sitemap chia nhiều file khi quá 5.000 sản phẩm.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3), `docs/contracts/openapi.yaml`, `apps/web/.env.example`. Test: `tests/test_catalog_slugs.py`, `tests/test_gateway.py`, web `tests/seo.test.ts`, `tests/browser/seo.spec.ts` (Next.js đọc từ gateway giả `tests/browser/seo-gateway.mjs`).

### DEC-27 — Báo cáo doanh thu từ đơn COMPLETED, theo ngày hoàn thành giờ Việt Nam

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 1)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Admin chỉ thấy số đơn theo trạng thái, không biết cửa hàng bán được bao nhiêu tiền trong một ngày, một tháng, và mặt hàng nào bán chạy. Cần chọn đơn nào được tính và tính vào ngày nào.

#### Quyết định

- Chỉ tính đơn `COMPLETED`: đã giao và (với COD) đã thu tiền. Đơn đang xử lý, đang giao, đã hủy, bị từ chối không phải doanh thu. Đơn được tính vào ngày `completed_at`, theo giờ Việt Nam (UTC+7, không có giờ mùa hè), không theo ngày đặt.
- **Doanh thu** là tổng `total_amount` (tiền hàng − giảm giá + phí giao), tức số tiền khách đã trả. Báo cáo ghi kèm tiền hàng, giảm giá và phí giao để đối chiếu. Trung bình mỗi đơn làm tròn xuống đồng.
- **Sản phẩm bán chạy:** 10 sản phẩm có số lượng bán lớn nhất (bằng nhau thì xét tiền hàng), kèm tiền hàng `line_total_amount` trước giảm giá. Giảm giá của đơn không chia xuống từng dòng nên không trừ ở đây. Tên và mã hàng lấy từ đơn hoàn thành gần nhất.
- `GET /admin/reports/revenue?from&to&groupBy=DAY|MONTH` của Order, chỉ ADMIN. Ngày hoặc tháng không có đơn vẫn có trong `series` với giá trị 0. Tối đa 366 ngày khi xem theo ngày, 36 tháng khi xem theo tháng, ngày từ năm 2000 đến 2100. Mọi con số được đọc trong cùng một snapshot (REPEATABLE READ) nên tổng, biểu đồ và bảng khớp nhau.
- Web: trang `/admin/reports` với chọn nhanh 7 ngày, 30 ngày, tháng này, 12 tháng, hoặc tự chọn khoảng; ô tổng, biểu đồ cột (tooltip khi rê chuột hoặc dùng bàn phím, có bảng số liệu) và bảng bán chạy.

#### Hệ quả

- Không có bảng hay migration mới: tính lúc đọc từ `orders` và `order_items`. Với lượng đơn của đồ án là đủ nhanh. Nhiều đơn hơn thì cần index `(status, completed_at)` hoặc bảng tổng hợp theo ngày.
- Đơn chuyển sang `COMPLETED` hôm nay cho một đơn đặt từ tuần trước làm tăng doanh thu hôm nay; xem lại báo cáo cũ sau khi có đơn mới hoàn thành có thể cho số khác.
- Chưa có: so sánh với kỳ trước, xuất Excel/CSV, doanh thu theo danh mục, lợi nhuận (chưa có giá vốn), hoàn tiền sau khi hoàn thành.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5F), `docs/contracts/openapi.yaml`. Test: `tests/order/test_reports.py`, web `tests/reports.test.ts`, `tests/browser/reports.spec.ts`.

### DEC-28 — Trang chủ: cờ nổi bật ở Catalog, bán chạy công khai chỉ là danh sách id, đã xem lưu ở trình duyệt

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Trang chủ chỉ có các kệ theo danh mục. Một cửa hàng thật có banner khuyến mãi, hàng nổi bật do cửa hàng chọn, hàng bán chạy và hàng khách vừa xem. Cần chọn dữ liệu nào nằm ở service nào và khách được thấy đến đâu.

#### Quyết định

- **Nổi bật:** cột `products.is_featured` (mặc định `false`) của Catalog. Admin bật/tắt ở form sản phẩm. API công khai và admin lọc bằng `featured=true|false`. Trang chủ lấy tối đa 8 sản phẩm nổi bật đang bán, mới nhất trước.
- **Bán chạy:** `GET /best-sellers?limit=1..12` (mặc định 8) của Order, không cần đăng nhập, trả `{days: 30, productIds}`. Xếp theo tổng số lượng trong đơn `COMPLETED` có `completed_at` trong 30 ngày qua; bằng nhau thì xét số đơn, rồi id. Không trả số lượng, tên hay tiền: số bán của cửa hàng chỉ admin xem (DEC-27). Web lấy chi tiết từng id ở Catalog và bỏ sản phẩm không còn bán. `Cache-Control: public, max-age=300`.
- **Đã xem gần đây:** chỉ lưu trong `localStorage` của trình duyệt (khóa `commerce.recent.v1`), tối đa 8 id, mới nhất trước. Không gửi về server, không gắn với tài khoản. Dữ liệu hỏng hay bị chặn thì coi như chưa xem gì.
- **Banner:** ba khuyến mãi cố định trong mã web (giao COD, bàn phím, mã giảm giá), tự chuyển mỗi 6 giây. Dừng khi rê chuột hay đặt focus vào banner; có nút tạm dừng; không tự chuyển khi người dùng chọn giảm chuyển động.
- Kệ nào không có sản phẩm, hoặc nguồn lỗi, thì không hiện; trang chủ vẫn hiện các kệ theo danh mục.

#### Hệ quả

- Catalog có migration `0006_featured_products` (thêm cột, không đổi dữ liệu cũ). Order không thêm bảng.
- Kệ bán chạy cần N+1 lượt gọi chi tiết sản phẩm (tối đa 4 trên trang chủ). Đủ với đồ án; nhiều hơn thì cần API lấy nhiều sản phẩm một lần.
- Đã xem không theo khách qua máy khác. Banner chưa quản lý được từ admin; muốn đổi nội dung phải sửa mã.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5G), `docs/contracts/openapi.yaml`. Test: `tests/test_catalog_featured.py`, `tests/order/test_reports.py`, web `tests/home.test.ts`, `tests/browser/home.spec.ts`.

### DEC-29 — Lọc theo thông số: khớp đúng giá trị, giá trị lọc tính từ thông số đang có

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Thông số sản phẩm đã có dạng tên/giá trị tự do (`products.specifications`, jsonb) và hiện thành bảng ở trang chi tiết, nhưng khách không lọc được theo hãng, kiểu kết nối, DPI. Giá trị nhập tay không thống nhất: "USB-C / BT / 2.4GHz", "AA, 18 tháng", "31,5 inch". Cần chọn cách lọc mà không phải dựng lại mô hình thuộc tính.

#### Quyết định

- Không thêm bảng thuộc tính: lọc thẳng trên jsonb. "Hãng" là một thông số như các thông số khác.
- `GET /products?spec=Key:Value`, lặp tối đa 10 lần, tách ở dấu `:` đầu tiên, bỏ khoảng trắng hai đầu. Nhiều giá trị của cùng một tên là "hoặc"; các tên khác nhau là "và". Giá trị sản phẩm (bỏ khoảng trắng hai đầu) phải bằng đúng giá trị hỏi, phân biệt hoa thường. Không tách giá trị theo dấu phẩy hay `/`, vì dấu phẩy còn là dấu thập phân ("31,5 inch") và một phần của mô tả ("AA, 18 tháng").
- `GET /products/facets?q&categoryId&minPrice&maxPrice` trả các tên thông số cùng giá trị và số sản phẩm đang bán có giá trị đó, trong phạm vi các bộ lọc kia (không tính bộ lọc thông số đang chọn). Chỉ giữ tên có 2–20 giá trị khác nhau và không chứa `:`; tối đa 8 tên, tên có nhiều sản phẩm nhất trước; giá trị nhiều sản phẩm trước.
- Web: cột "Lọc theo thông số" bên trái danh sách (màn hình hẹp gập lại dưới một nút), mỗi tên một nhóm ô chọn, hiện 6 giá trị đầu và "Xem thêm". Lựa chọn nằm trên địa chỉ trang (`spec=` lặp lại), hiện thành nhãn có nút bỏ; "Xóa bộ lọc" bỏ hết. Form sản phẩm của admin gợi ý các tên thường dùng (Hãng, Kết nối, DPI, Switch, Layout, Dung lượng, Pin, Bảo hành).

#### Hệ quả

- Số đếm cạnh mỗi giá trị không đổi khi chọn thêm thông số khác; khách có thể chọn ra danh sách rỗng. Đổi lấy truy vấn đơn giản; lọc kiểu "đếm theo lựa chọn hiện tại" để sau.
- Lọc đúng chuỗi nên chất lượng lọc phụ thuộc admin nhập thống nhất. Không có index trên jsonb: với vài trăm sản phẩm là đủ; nhiều hơn thì cần index GIN hoặc bảng thuộc tính.
- Gateway chuyển tiếp mọi giá trị của tham số lặp lại sang Catalog (trước đây chỉ giữ giá trị cuối).
- Không có migration. Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5H), `docs/contracts/openapi.yaml`. Test: `tests/test_catalog_specs.py`, web `tests/specs.test.ts`, `tests/browser/spec-filters.spec.ts`.

### DEC-30 — Sản phẩm tương tự ở Catalog; mua kèm ở Order, chỉ khi ít nhất 2 đơn có cả hai

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Trang chi tiết sản phẩm kết thúc ở bảng thông số và đánh giá, khách không được gợi ý mặt hàng khác. Cần hai kệ: hàng tương tự (để so sánh) và hàng hay được mua kèm (để mua thêm). Hai loại dữ liệu nằm ở hai service khác nhau, và dữ liệu mua hàng là của khách.

#### Quyết định

- **Tương tự (Catalog):** `GET /products/{id}/related?limit=1..8` (mặc định 4). Sản phẩm ACTIVE khác cùng danh mục, xếp theo số thông số trùng cả tên lẫn giá trị (bỏ khoảng trắng hai đầu), rồi giá gần nhất, rồi mới nhất. Sản phẩm gốc không có hoặc không bán thì 404. Kèm tình trạng hàng như danh sách.
- **Mua kèm (Order):** `GET /products/{id}/bought-together?limit=1..8` (mặc định 4), công khai, trả `{days: 180, productIds}`. Đếm các đơn `COMPLETED` hoàn thành trong 180 ngày qua có cả hai sản phẩm; chỉ giữ sản phẩm có từ **2 đơn** trở lên, để không ai suy ra được giỏ hàng của một khách. Xếp theo số đơn, rồi tổng số lượng, rồi id. Không trả số đơn hay số lượng. `Cache-Control: public, max-age=300`. Sản phẩm không có đơn nào trả danh sách rỗng (Order không hỏi Catalog).
- **Web:** dưới phần mô tả và thông số, kệ "Thường được mua cùng" rồi "Sản phẩm tương tự", mỗi kệ tối đa 4 sản phẩm. Sản phẩm đã có ở kệ mua kèm không lặp lại ở kệ tương tự; sản phẩm không còn bán bị bỏ. Kệ trống hoặc lỗi thì ẩn. Kệ dùng chung component với trang chủ.

#### Hệ quả

- Không có bảng hay migration; tính lúc đọc. Truy vấn mua kèm tự nối `order_items` với chính nó theo đơn, đủ nhanh với lượng đơn của đồ án; nhiều đơn hơn thì cần bảng đếm cặp sản phẩm cập nhật khi đơn hoàn thành.
- Cửa hàng mới chưa đủ đơn thì kệ mua kèm không hiện. Ngưỡng 2 đơn là tối thiểu; cửa hàng lớn nên nâng lên.
- Chưa có: "mua kèm giảm giá" (combo), thêm cả nhóm vào giỏ một lần, gợi ý theo lịch sử từng khách.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5I), `docs/contracts/openapi.yaml`. Test: `tests/test_catalog_related.py`, `tests/order/test_reports.py`, web `tests/related.test.ts`, `tests/browser/related.spec.ts`.

### DEC-31 — Hỏi đáp sản phẩm ở Order, chỉ hiện khi cửa hàng đã trả lời

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Khách muốn hỏi trước khi mua (có dùng được với Mac không, có kèm pin không). Đánh giá (DEC-25) chỉ dành cho người đã nhận hàng, nên cần một chỗ khác để hỏi. Một ô hỏi công khai dễ bị spam hoặc viết bậy, và cửa hàng chưa có người kiểm duyệt trước.

#### Quyết định

- Đặt ở Order, cạnh đánh giá: dùng chung cách xác thực khách/admin, tên rút gọn người viết ("T. H. Thông") và trang admin. Bảng `product_questions` (migration Order `0010_product_questions`).
- Chỉ CUSTOMER đã đăng nhập được hỏi (`POST /products/{id}/questions/mine`, 1–500 ký tự sau khi bỏ khoảng trắng hai đầu). Order hỏi Catalog (`/internal/products/batch`) để chắc sản phẩm đang bán và chép tên sản phẩm cho trang admin; không bán thì 404, Catalog lỗi thì 503.
- Mỗi khách có tối đa **3 câu chưa trả lời** cho một sản phẩm (409 `QUESTION_LIMIT`); đếm trong một transaction có khóa theo khách để hai lần gửi cùng lúc không vượt.
- Câu hỏi **chỉ hiện công khai khi đã được trả lời và không bị ẩn** (`GET /products/{id}/questions`, trả lời mới nhất trước, cache công khai 60 giây). Người hỏi luôn thấy câu của mình kèm trạng thái chờ hoặc đã ẩn (`GET .../questions/mine`).
- Admin: `GET /admin/questions?state=PENDING|ANSWERED|HIDDEN` (chờ trả lời: cũ nhất trước), `PUT /admin/questions/{id}/answer` (trả lời hoặc sửa, 1–2.000 ký tự), `PATCH /admin/questions/{id}` `{isHidden}`. Trang `/admin/questions` trong khu admin.

#### Hệ quả

- Câu hỏi không được trả lời thì không ai khác thấy; cửa hàng cần vào trang Hỏi đáp thường xuyên. Chưa có email báo cho khách khi có câu trả lời, chưa có đếm "chờ trả lời" ở trang tổng quan.
- Khách không trả lời giúp nhau được, không sửa hay xóa được câu đã gửi (admin ẩn được).
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5, 5J), `docs/contracts/openapi.yaml`, `docs/design/MO-TA-HE-THONG.md` (F.16C). Test: `tests/order/test_questions.py`, web `tests/questions.test.ts`, `tests/browser/questions.spec.ts`.

### DEC-32 — Tra cứu đơn không cần đăng nhập bằng mã đơn và số điện thoại

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Khách thường quên mật khẩu, hoặc người nhận hàng không phải chủ tài khoản, nhưng vẫn muốn biết đơn đang ở đâu. Trước đây chỉ xem được đơn sau khi đăng nhập. Mở tra cứu cho người không đăng nhập thì phải tránh hai rủi ro: đoán mã đơn để xem đơn người khác, và lộ thông tin riêng (địa chỉ, số điện thoại).

#### Quyết định

- Trang `/track` (liên kết ở trang chủ và chân trang) gọi `POST /order-lookup` của Order qua Gateway, không cần token. Phải khớp **cả** mã đơn (32 ký tự hex từ UUID ngẫu nhiên, có trong email xác nhận) **và** số điện thoại nhận hàng. Chuẩn hóa: mã không phân biệt hoa thường, bỏ khoảng trắng, `-`, `#`; số điện thoại chỉ so chữ số, `+84` coi như `0`.
- Sai mã hay sai số đều trả cùng một 404, cùng message.
- Đếm số lần sai **theo mã đơn** (khóa là SHA-256 của mã đã chuẩn hóa): 5 lần sai trong 15 phút thì mã đó bị từ chối 429 `RATE_LIMITED` đến hết cửa sổ, kể cả khi số điện thoại đúng. Như vậy người biết mã không thể thử lần lượt từng số điện thoại. Bộ đếm trong bộ nhớ tiến trình, giữ tối đa 10.000 mã gần nhất.
- Kết quả chỉ có thông tin không riêng tư: trạng thái, lịch sử trạng thái (không lý do), sản phẩm, tiền, phương thức thanh toán, tên người nhận rút gọn. Không trả địa chỉ, số điện thoại, ghi chú, id. Không cache (`no-store`). Không có thao tác nào (hủy, thanh toán lại): muốn thao tác thì đăng nhập.

#### Hệ quả

- Ai có email xác nhận và biết số điện thoại thì xem được trạng thái đơn; đó là chủ ý.
- Bộ đếm không dùng chung giữa nhiều bản Order và mất khi khởi động lại; với một bản Order như hiện nay là đủ. Không đếm theo IP: sau proxy và mạng di động nhiều khách dùng chung một IP, còn kẻ dò thì đổi IP dễ dàng.
- Khóa một mã 15 phút có thể làm phiền chủ đơn nếu người khác cố tình thử sai mã của họ; chủ đơn vẫn đăng nhập để xem được.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5K), `docs/contracts/openapi.yaml`. Test: `tests/order/test_lookup.py`, web `tests/track.test.ts`, `tests/browser/track.spec.ts`.

### DEC-33 — Xác minh email trước khi đặt đơn

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Đăng ký chỉ cần một email đúng dạng, nên ai cũng đăng ký được bằng email của người khác, hoặc gõ nhầm email của mình. Email xác nhận đơn và thông báo trạng thái khi đó đi tới người lạ, còn cửa hàng nhận đơn COD của người không liên lạc được qua email.

#### Quyết định

- Thêm `users.email_verified_at` và bảng `email_verification_tokens` (migration Identity `0006`). Link xác minh giống link đặt lại mật khẩu: 256 bit ngẫu nhiên, chỉ lưu SHA-256, nằm sau `#` của `/verify-email`, chỉ link mới nhất dùng được, hết hạn sau 24 giờ (`VERIFY_LINK_TTL_HOURS`). Identity tự gửi qua SMTP sau khi trả response, không qua notification-service (service đó lưu nội dung email).
- `User` có `emailVerified`. Order đọc nó từ `GET /users/me` ở mỗi request như role, status và chỉ chặn **`POST /orders`** của CUSTOMER (403 `EMAIL_NOT_VERIFIED`). Xem hàng, giỏ, báo giá, đánh giá, hỏi đáp không bị chặn, để khách không bị cản trước khi tới bước đặt hàng. Order coi một câu trả lời của Identity thiếu `emailVerified` là không hợp lệ (503), không tự cho là đã xác minh.
- Cũng tính là đã xác minh: đăng ký bằng Google và liên kết Google cùng email (Google đã xác minh `email_verified`), đặt lại mật khẩu thành công (link đã tới hộp thư), tài khoản do `create-admin` tạo, và ADMIN xác nhận hộ qua `POST /admin/users/email-verification` khi khách liên hệ cửa hàng.
- Tài khoản có từ trước được đánh dấu đã xác minh khi chạy migration: chúng được tạo khi chưa có quy tắc này.
- Gửi lại link (`POST /users/me/email-verification`) dùng chung bộ đếm theo email với quên mật khẩu (mặc định 3 email mỗi giờ).
- Không gửi tới tên miền dành riêng cho ví dụ, kiểm thử (RFC 2606, RFC 6761): không hộp thư nào ở đó nhận được, thư chỉ bị trả về hộp thư của cửa hàng. Tài khoản đó vẫn chưa xác minh. Script `seed_demo.py` dùng route ADMIN để xác minh hộ khách demo `@example.com`.

#### Hệ quả

- Khách mới phải mở email trước đơn đầu tiên; quên thì trang Đặt hàng nhắc và có nút gửi lại.
- Không có cách đổi email; khách gõ nhầm email phải đăng ký lại bằng email đúng.
- Sau khi xác minh ở một tab, tab khác cập nhật khi tải lại trang hoặc khi refresh token; Order luôn đọc trạng thái mới nhất nên không có đơn lọt.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5, 5B), `docs/contracts/openapi.yaml`, `docs/design/MO-TA-HE-THONG.md` (F.2, F.3A2). Test: `tests/test_identity_email_verification.py`, `tests/order/test_identity_verifier.py`, web `tests/email-verification.test.ts`, `tests/browser/email-verification.spec.ts`, AB6 trong `tests/browser/address-book.spec.ts`.

### DEC-34 — Nút chat Zalo / Messenger là link thường, không nhúng widget

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Khách Việt Nam quen hỏi shop qua Zalo hoặc Messenger. Có hai cách: nhúng widget chat (script của Zalo hoặc Facebook chạy trên trang) hoặc chỉ đặt link mở cuộc trò chuyện. Plugin chat của Facebook trên website đã ngừng hoạt động từ năm 2024; widget của Zalo cần tài khoản Official Account và tải script bên ngoài.

#### Quyết định

- Nút nổi "Chat với cửa hàng" ở mọi trang khu bán hàng (không ở khu admin), mở menu hai link: `https://zalo.me/<ZALO_CHAT>` và `https://m.me/<MESSENGER_PAGE>`, mở tab mới với `rel="noopener noreferrer"`.
- Cấu hình bằng biến môi trường của server web `ZALO_CHAT` (chỉ chữ số, 9–20) và `MESSENGER_PAGE` (chữ, số, dấu chấm, 5–50), đọc ở mỗi request. Giá trị sai dạng bị bỏ qua để lỗi gõ không thành link tới nơi khác. Thiếu cả hai thì không có nút.
- Không tải script nào của Zalo hay Facebook: không cookie bên thứ ba, không gửi hành vi của khách cho bên ngoài khi chưa bấm, Content-Security-Policy không đổi.

#### Hệ quả

- Khách phải có Zalo hoặc Messenger (ứng dụng hoặc web); cuộc trò chuyện diễn ra ngoài website, cửa hàng không lưu lịch sử chat.
- Không biết khách đang xem sản phẩm nào khi bấm chat; có thể thêm nội dung mẫu sau.
- Tài liệu: `docs/development/HUONG-DAN-CHAY-DU-AN.md`, `docs/product/MO-TA-WEBSITE.md` (mục 6). Test: web `tests/chat.test.ts`, `tests/browser/chat.spec.ts`.

### DEC-35 — Trang chính sách trong web, đồng ý xử lý dữ liệu lưu ở Identity theo phiên bản

- **Ngày:** 16/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609 (kế hoạch nâng cấp, đợt 2)
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Website thu thập họ tên, email, số điện thoại và địa chỉ nhưng chưa có trang chính sách nào và chưa xin đồng ý. Nghị định 13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân yêu cầu thông báo việc xử lý và có sự đồng ý rõ ràng, tự nguyện, có thể chứng minh được.

#### Quyết định

- Bốn trang `/policies/terms|privacy|returns|shipping` và trang tổng `/policies`, dựng ở server, có trong sitemap, dẫn từ chân trang. Nội dung viết bằng hai ngôn ngữ trong `apps/web/src/i18n/messages/policies.ts`, mô tả đúng những gì hệ thống làm (giữ hàng khi đặt, COD và payOS, hủy khi chờ xác nhận, phí theo ba vùng, dữ liệu nào được lưu, chia sẻ với ai).
- `POLICY_VERSION` là ngày của bản chính sách. Đăng ký bắt buộc gửi `acceptedPolicyVersion` (ô đồng ý không đánh dấu sẵn); Identity lưu `privacy_consent_at` và `privacy_policy_version` (migration `0007`). Đây là bằng chứng đồng ý.
- Tài khoản chưa có đồng ý (có từ trước, hoặc tạo bằng Google vì luồng Google không đi qua form) thấy lời mời ở trang Tài khoản, gọi `POST /users/me/privacy-consent`. Việc mua hàng không bị chặn: đơn hàng vẫn cần dữ liệu để thực hiện hợp đồng mua bán, và chặn khách cũ là thay đổi lớn hơn mức cần.
- Trang Đặt hàng có dòng dẫn tới các chính sách.

#### Hệ quả

- Đổi nội dung chính sách theo nghĩa thì phải đổi `POLICY_VERSION`; khách đã đồng ý bản cũ chưa được hỏi lại tự động (`privacyPolicyVersion` cũ vẫn khác null). Hỏi lại khi phiên bản đổi là việc sau.
- Chưa có trang tự phục vụ để xem, tải về, xóa dữ liệu hay rút lại đồng ý; chính sách hướng dẫn gửi yêu cầu cho cửa hàng, xử lý thủ công.
- **Nội dung cần chủ cửa hàng duyệt trước khi đưa lên mạng:** thời hạn đổi trả (7 ngày, báo lỗi vận chuyển trong 48 giờ), thời gian giao dự kiến, thời hạn hoàn tiền và cách liên hệ là bản nháp hợp lý, không phải cam kết đã có. Đây không phải tư vấn pháp lý.
- Tài liệu: `docs/contracts/HTTP-API.md` (mục 3, 5B), `docs/contracts/openapi.yaml`, `docs/design/MO-TA-HE-THONG.md` (F.2), `docs/product/MO-TA-WEBSITE.md` (mục 6). Test: `tests/test_identity_privacy_consent.py`, web `tests/policies.test.ts`, `tests/browser/policies.spec.ts`, A2b trong `tests/browser/auth-forms.spec.ts`.

### DEC-36 — Giao diện cửa hàng theo bố cục siêu thị điện tử, thương hiệu riêng

- **Ngày:** 17/12/2026
- **Người đề xuất:** Claude theo yêu cầu của thong0609
- **Người duyệt:** Chưa có
- **Trạng thái:** PROPOSED

#### Bối cảnh và vấn đề

Giao diện cũ (trang trắng, một khối "thảm bàn" lớn ở đầu trang chủ, danh mục dạng nút phím) trông thưa và khác với cách các cửa hàng phụ kiện máy tính ở Việt Nam bày hàng. Chủ dự án muốn giao diện giống các trang như GearVN.

#### Quyết định

- Dùng các mẫu bố cục chung của siêu thị điện tử, không sao chép logo, màu nhận diện, ảnh, chữ hay bố cục chi tiết của một cửa hàng cụ thể; giữ tên `Commerce` và chữ "C".
- Màu: nền xám nhạt, khối trắng (`.store-block`), thanh thương hiệu xanh `cobalt` `#1d4ed8`, dải trên cùng và chân trang xanh đậm `night` `#0f1f4d`, giá màu đỏ, số trong giỏ màu vàng.
- Header ba tầng: dải cam kết (giao toàn quốc, kiểm tra rồi trả tiền, đổi trả) với liên kết tra cứu đơn và chính sách; thanh xanh có logo, nút "Danh mục" mở bảng danh mục (Esc hoặc bấm ra ngoài để đóng), ô tìm kiếm, ngôn ngữ, tài khoản, giỏ; hàng liên kết danh mục.
- Trang chủ: cột danh mục (màn rộng), banner tự chuyển lớn, hai ô phụ (tra cứu đơn, đổi trả); dải bốn cam kết; các kệ trong khối trắng, 5 thẻ một hàng trên máy tính, kéo ngang trên điện thoại, có "Xem tất cả" cho kệ danh mục. Tiêu đề `h1` chỉ dành cho trình đọc màn hình.
- Thẻ sản phẩm có viền, nổi bóng khi trỏ chuột, giá đậm màu đỏ.
- Chân trang nền xanh đậm, có hai phương thức thanh toán.

#### Hệ quả

- Trang danh sách (PR thứ hai): khối trắng cho tiêu đề và thanh lọc giá/sắp xếp, cột "Lọc theo thông số" trong khối trắng, 4 thẻ một hàng khi có cột lọc (5 khi không), phân trang trong khối.
- Trang chi tiết (PR thứ hai): ảnh và thông tin trong một khối; giá lớn màu đỏ trong khung xám; hai cam kết có biểu tượng và liên kết chính sách đổi trả; mô tả và bảng thông số kẻ sọc ở hai khối; đánh giá và hỏi đáp mỗi phần một khối.
- Trang tài khoản và biểu mẫu (PR thứ ba): đăng nhập, đăng ký, quên/đặt lại mật khẩu và xác minh email trong thẻ hai cột có cột thương hiệu xanh (màn rộng); trang tài khoản có cột menu (ảnh chữ cái đầu, thông tin cá nhân, đơn của tôi, tra cứu đơn, đăng xuất) và các khối thông tin, phương thức đăng nhập, sổ địa chỉ; `.panel`, `.page-main`, `.page-title` đổi theo khối trắng nên giỏ hàng, đơn hàng, tra cứu và thanh toán payOS cùng kiểu; tóm tắt giỏ ở trang thanh toán bám theo khi cuộn. Khi đã đăng nhập, liên kết "Đơn của tôi" trên header chỉ hiện ở màn rất rộng (đã có trong menu tài khoản và chân trang) để ô tìm kiếm không bị hẹp.
- Không thêm thư viện hay ảnh; minh họa vẫn là biểu tượng danh mục khi sản phẩm chưa có ảnh.
- Tài liệu: `docs/design/THIET-KE-GIAO-DIEN.md` (layout khách, UI-02), `docs/product/MO-TA-WEBSITE.md` (6.1, 6.2). Test: `tests/browser/home.spec.ts` và toàn bộ test trình duyệt hiện có.
