# Website bán hàng trực tuyến (BTL-WEB)

Ứng dụng thương mại điện tử cho một cửa hàng phụ kiện công nghệ, xây dựng theo kiến trúc microservices bởi nhóm 5 thành viên (học phần IT4409). Hệ thống hỗ trợ đầy đủ luồng mua sắm khách hàng, tài khoản & bảo mật, quản trị sản phẩm, tồn kho, xử lý đơn hàng, COD, thanh toán mô phỏng, payOS, thông báo email và giao diện song ngữ Việt/Anh.

## Kiến trúc & dịch vụ đã triển khai

- **Frontend (`apps/web`)**: Next.js 16 (App Router) + React 19 + TypeScript + Tailwind CSS, gồm 32 trang/route (18 trang cửa hàng/tài khoản/chính sách và 14 trang quản trị `/admin/*`), hỗ trợ song ngữ VI/EN, SEO (`sitemap.xml`, `robots.txt`, JSON-LD `Product`), lọc theo thông số, đánh giá, hỏi đáp, tra cứu đơn không đăng nhập (`/track`) và nút chat Zalo/Messenger.
- **API Gateway (`apps/api-gateway`)**: FastAPI — định tuyến thống nhất `/api/v1/*`, chuẩn hóa phản hồi lỗi và quản lý client kết nối tới các dịch vụ nội bộ.
- **6 dịch vụ nghiệp vụ backend** (FastAPI + SQLAlchemy async + Alembic + RabbitMQ/`aio-pika`):
  - `apps/identity-service` (`commerce_identity`): đăng ký/đăng nhập, JWT RS256, xoay vòng refresh token, Google OAuth, quên mật khẩu, xác minh email, sổ địa chỉ (Tỉnh → Phường/Xã), đồng ý xử lý dữ liệu cá nhân, rate limiting.
  - `apps/catalog-service` (`commerce_catalog`): danh mục, sản phẩm, ảnh sản phẩm, tìm kiếm tiếng Việt không dấu & gợi ý, giá gốc/giá giảm (lịch sử 30 ngày), slug lịch sử (SEO), bộ lọc thông số, sản phẩm nổi bật & tương tự.
  - `apps/inventory-service` (`commerce_inventory`): quản lý tồn kho, giữ hàng (`RESERVE`), giải phóng (`RELEASE`), xuất kho (`COMMIT`) chống tranh chấp đồng thời kèm inbox/outbox.
  - `apps/order-service` (`commerce_orders`): báo giá, đặt hàng (`Idempotency-Key`, snapshot giá/sản phẩm), mã giảm giá, phí ship theo vùng, điều phối quy trình (Saga + recovery), đánh giá, hỏi đáp, tra cứu đơn, báo cáo doanh thu.
  - `apps/payment-service` (`commerce_payments`): COD, thanh toán/hoàn tiền mô phỏng và tích hợp payOS (tạo link, mã QR, xác minh webhook HMAC).
  - `apps/notification-service` (`commerce_notifications`): tiêu thụ sự kiện đơn hàng qua RabbitMQ và gửi email thông báo song ngữ (VI/EN) qua SMTP/Mailpit.

## Chạy dự án & kiểm thử

- **Thành viên mới / chạy hằng ngày**: xem [Hướng dẫn chạy dự án](docs/development/HUONG-DAN-CHAY-DU-AN.md) và [Chạy bằng Docker](docs/development/CHAY-BANG-DOCKER.md).
- **Cơ sở dữ liệu & broker**: hỗ trợ chạy hoàn toàn cục bộ trên Docker Desktop (`scripts/dev.py local up`) hoặc dùng Supabase dev chung (`6` schema riêng biệt) kết hợp RabbitMQ cục bộ — xem [Phương án Supabase](docs/infrastructure/PHUONG-AN-SUPABASE.md).
- **Kiểm tra nhanh mã nguồn**:
  - Backend lint & typecheck: `python scripts/dev.py lint backend` và `python scripts/dev.py typecheck backend`
  - Backend test (kèm Docker PostgreSQL & RabbitMQ): `python scripts/dev.py test backend --integration`
  - Web lint, typecheck & unit test: `npm --prefix apps/web run lint`, `npm --prefix apps/web run typecheck`, `npm --prefix apps/web test`
  - Kiểm tra kho mã nguồn & bí mật: `python scripts/check_repository.py`

## Đọc tài liệu từ đâu?

Xem [mục lục tài liệu đầy đủ](docs/README.md) theo từng nhóm:

1. [Mô tả website](docs/product/MO-TA-WEBSITE.md), [Đặc tả nghiệp vụ](docs/product/DAC-TA-NGHIEP-VU.md) và [Kế hoạch nâng cấp](docs/product/KE-HOACH-NANG-CAP.md).
2. [Mô tả hệ thống](docs/design/MO-TA-HE-THONG.md), [Sơ đồ hệ thống](docs/design/SO-DO-HE-THONG.md), [Thiết kế giao diện](docs/design/THIET-KE-GIAO-DIEN.md) và [Thiết kế luồng xử lý](docs/design/THIET-KE-LUONG-XU-LY.md).
3. [Hợp đồng HTTP](docs/contracts/HTTP-API.md), [OpenAPI](docs/contracts/openapi.yaml) và [Message](docs/contracts/MESSAGES.md).
4. [Kế hoạch kiểm thử](docs/testing/KE-HOACH-KIEM-THU.md) và [Báo cáo kiểm thử](docs/testing/BAO-CAO-KIEM-THU.md).
5. [Kế hoạch thực hiện](docs/project/KE-HOACH-THUC-HIEN.md), [Hướng dẫn phát triển](docs/development/HUONG-DAN-PHAT-TRIEN.md) và [Quyết định thiết kế](docs/decisions/CAC-QUYET-DINH-THIET-KE.md).

## Thuật ngữ dùng chung

| Thuật ngữ | Nghĩa trong dự án |
| --- | --- |
| SKU | Mã mặt hàng có một cấu hình bán cụ thể |
| Snapshot | Bản thông tin giá/sản phẩm chốt tại thời điểm đặt đơn, không đổi theo sản phẩm hiện tại |
| Reservation | Lượng hàng đã giữ cho đơn hàng, chưa xuất kho |
| COD | Thu tiền khi giao hàng |
| Command / Event | Yêu cầu thực thi tác vụ / sự kiện kết quả đã xảy ra trên RabbitMQ |
| Idempotency | Gửi lại cùng thao tác với cùng `Idempotency-Key` không tạo tác dụng phụ lần hai |
| Outbox / Inbox | Bản ghi gửi đi / dấu đã xử lý lưu cùng transaction nghiệp vụ để bảo đảm tin cậy |
| Saga / Bù trừ | Quy trình phối hợp nhiều dịch vụ kèm bước giải phóng tồn kho hoặc hoàn tiền khi thất bại |
