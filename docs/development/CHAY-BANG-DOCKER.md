# Chạy cả cửa hàng bằng Docker Desktop

Cách này chạy toàn bộ hệ thống trên máy bằng Docker Desktop. Không cần Supabase và không cần credential của ai. Stack có PostgreSQL 16 riêng, RabbitMQ, 5 service, gateway, web, 3 worker và dữ liệu demo đã seed sẵn. Dùng khi muốn xem hoặc demo cửa hàng chạy đủ luồng, hoặc khi chưa có quyền vào Supabase dev.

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

  Hãy dừng web/API đang chạy native hoặc `infra dev apps-up` trước, vì chúng dùng chung port 3000 và 3100.

## Chạy

```powershell
.\scripts\dev.ps1 local up
```

Lần đầu mất vài phút để build image. Lệnh làm lần lượt:

1. Sinh `infra/.local/local.env` nếu chưa có. File chứa mật khẩu PostgreSQL/RabbitMQ, mật khẩu từng role, token giữa các service, khóa JWT và tài khoản ADMIN. File này bị Git bỏ qua; không gửi ai và không commit.
2. Build image và khởi động PostgreSQL, RabbitMQ.
3. Container `db-setup` tạo role/schema (`database.py bootstrap --target local`), chạy migration của 5 service và khai báo queue RabbitMQ. Chạy lại vẫn an toàn.
4. Khởi động các service, gateway, web và 3 worker, rồi đợi tất cả healthy.
5. Container `seed` tạo tài khoản ADMIN và nạp dữ liệu demo qua API của các service, giống `scripts/seed_demo.py`:
   - 6 danh mục;
   - 24 sản phẩm có tồn kho, mỗi sản phẩm một ảnh minh họa (`scripts/seed_images/`);
   - 4 khách hàng;
   - 8 đơn hàng ở đủ các trạng thái. Đơn chỉ được tạo khi cửa hàng chưa có đơn nào.

Cuối cùng lệnh in địa chỉ và nơi lấy mật khẩu:

| Mục | Giá trị |
| --- | --- |
| Cửa hàng | http://localhost:3100 |
| ADMIN | `admin.demo@example.com`, mật khẩu là `SEED_ADMIN_PASSWORD` trong `infra/.local/local.env` |
| Khách hàng demo | `*.demo@example.com`, mật khẩu trong `infra/.local/local/seed-accounts.json` |
| RabbitMQ | http://localhost:15673, user `commerce_local`, mật khẩu `BROKER_PASSWORD` |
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
