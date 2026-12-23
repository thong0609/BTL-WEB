# Sơ đồ kiến trúc, luồng dữ liệu và cơ sở dữ liệu

Tài liệu tổng hợp các sơ đồ Mermaid đồng bộ với mã nguồn hiện tại (`6` dịch vụ nghiệp vụ, `api-gateway`, `web`, PostgreSQL `6` schema và RabbitMQ), dùng cho báo cáo thiết kế và tra cứu nhanh.

## 1. Kiến trúc tổng thể (mức Container)

```mermaid
flowchart TD
    Browser["Trình duyệt (Desktop / Mobile)"] --> Web["Next.js Web (apps/web, port 3100)"]
    Web -->|"REST JSON (/api/v1/*)"| GW["FastAPI API Gateway (port 3000)"]

    GW -->|"Auth, Users, Addresses"| ID["Identity Service (port 3001)"]
    GW -->|"Categories, Products, Facets, Images"| CAT["Catalog Service (port 3002)"]
    GW -->|"Admin Stock & Movements"| INV["Inventory Service (port 3003)"]
    GW -->|"Orders, Coupons, Reviews, Q&A, Reports"| ORD["Order Service (port 3004)"]
    GW -->|"Payment Read"| PAY["Payment Service (port 3005)"]

    ORD -->|"Internal Batch Lookup"| CAT
    CAT -->|"Stock Availability Lookup"| INV
    ORD <-->|"Commands / Events (AMQP)"| MQ[("RabbitMQ")]
    INV <-->|"Stock Commands / Events"| MQ
    PAY <-->|"Payment / Refund Events"| MQ
    MQ -->|"Order & Auth Events"| NOTI["Notification Service"]

    ID --> DB1[("PostgreSQL: commerce_identity")]
    CAT --> DB2[("PostgreSQL: commerce_catalog")]
    CAT --> IMG["Lưu trữ ảnh sản phẩm"]
    INV --> DB3[("PostgreSQL: commerce_inventory")]
    ORD --> DB4[("PostgreSQL: commerce_orders")]
    PAY --> DB5[("PostgreSQL: commerce_payments")]
    NOTI --> DB6[("PostgreSQL: commerce_notifications")]

    ID -.->|"OAuth2 / OIDC"| Google["Google OAuth"]
    PAY -.->|"Payment Link + Webhook"| PayOS["payOS"]
    ID -.->|"SMTP Verify / Reset"| SMTP["SMTP / Mailpit"]
    NOTI -.->|"SMTP Order Email"| SMTP
```

## 2. Luồng đặt hàng đầu-cuối (Checkout Saga)

```mermaid
sequenceDiagram
    actor User as Khách hàng
    participant Web as Next.js Web
    participant GW as API Gateway
    participant ORD as Order Service
    participant CAT as Catalog Service
    participant MQ as RabbitMQ
    participant INV as Inventory Service
    participant PAY as Payment Service
    participant NOTI as Notification Service

    User->>Web: Chọn địa chỉ, phương thức thanh toán & bấm Đặt hàng
    Web->>GW: POST /api/v1/orders (Bearer + Idempotency-Key)
    GW->>ORD: Chuyển tiếp yêu cầu tạo đơn
    ORD->>CAT: POST /internal/products/batch (kiểm tra giá & version)
    CAT-->>ORD: Danh sách giá hiện hành & trạng thái ACTIVE
    ORD->>ORD: Lưu Order (PROCESSING) + Outbox (ReserveStock) trong 1 transaction
    ORD-->>Web: 202 Accepted (orderId, orderNumber, status=PROCESSING)

    ORD->>MQ: Publish ReserveStock
    MQ->>INV: Consume ReserveStock (Inbox chống trùng)
    INV->>INV: Giữ tồn kho + ghi Outbox (StockReserved / StockReservationRejected)
    INV->>MQ: Publish StockReserved
    MQ->>ORD: Consume StockReserved -> ghi Outbox InitializePayment
    ORD->>MQ: Publish InitializePayment
    MQ->>PAY: Consume InitializePayment (COD / SIMULATED / PAYOS)
    PAY->>MQ: Publish PaymentInitialized / PaymentSucceeded
    MQ->>ORD: Cập nhật trạng thái đơn (AWAITING_CONFIRMATION / CANCELLED)
    ORD->>MQ: Publish OrderStatusChanged
    MQ->>NOTI: Gửi email xác nhận đơn hàng (VI/EN)
    Web->>GW: Polling GET /api/v1/orders/{id} cho tới trạng thái ổn định
```

## 3. Lược đồ thực thể liên kết theo 6 schema PostgreSQL

Mỗi dịch vụ sở hữu schema riêng; các tham chiếu liên dịch vụ chỉ lưu giá trị UUID (`product_id`, `order_id`, `customer_id`), không tạo khóa ngoại xuyên schema.

```mermaid
erDiagram
    USERS ||--o{ REFRESH_SESSIONS : "has"
    USERS ||--o{ USER_IDENTITIES : "links"
    USERS ||--o{ USER_ADDRESSES : "saves"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "requests"
    USERS ||--o{ EMAIL_VERIFICATION_TOKENS : "verifies"

    CATEGORIES ||--o{ PRODUCTS : "contains"
    PRODUCTS ||--o{ PRODUCT_IMAGES : "has"
    PRODUCTS ||--o{ PRODUCT_SLUGS : "history"
    PRODUCTS ||--o{ PRODUCT_PRICES : "price_history"

    STOCK_ITEMS ||--o{ RESERVATION_ITEMS : "allocated"
    RESERVATIONS ||--o{ RESERVATION_ITEMS : "lines"
    STOCK_ITEMS ||--o{ STOCK_MOVEMENTS : "logs"

    COUPONS ||--o{ ORDERS : "discounts"
    ORDERS ||--o{ ORDER_ITEMS : "snapshots"
    ORDERS ||--o{ ORDER_STATUS_HISTORY : "transitions"
    ORDERS ||--|| ORDER_WORKFLOWS : "tracks"

    PAYMENT_ATTEMPTS ||--o| REFUND_ATTEMPTS : "refunded_by"
    PAYMENT_ATTEMPTS ||--o{ PAYMENT_STATUS_HISTORY : "history"
```

## 4. Sơ đồ điều hướng màn hình Frontend (`apps/web`)

```mermaid
flowchart LR
    Home["/ (Trang chủ & Kệ sản phẩm)"] --> List["/products (Danh sách & Lọc thông số)"]
    List --> Detail["/products/[slug] (Chi tiết, Đánh giá, Hỏi đáp)"]
    Detail --> Checkout["/checkout (Giỏ hàng & Đặt hàng)"]
    Home --> Track["/track (Tra cứu đơn không đăng nhập)"]
    Home --> Policies["/policies & /policies/[slug]"]

    Checkout -->|"Chưa đăng nhập"| Login["/login"]
    Login --> Register["/register"]
    Login --> Forgot["/forgot-password -> /reset-password"]
    Register --> Verify["/verify-email"]
    Login --> Account["/account (Hồ sơ, Sổ địa chỉ, Bảo mật)"]

    Checkout --> OrderDetail["/orders/[id] & /orders/[id]/pay"]
    Account --> OrderList["/orders"]
    OrderList --> OrderDetail

    Login -->|"Role ADMIN"| AdminDash["/admin (Tổng quan)"]
    AdminDash --> AdminCat["/admin/categories & /admin/products/*"]
    AdminDash --> AdminInv["/admin/inventory"]
    AdminDash --> AdminOrd["/admin/orders & /admin/orders/[id]"]
    AdminDash --> AdminOps["/admin/coupons, /reviews, /questions, /reports, /system"]
```
