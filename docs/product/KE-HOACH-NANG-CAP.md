# Kế hoạch nâng cấp

Danh sách để theo dõi việc gì đã làm, việc gì chưa. Mục tiêu là đưa website gần với các trang bán đồ công nghệ đang chạy ở Việt Nam (GearVN, Phong Vũ, CellphoneS, FPT Shop, Thế Giới Di Động). Chi tiết từng mục sẽ bàn khi bắt đầu làm.

Ký hiệu: `[ ]` chưa làm · `[~]` đang làm · `[x]` xong (ghi số PR).
Độ khó: **T** thấp · **TB** trung bình · **C** cao.

## Đợt 1: Nên làm trước

- [x] **Quên mật khẩu** (T, #75, #76): gửi link đặt lại qua email, link có hạn dùng và chỉ dùng được một lần.
- [x] **Giá gốc / giá giảm** (T, #77): hiện giá gạch ngang và phần trăm giảm.
- [x] **Mã giảm giá** (TB, #80): admin tạo mã; khách nhập khi đặt hàng; có giới hạn lượt dùng và hạn dùng.
- [x] **Sổ địa chỉ, chọn Tỉnh → Phường/Xã** (TB, #81): lưu tối đa 10 địa chỉ, chọn một địa chỉ mặc định; đơn bắt buộc chọn tỉnh/thành và phường/xã theo danh mục từ 1/7/2025.
- [x] **Phí ship theo vùng** (TB, #82): cùng tỉnh, cùng miền, khác miền so với tỉnh của cửa hàng; miễn phí từ một mức tiền hàng.
- [x] **Đánh giá sản phẩm** (TB, #83): chỉ người đã mua mới đánh giá được; điểm sao trung bình hiện ở thẻ sản phẩm.
- [x] **SEO** (T, #84): đường dẫn sản phẩm đọc được, thẻ meta, sitemap, dữ liệu Product schema.
- [x] **Báo cáo doanh thu** (TB, #85): doanh thu theo ngày/tháng và sản phẩm bán chạy trong khu admin.

## Đợt 2: Làm trang giống thật hơn

- [x] **Trang chủ bán hàng** (T, #86): banner, sản phẩm nổi bật, bán chạy, đã xem gần đây.
- [x] **Bảng thông số, lọc theo thông số** (TB, #87): DPI, kiểu kết nối, hãng.
- [x] **Sản phẩm liên quan / mua kèm** (T, #88).
- [x] **Hỏi đáp dưới sản phẩm** (TB, #89).
- [x] **Tra cứu đơn không cần đăng nhập** (T, #90): bằng số điện thoại và mã đơn. Trang `/track`; sai mã hay sai số trả lời như nhau; 5 lần sai mỗi mã trong 15 phút thì chặn; không lộ địa chỉ, số điện thoại (DEC-32).
- [x] **Xác minh email khi đăng ký** (T, #91): link trong email, hết hạn 24 giờ, gửi lại được; chưa xác minh thì không đặt được đơn (Order trả `EMAIL_NOT_VERIFIED`); Google, đặt lại mật khẩu và ADMIN xác nhận hộ cũng tính là đã xác minh; tài khoản cũ coi như đã xác minh (DEC-33).
- [x] **Nút chat Zalo / Messenger** (T, #92): nút nổi ở khu bán hàng mở `zalo.me` / `m.me` ở tab mới; cấu hình bằng `ZALO_CHAT`, `MESSENGER_PAGE`; không tải script bên ngoài (DEC-34).
- [x] **Trang chính sách**: điều khoản, bảo mật, đổi trả, giao hàng; xin đồng ý xử lý dữ liệu cá nhân (T, #93). Bốn trang `/policies/*` song ngữ; ô đồng ý bắt buộc khi đăng ký, Identity lưu thời điểm và phiên bản; tài khoản cũ được hỏi ở trang Tài khoản (DEC-35). Nội dung đổi trả, thời gian giao là bản nháp, cần chủ cửa hàng duyệt.

## Đợt 3: Lớn, chỉ làm khi còn thời gian

- [ ] **Biến thể sản phẩm** (C): màu, switch, phiên bản; phải sửa Catalog, Inventory và Order.
- [ ] **Flash sale** (C): giá theo khung giờ, giới hạn số lượng, chịu tải.
- [ ] **VNPay sandbox** (TB): thêm phương thức thẻ / ví.
- [ ] **Nối GHN hoặc GHTK sandbox** (C): tính phí ship và tạo vận đơn thật.
- [ ] **Phân quyền nhân viên** (TB): kho, bán hàng, kế toán.
- [ ] **Đổi trả, bảo hành theo serial** (C).
- [ ] **Hóa đơn VAT khi khách yêu cầu** (T): lưu thông tin xuất hóa đơn trên đơn.

## Việc còn treo từ phạm vi hiện tại

- [ ] Kịch bản demo chạy trên hệ thống thật.
- [ ] Test giỏ hàng còn nguyên sau khi đăng nhập (AT-04).
- [ ] Sao lưu, khôi phục các database còn lại và ảnh sản phẩm (AT-26).
- [ ] Thử tay đăng nhập Google thật và payOS `live`.
- [ ] Chọn nơi deploy nếu cần có link công khai.
