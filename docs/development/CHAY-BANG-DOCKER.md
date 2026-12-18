# Chạy cả cửa hàng bằng Docker Desktop

Cách này chạy toàn bộ hệ thống trên máy bằng Docker Desktop. Không cần Supabase và không cần credential của ai. Stack có PostgreSQL 16 riêng, RabbitMQ, 5 service API, gateway, web, 4 worker (Order, Inventory, Payment, Notification), Mailpit để bắt email và dữ liệu demo đã seed sẵn. Dùng khi muốn xem hoặc demo cửa hàng chạy đủ luồng, hoặc khi chưa có quyền vào Supabase dev.

## Cần có

- Docker Desktop đang chạy.
- `uv` đã cài dependency như mục 2 của [hướng dẫn chạy dự án](HUONG-DAN-CHAY-DU-AN.md). Script quản lý chạy trên máy; mọi thứ khác chạy trong container.
- Các port sau còn trống:

  | Port | Dùng cho |
  | --- | --- |
  | 3100 | Web |
  | 3000 | Gateway |
  | 55432 | PostgreSQL |
  | 15673 | Trang quản trị RabbitMQ |
  | 8025 | Mailpit: hộp thư xem email đơn hàng và email đặt lại mật khẩu |

  Hãy dừng web/API đang chạy native hoặc `infra dev apps-up` trước, vì chúng dùng chung port 3000 và 3100.

## Chạy

```powershell
.\scripts\dev.ps1 local up
```

Lần đầu mất vài phút để build image. Lệnh làm lần lượt:

1. Sinh `infra/.local/local.env` nếu chưa có. File chứa mật khẩu PostgreSQL/RabbitMQ, mật khẩu từng role, token giữa các service, khóa JWT và tài khoản ADMIN. File này bị Git bỏ qua; không gửi ai và không commit.
2. Build image và khởi động PostgreSQL, RabbitMQ.
3. Container `db-setup` tạo role/schema (`database.py bootstrap --target local`), chạy migration của 6 schema (5 service API và Notification) và khai báo queue RabbitMQ. Chạy lại vẫn an toàn.
4. Khởi động các service, gateway, web và 3 worker, rồi đợi tất cả healthy.
5. Container `seed` tạo tài khoản ADMIN và nạp dữ liệu demo qua API của các service, giống `scripts/seed_demo.py`:
   - 6 danh mục;
   - 24 sản phẩm có tồn kho, mỗi sản phẩm một ảnh minh họa (`scripts/seed_images/`);
   - 2 mã giảm giá: `CHAOBAN` (giảm 10%, tối đa 100.000 ₫, đơn từ 300.000 ₫, mỗi khách 1 lần) và `GIAM50K` (giảm 50.000 ₫ cho đơn từ 1.000.000 ₫, 100 lượt);
   - 4 khách hàng, mỗi người một địa chỉ mặc định trong sổ địa chỉ;
   - 8 đơn hàng ở đủ các trạng thái. Đơn chỉ được tạo khi cửa hàng chưa có đơn nào.

Phí giao hàng của stack local (DEC-24): cửa hàng ở TP Hồ Chí Minh (`79`); 20.000 ₫ trong tỉnh, 30.000 ₫ cùng miền Nam, 40.000 ₫ khác miền, miễn phí từ 1.000.000 ₫ tiền hàng. Đổi bằng `SHIPPING_ORIGIN_PROVINCE`, `SHIPPING_FEE_SAME_PROVINCE`, `SHIPPING_FEE_SAME_REGION`, `SHIPPING_FEE_OTHER_REGION`, `FREE_SHIPPING_MIN_SUBTOTAL` trong `infra/.local/local.env` rồi `local up`.

Cuối cùng lệnh in địa chỉ và nơi lấy mật khẩu:

| Mục | Giá trị |
| --- | --- |
| Cửa hàng | http://localhost:3100 |
| ADMIN | `admin.demo@example.com`, mật khẩu là `SEED_ADMIN_PASSWORD` trong `infra/.local/local.env` |
| Khách hàng demo | `*.demo@example.com`, mật khẩu trong `infra/.local/local/seed-accounts.json` |
| RabbitMQ | http://localhost:15673, user `commerce_local`, mật khẩu `BROKER_PASSWORD` |
| Email đơn hàng | http://localhost:8025 (Mailpit). Mỗi lần đơn đổi sang chờ xác nhận, đã xác nhận, đang giao, đã giao, đã hủy hoặc bị từ chối, `notification-worker` gửi một email tiếng Việt tới email tài khoản khách; Mailpit giữ lại để xem, không gửi ra Internet. Gửi tới hộp thư thật: xem [mục bên dưới](#gửi-email-đơn-hàng-tới-hộp-thư-thật-tùy-chọn) |
| PostgreSQL | `127.0.0.1:55432`, database `commerce_local`, user `postgres`, mật khẩu `POSTGRES_PASSWORD`. Bắt buộc SSL (`sslmode=require`) |

## Các lệnh khác

```powershell
.\scripts\dev.ps1 local status        # trạng thái container
.\scripts\dev.ps1 local seed          # seed lại: chỉ thêm phần còn thiếu
.\scripts\dev.ps1 local down          # dừng, GIỮ dữ liệu
.\scripts\dev.ps1 local up            # chạy lại; build lại nếu code đổi
.\scripts\dev.ps1 local reset --apply # dừng và XÓA database/queue local
```

- **Xem log:** dùng Docker Desktop, hoặc `docker compose -p commerce-local logs -f order-worker`.
- **Ảnh sản phẩm** nằm trong volume `catalog_images`, nên tạo lại container không mất ảnh. `local reset --apply` xóa cả ảnh.
- **Sau khi sửa code:** chạy lại `local up`. Container không mount source nên không hot reload.
- **Về mật khẩu:** đừng xóa hay sửa `local.env` khi volume còn dữ liệu. PostgreSQL giữ mật khẩu cũ. Muốn đổi thì chạy `local reset --apply`, xóa file rồi `local up`.

## Đăng nhập bằng Google (tùy chọn)

Mặc định nút "Tiếp tục với Google" báo lỗi `DEPENDENCY_UNAVAILABLE`, vì chưa có OAuth client. Mỗi người tự tạo client trên tài khoản Google của mình:

1. Vào [Google Cloud Console](https://console.cloud.google.com/), tạo hoặc chọn một project.
2. **APIs & Services → OAuth consent screen**: chọn **External**, điền tên ứng dụng và email hỗ trợ. Khi app ở trạng thái **Testing**, thêm email Google sẽ dùng thử vào **Test users**.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - **Application type**: Web application.
   - **Authorized redirect URIs**: `http://localhost:3100/api/v1/auth/google/callback`. Phải khớp từng ký tự.
4. Chép **Client ID** và **Client secret** vào `infra/.local/local.env`:

   ```
   GOOGLE_CLIENT_ID='xxxx.apps.googleusercontent.com'
   GOOGLE_CLIENT_SECRET='xxxx'
   ```

5. Chạy lại `.\scripts\dev.ps1 local up`. Cuối lệnh in `Google: on` là xong.

Lưu ý:

- Điền đủ cả hai giá trị hoặc để trống cả hai. Chỉ có một giá trị thì `local up` dừng và báo thiếu giá trị còn lại.
- `OAUTH_COOKIE_SECRET` do `local init` tự sinh. File `local.env` tạo từ bản cũ sẽ được bổ sung giá trị này khi chạy `local up`.
- Không commit Client secret. File `local.env` đã bị Git bỏ qua.
- Tài khoản Google mới đăng nhập lần đầu sẽ thành khách hàng (CUSTOMER). Tài khoản đã đăng ký bằng mật khẩu thì liên kết Google trong trang **Tài khoản**.

## Gửi email đơn hàng tới hộp thư thật (tùy chọn)

Mặc định mọi email đơn hàng và email đặt lại mật khẩu vào Mailpit (http://localhost:8025) và không ra Internet. Cấu hình dưới đây áp cho cả hai.

Thử giá gạch ngang: dữ liệu demo mới tạo chưa có 30 ngày lịch sử giá nên chưa sản phẩm nào hiện giảm giá (DEC-21). Chạy `docker exec -i commerce-local-catalog-service-1 python - --apply < scripts/demo_sale.py` để hạ giá 3 sản phẩm (chuột Viper, chuột Flow 3, bàn phím K87). Chạy lại sau `local reset` hoặc khi hết 30 ngày.

Thử quên mật khẩu: ở trang đăng nhập bấm **Quên mật khẩu?**, nhập email tài khoản, rồi mở email trong Mailpit và bấm link. Link dùng được một lần trong 30 phút. Muốn khách nhận thật trong Gmail, dùng một tài khoản Gmail làm hộp thư gửi:

1. Bật **Xác minh 2 bước** cho tài khoản Gmail gửi (myaccount.google.com → Bảo mật).
2. Vào https://myaccount.google.com/apppasswords, tạo một **mật khẩu ứng dụng** (16 ký tự). Đây không phải mật khẩu Gmail thường.
3. Thêm vào `infra/.local/local.env`:

   ```
   SMTP_HOST='smtp.gmail.com'
   SMTP_PORT='587'
   SMTP_SECURITY='starttls'
   SMTP_USERNAME='shop.cua.ban@gmail.com'
   SMTP_PASSWORD='abcdefghijklmnop'
   MAIL_FROM='Shop <shop.cua.ban@gmail.com>'
   ```

4. Chạy lại `.\scripts\dev.ps1 local up`.
5. Đăng nhập bằng tài khoản có email thật (ví dụ Google), đặt đơn. Email "Đã nhận đơn hàng" sẽ tới hộp thư đó; xem cả mục Spam nếu chưa thấy.

Lưu ý:

- Điền đủ `SMTP_USERNAME` và `SMTP_PASSWORD` hoặc để trống cả hai. Khi có tài khoản, `SMTP_SECURITY` phải là `starttls` (port 587) hoặc `tls` (port 465); worker từ chối gửi mật khẩu qua kết nối không mã hóa.
- `MAIL_FROM` nên là chính địa chỉ Gmail gửi; Gmail thay địa chỉ khác bằng địa chỉ của tài khoản.
- Tài khoản demo `*.demo@example.com` không có hộp thư thật: email gửi tới đó bị trả lại và worker thử lại vài lần rồi đánh dấu FAILED.
- Muốn quay về Mailpit, xóa các dòng trên và chạy lại `local up`.
- Không commit mật khẩu ứng dụng. File `local.env` đã bị Git bỏ qua.

## Checklist kiểm thử nhanh Identity trên Docker

Sau khi chạy `.\scripts\dev.ps1 local up`, thấy `Google: on` và mở được `http://localhost:3100`:

1. **Google OAuth thật (tài khoản mới):** Bấm **Tiếp tục với Google**, đăng nhập bằng Google Test user qua popup/redirect; kiểm tra vào được cửa hàng với tài khoản CUSTOMER mới và URL không lộ token.
2. **Account Linking thật trên `/account`:** Đăng nhập bằng tài khoản có mật khẩu, vào trang **Tài khoản** (`/account`), thực hiện liên kết với Google Test user và xác nhận liên kết thành công.
3. **Cookie `loginDevice` qua Gateway:** Kiểm tra `POST http://localhost:3100/api/v1/auth/login` trả `Set-Cookie: loginDevice=...` với `HttpOnly; Max-Age=15552000; Path=/api/v1/auth/login; SameSite=lax` (xem DevTools → Network/Application → Cookies) và trình duyệt gửi lại cookie này ở lần gọi `POST /api/v1/auth/login` tiếp theo.
4. **Email xác minh / quên mật khẩu:** Mặc định email đi vào Mailpit (`http://localhost:8025`); nếu đã cấu hình Gmail SMTP thật ở mục trên thì kiểm tra hộp thư Gmail nhận được email xác minh / đặt lại mật khẩu.

## Khác gì cách chạy hằng ngày

| | Docker Desktop (tài liệu này) | Hằng ngày (mục 2–6) |
| --- | --- | --- |
| Database | PostgreSQL riêng trong container, có thể reset | Supabase dev dùng chung |
| Migration | Tự chạy mỗi lần `local up` | Người quản lý DB chạy, mục 8 |
| Dữ liệu demo | Tự seed | `seed_demo.py --apply` thủ công |
| Sửa code | Build lại image | Chạy native, reload nhanh |

## Bảo mật

Stack local vẫn giữ các ràng buộc của bản dev:

- Kết nối PostgreSQL dùng TLS với chứng chỉ tự ký của image, `DB_SSL_MODE=require`.
- Mỗi service dùng role runtime riêng, không đọc được schema của service khác.
- Các port chỉ mở trên `127.0.0.1`.

Ngoại lệ duy nhất: ADMIN được tạo từ mật khẩu trong `local.env`, khác với `create-admin` vốn chỉ nhận mật khẩu gõ tay. Script `infra/local/seed_local.py` từ chối chạy với database nào khác ngoài `commerce_local` trên host `postgres` của stack này. Lệnh bootstrap `--target local` cũng chỉ nhận database `commerce_local`.
