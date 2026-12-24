# Mục lục tài liệu

Tài liệu được xếp theo mục đích sử dụng. [README dự án](../README.md) giới thiệu tổng quan và thứ tự đọc; trang này giúp tìm đúng nhóm tài liệu.

Muốn chạy code ngay, bắt đầu từ [Hướng dẫn chạy dự án](development/HUONG-DAN-CHAY-DU-AN.md): lần đầu cài đặt, env, migration và các lần chạy tiếp theo.

Phần Inventory đã có [hướng dẫn INV-01](development/INV-01.md): API quản trị,
idempotency, migration và các phụ thuộc Identity/Catalog cần ghép.

| Thư mục | Nội dung | Tài liệu |
| --- | --- | --- |
| `product/` | Sản phẩm và yêu cầu nghiệp vụ | [Website](product/MO-TA-WEBSITE.md), [use case](product/DAC-TA-NGHIEP-VU.md), [kế hoạch nâng cấp](product/KE-HOACH-NANG-CAP.md) |
| `design/` | Thiết kế hệ thống, database, giao diện và luồng | [Hệ thống/DB](design/MO-TA-HE-THONG.md), [sơ đồ Mermaid](design/SO-DO-HE-THONG.md), [giao diện](design/THIET-KE-GIAO-DIEN.md), [workflow](design/THIET-KE-LUONG-XU-LY.md) |
| `contracts/` | Hợp đồng giao tiếp | [HTTP](contracts/HTTP-API.md), [OpenAPI](contracts/openapi.yaml), [message](contracts/MESSAGES.md), [Catalog internal](contracts/catalog-internal.openapi.yaml), [Recovery dự thảo](contracts/order-recovery.openapi.yaml) |
| `development/` | Hướng dẫn phát triển và kết quả setup | [Chạy dự án](development/HUONG-DAN-CHAY-DU-AN.md), [chạy bằng Docker](development/CHAY-BANG-DOCKER.md), [hướng dẫn phát triển](development/HUONG-DAN-PHAT-TRIEN.md), [bước 1](development/SETUP-STEP-1.md), [bước 2](development/SETUP-STEP-2.md), [bước 3](development/SETUP-STEP-3.md), [bước 4](development/SETUP-STEP-4.md), [bước 5](development/SETUP-STEP-5.md), [bước 6](development/SETUP-STEP-6.md), [bước 7](development/SETUP-STEP-7.md) |
| `infrastructure/` | Môi trường và cấu hình hạ tầng | [Supabase dev](infrastructure/PHUONG-AN-SUPABASE.md) |
| `project/` | Kế hoạch và cách phối hợp nhóm | [Kế hoạch thực hiện](project/KE-HOACH-THUC-HIEN.md) |
| `order/` | Hướng dẫn toàn bộ Order theo code main và lịch sử triển khai | **[Đọc từ đây: 9 phần về Order](order/README.md)**; [runbook](order/runbook.md). Lịch sử: [plan](order/plan.md), `step-1.md`–`step-16.md`, [frontend handoff](order/frontend-handoff.md), [demo](order/demo.md), [test-results](order/test-results.md) |
| `testing/` | Kiểm thử và nghiệm thu | [Kế hoạch kiểm thử](testing/KE-HOACH-KIEM-THU.md), [Báo cáo kiểm thử](testing/BAO-CAO-KIEM-THU.md) |
| `decisions/` | Quyết định và lý do thiết kế | [Nhật ký quyết định](decisions/CAC-QUYET-DINH-THIET-KE.md) |

Plan để bạn duyệt công việc trước khi mình thực hiện vẫn nằm ở [plans/SETUP-BASE.md](../plans/SETUP-BASE.md), tách khỏi tài liệu dành cho nhóm. Kết quả setup đã thực hiện được ghi trong `development/`.

Tài liệu mới đặt vào nhóm tương ứng và bổ sung liên kết tại đây. Root `docs/` chỉ giữ mục lục; tránh tạo bản sao cùng nội dung ở nhiều thư mục.
