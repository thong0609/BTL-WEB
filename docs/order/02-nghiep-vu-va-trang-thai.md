# 02 — Nghiệp vụ, trạng thái và quyền thao tác

[Mục lục](README.md) · Trước: [Tổng quan](01-tong-quan.md) · Tiếp: [Checkout](03-checkout-va-tinh-tien.md)

## 1. Bốn loại trạng thái

| Nhóm | Trả lời câu hỏi | Ví dụ |
| --- | --- | --- |
| `OrderStatus` | Đơn đang ở giai đoạn kinh doanh nào? | `PREPARING`, `SHIPPING` |
| `PaymentStatus` | Payment đã xác nhận kết quả gì? | `AWAITING_COLLECTION`, `SUCCEEDED` |
| `StockStep` / `PaymentStep` | Order đang đợi bước kỹ thuật nào? | `COMMIT_PENDING`, `REFUND_PENDING` |
| Workflow `phase` / `state` | Đang điều phối việc gì và có đang chạy không? | `CANCELLATION` / `WAITING` |

`paymentStatus = null` nghĩa là Order chưa có trạng thái được Payment xác nhận. `IDLE / DONE` nghĩa là không có workflow đang chờ, **không có nghĩa đơn đã giao xong**: đơn `AWAITING_CONFIRMATION` cũng có thể ở `IDLE / DONE`.

Phase gồm `CHECKOUT`, `IDLE`, `CANCELLATION`, `DISPATCH`, `COMPLETION`. State gồm `RUNNING`, `WAITING`, `DONE`, `NEEDS_ATTENTION`. Cờ `requiresAttention` báo cần kiểm tra; có thể được đặt bởi workflow lỗi hoặc admin ghi ngoại lệ giao hàng.

## 2. Vòng đời đơn

```mermaid
stateDiagram-v2
    [*] --> PROCESSING: chấp nhận tạo đơn
    PROCESSING --> AWAITING_CONFIRMATION: đã giữ hàng và payment sẵn sàng
    PROCESSING --> REJECTED: giữ hàng thất bại
    PROCESSING --> CANCELLING: thanh toán thất bại
    AWAITING_CONFIRMATION --> PREPARING: admin xác nhận
    AWAITING_CONFIRMATION --> CANCELLING: hủy hợp lệ
    PREPARING --> CANCELLING: admin hủy hợp lệ
    PREPARING --> SHIPPING: nhận StockCommitted
    SHIPPING --> COMPLETED: xác nhận giao và đủ điều kiện tiền
    CANCELLING --> CANCELLED: kho và tiền đã xử lý xong
```

| Trạng thái | Ý nghĩa chính xác |
| --- | --- |
| `PROCESSING` | Đã ghi nhận đơn; đang giữ hàng/khởi tạo hoặc đợi thanh toán |
| `AWAITING_CONFIRMATION` | Kho đã giữ, payment đủ điều kiện, chờ cửa hàng xác nhận |
| `PREPARING` | Admin đã xác nhận; có thể đang chờ kết quả xuất kho |
| `SHIPPING` | Đã có bằng chứng xuất kho, đang giao |
| `COMPLETED` | Đã xác nhận giao; COD đã có kết quả thu tiền |
| `CANCELLING` | Đang bù trừ, chưa được kết luận hủy xong |
| `CANCELLED` | Đã giải phóng hàng và xử lý nhánh tiền cần thiết |
| `REJECTED` | Không giữ được hàng; không đi tiếp khởi tạo payment |

## 3. COD, mô phỏng và payOS khác nhau ở đâu?

| Điểm | COD | SIMULATED | PAYOS |
| --- | --- | --- | --- |
| Sau giữ hàng | `InitializeCodPayment` | `ProcessPayment` | `InitializePayOsPayment` |
| Đủ điều kiện chờ admin | Payment `AWAITING_COLLECTION` | Payment `SUCCEEDED` | Payment `SUCCEEDED` |
| Payment mới khởi tạo | Sẵn sàng thu khi giao | Đợi kết quả mô phỏng | `PENDING`, đơn tiếp tục `PROCESSING` |
| Hoàn tất giao | Gửi `RecordCodCollection`, chờ `CodCollected` | Chuyển hoàn tất cục bộ sau xác nhận giao | Tương tự mô phỏng vì tiền đã thành công |
| Hủy qua action Order | Hủy payment COD + trả hàng giữ | Hoàn toàn bộ tiền + trả hàng giữ | Bị chặn trong guard hiện tại |

**Giới hạn payOS:** code không cho action hủy đơn payOS; chưa có luồng hoàn tiền thủ công trong Order. Điều này khác nhánh payment payOS **thất bại**: khi nhận `PaymentFailed`, Order vẫn tự chuyển `CANCELLING`, giải phóng kho rồi `CANCELLED`.

## 4. Ai được làm gì?

Các action thông thường yêu cầu workflow `IDLE / DONE`, payment sẵn sàng và điều kiện kho tương ứng. Bảng sau là điều kiện bổ sung; không được chỉ nhìn mỗi `status`.

| Action | CUSTOMER | ADMIN | Điều kiện/kết quả |
| --- | --- | --- | --- |
| `CONFIRM` | Không | Có | `AWAITING_CONFIRMATION`, kho `RESERVED` → `PREPARING` |
| `CANCEL` | Đơn của mình ở `AWAITING_CONFIRMATION` | `AWAITING_CONFIRMATION` hoặc `PREPARING` | Kho `RESERVED`; không PAYOS → bắt đầu bù trừ |
| `DISPATCH` | Không | Có | `PREPARING`, kho `RESERVED` → yêu cầu xuất kho |
| `COMPLETE` | Không | Có | `SHIPPING`, kho `COMMITTED`; body xác nhận đã giao; COD xác nhận đã thu |
| `RECORD_EXCEPTION` | Không | Có | Chỉ `SHIPPING`; lưu ghi chú/cờ cần chú ý, không đổi trạng thái |

Ngoại lệ được kiểm tra trước điều kiện idle/payment, vì ghi chú không làm phát sinh xuất kho/thu tiền. Gọi hủy một đơn đã `CANCELLED` có nhánh trả lại kết quả hiện tại mà không bù trừ lần nữa; vẫn phải qua kiểm tra danh tính/quyền và idempotency.

API trả `allowedActions` từ cùng bộ guard dùng khi nhận action. UI hiển thị theo trường này; server vẫn kiểm tra lại vì đơn có thể đã đổi kể từ lần đọc.

## 5. Cách kiểm chứng quy tắc

Nguồn: [`domain/enums.py`](../../apps/order-service/src/commerce_order/domain/enums.py), [`domain/transitions.py`](../../apps/order-service/src/commerce_order/domain/transitions.py), [`services/actions.py`](../../apps/order-service/src/commerce_order/services/actions.py).

Ví dụ: admin bấm bàn giao, HTTP trả 202 nhưng đơn vẫn `PREPARING`. Đây là hợp lệ: chỉ sau `StockCommitted` đơn mới `SHIPPING`. Nếu xuất kho thất bại, workflow cần chú ý thay vì tự coi hàng đã rời kho.
