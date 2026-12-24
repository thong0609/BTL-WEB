# 01 — Tổng quan và bản đồ code

[Mục lục](README.md) · Tiếp: [Nghiệp vụ và trạng thái](02-nghiep-vu-va-trang-thai.md)

## 1. Order làm gì?

Order quản lý hồ sơ mua hàng và điều phối các bước để đơn được giao hoặc hủy an toàn. Nó có API đồng bộ để tiếp nhận thao tác, database để lưu tiến trình và worker để xử lý công việc bất đồng bộ.

| Thành phần | Sở hữu / trách nhiệm | Order tương tác thế nào? |
| --- | --- | --- |
| Identity | Tài khoản, vai trò, trạng thái, xác minh email | HTTP xác minh Bearer token |
| Catalog | Sản phẩm, SKU, giá, phiên bản sản phẩm | HTTP lấy dữ liệu để báo giá/chốt đơn |
| Inventory | Tồn kho, giữ hàng, giải phóng, xuất kho | Command/event; HTTP đối chiếu khi recovery |
| Payment | Giao dịch COD, mô phỏng, payOS, kết quả tiền | Command/event; HTTP đối chiếu khi recovery |
| Order | Đơn, snapshot, lịch sử, workflow; coupon, review, hỏi đáp, báo cáo | Schema riêng `commerce_orders` |
| Notification | Gửi thông báo/email đơn | Nhận event đổi trạng thái từ Order |
| Gateway và web | Chuyển tiếp API, giao diện và trạng thái yêu cầu của người dùng | HTTP; không quyết định kết quả kho/tiền |

Order không sửa bảng kho/thanh toán, không join schema service khác. `paymentId`, `reservationId`, `customerId`, `productId` là tham chiếu giữa service, không phải quyền sửa dữ liệu của service đó.

```mermaid
flowchart LR
    Web --> Gateway --> API[Order API]
    API --> Identity
    API --> Catalog
    API --> DB[(commerce_orders)]
    DB --> Worker[Order worker]
    Worker <--> MQ[RabbitMQ]
    MQ <--> Inventory
    MQ <--> Payment
    MQ --> Notification
```

Mũi tên DB → worker diễn tả worker đọc công việc đã lưu. API không tự khởi chạy các vòng lặp worker.

## 2. Thuật ngữ cần hiểu

| Từ | Nghĩa trong code |
| --- | --- |
| Quote | Báo giá hiện tại; chưa tạo đơn, chưa giữ hàng |
| Snapshot | Tên/SKU/giá/địa chỉ được chốt vào đơn, độc lập dữ liệu mới sau này |
| Reservation | Hàng đang được giữ cho đơn, chưa xuất kho |
| Command | Yêu cầu service khác làm việc, ví dụ `ReserveStock` |
| Event | Kết quả đã xảy ra, ví dụ `StockReserved` |
| Workflow | Tiến trình bền vững ghi các bước kho/tiền đang chờ |
| Bù trừ | Giải phóng hàng/hoàn tiền sau một bước đã thành công; không phải rollback chung nhiều DB |
| Idempotency | Gửi lại cùng một ý định không thực hiện nghiệp vụ lần hai |
| Outbox / Inbox | Công việc cần phát / dấu message đã xử lý, cùng transaction nghiệp vụ |
| Recovery | Đối chiếu kết quả thật từ service sở hữu khi workflow chậm hoặc mất event |

