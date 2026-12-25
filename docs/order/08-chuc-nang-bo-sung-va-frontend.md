# 08 — Review, hỏi đáp, báo cáo và giao diện

[Mục lục](README.md) · Trước: [Độ tin cậy](07-do-tin-cay-va-phuc-hoi.md) · Tiếp: [Vận hành](09-van-hanh-va-kiem-thu.md)

Coupon/ship nằm ở [phần 03](03-checkout-va-tinh-tien.md); tra cứu đơn công khai và bảng endpoint đầy đủ ở [phần 04](04-http-api.md). Phần này giải thích các chức năng còn lại đang nằm trong Order.

## 1. Đánh giá sản phẩm

Khách chỉ được viết đánh giá khi đã có đơn **COMPLETED** chứa sản phẩm. Một khách có một review trên mỗi sản phẩm; PUT dùng để tạo/cập nhật, DELETE xóa review của mình. Rating là số nguyên 1–5; comment tối đa 1.000 ký tự, rỗng được chuẩn hóa về null.

API công khai chỉ thấy review không bị ẩn, tên tác giả rút gọn và không có customerId. Summary có số lượng, điểm trung bình dạng chuỗi một chữ số thập phân hoặc null khi chưa có review, và phân bố từ 1 đến 5 sao. Admin được lọc và ẩn/hiện; chủ review vẫn xem được review của mình khi bị ẩn.

Không suy ra `canReview` từ việc khách vừa thanh toán: phải có bằng chứng đơn đã hoàn tất. Nguồn: [`services/reviews.py`](../../apps/order-service/src/commerce_order/services/reviews.py), [`models/reviews.py`](../../apps/order-service/src/commerce_order/models/reviews.py).

## 2. Hỏi đáp sản phẩm

CUSTOMER đăng nhập được hỏi sản phẩm đang bán; Order kiểm tra Catalog trước khi lưu. Không yêu cầu đã mua như review. Câu hỏi dài 1–500 ký tự; câu trả lời admin 1–2.000 ký tự.

Trang công khai chỉ hiển thị câu **đã trả lời và không ẩn**. Khách xem được câu của mình, kể cả đang chờ hoặc bị ẩn. Mỗi khách tối đa 3 câu chưa trả lời, không ẩn trên một sản phẩm; thao tác thêm dùng khóa để tránh gửi đồng thời vượt giới hạn.

Admin lọc PENDING/ANSWERED/HIDDEN, trả lời/cập nhật trả lời, ẩn/hiện. Snapshot tên sản phẩm và tên tác giả rút gọn được lưu cùng câu hỏi. Nguồn: [`services/questions.py`](../../apps/order-service/src/commerce_order/services/questions.py).

## 3. Báo cáo doanh thu

Chỉ ADMIN đọc được. Báo cáo tính các đơn **COMPLETED**, theo `completed_at` quy đổi ngày Việt Nam (`Asia/Ho_Chi_Minh`), không dùng ngày tạo đơn hay thời điểm Payment báo thành công.

| Chỉ tiêu | Cách hiểu |
| --- | --- |
| Doanh thu | Tổng `totalAmount` của đơn hoàn tất: hàng − giảm + ship |
| Tiền hàng / giảm / ship | Tổng riêng từng phần của các đơn trong khoảng |
| Số đơn / số sản phẩm | Đếm đơn hoàn tất / tổng quantity |
| Giá trị trung bình đơn | Doanh thu chia số đơn, lấy phần nguyên VND; không có đơn trả 0 |
| Series | Theo ngày/tháng, có cả kỳ không có đơn với giá trị 0 |
| Top products | Top 10; tiền dòng sản phẩm trước coupon của cả đơn, chưa phân bổ giảm/ship về từng dòng |

`from`/`to` gồm cả hai ngày theo lịch Việt Nam. DAY tối đa 366 ngày, MONTH tối đa 36 tháng; mốc hợp lệ 2000–2100. Không so tổng doanh thu top sản phẩm với doanh thu đơn rồi kết luận sai, vì hai số có cách tính khác nhau.

## 4. Bán chạy và mua kèm

- Bán chạy: đơn COMPLETED trong 30 ngày gần đây, xếp theo quantity; API trả danh sách productId đã xếp hạng, mặc định 8, tối đa 12.
- Mua kèm: sản phẩm xuất hiện cùng nhau trong đơn COMPLETED 180 ngày gần đây. Cặp phải xuất hiện trong ít nhất 2 đơn; mặc định 4, tối đa 8 kết quả.
- Hai API công khai chỉ trả IDs và số ngày cửa sổ, không công khai doanh thu/số lượng. Frontend lấy thông tin hiển thị từ Catalog.

Nguồn báo cáo/gợi ý: [`services/reports.py`](../../apps/order-service/src/commerce_order/services/reports.py).

## 5. Frontend thực hiện thế nào?

| Thành phần | Vai trò |
| --- | --- |
| `order-checkout.tsx` | Giỏ → quote → địa chỉ/coupon/phương thức → xác nhận giá → tạo đơn |
| `order-list.tsx` | Danh sách đơn và bộ lọc/phân trang |
| `order-detail.tsx` | Snapshot, trạng thái, timeline, action hợp lệ và polling |
| `order-payos.tsx` | Đọc đơn, lấy thông tin giao dịch/QR từ Payment và chờ kết quả |
| `order-track.tsx` | Tra cứu mã đơn + điện thoại không cần đăng nhập |
| `order-session.tsx` | Nối phiên người dùng vào giao diện Order |
| `lib/orders.ts` | Kiểu/parse dữ liệu, tiền, validation, tạo payload và thông báo lỗi |
| `lib/order-intent.ts` | Lưu ý định đang chờ và retry cùng key/body; thao tác giỏ |

Các file component nằm trong [`apps/web/src/components`](../../apps/web/src/components), thư viện trong [`apps/web/src/lib`](../../apps/web/src/lib).

Sau khi tạo COD/mô phỏng, web tới chi tiết đơn; PAYOS tới `/orders/{id}/pay`. Màn hình payOS không tự kết luận đã trả tiền từ việc mở link/QR: nó đọc Order, rồi lấy Payment khi có `paymentId`, kiểm tra giao dịch thuộc đúng đơn. Tiến trình Order vẫn theo event từ Payment.

Chi tiết đơn đọc `allowedActions`, gửi action với key và đọc lại trạng thái. Polling khi tiến trình còn cần theo dõi; không coi response action là toàn bộ trạng thái cuối. Logic giỏ/pending dùng sessionStorage, giới hạn 50 dòng và 999 mỗi dòng; đây không thay thế kiểm tra backend.

## 6. Ranh giới cần nhớ khi sửa UI

UI có thể kiểm tra nhanh input và hiển thị lỗi, nhưng tổng tiền, quyền và chuyển trạng thái phải được server quyết định. Không hiển thị “đã hủy” khi mới CANCELLING, “đã thu COD” khi chỉ bấm nút complete, hoặc “đã thanh toán” khi mới tạo link payOS.
