# Đặc tả nghiệp vụ MVP

Phiên bản 0.1 — 24/10/2026. Tham chiếu [sản phẩm](MO-TA-WEBSITE.md), [workflow](../design/THIET-KE-LUONG-XU-LY.md), [API](../contracts/HTTP-API.md). Đây là đề xuất chi tiết hóa phạm vi đã thống nhất.

## 1. Vai trò và quy tắc chung

Khách chưa đăng nhập được xem hàng và dùng giỏ trên cùng trình duyệt. CUSTOMER đặt và xem đơn của mình. ADMIN quản lý sản phẩm/tồn/đơn; tài khoản ADMIN cấp sẵn, không có đăng ký công khai.

| Mã | Quy tắc |
| --- | --- |
| BR-01 | Giá do Catalog cung cấp; Order tính tổng. Không dùng tổng tiền từ client |
| BR-02 | Chỉ ACTIVE được đặt. Giỏ không giữ tồn; giữ tất cả dòng hoặc không dòng nào |
| BR-03 | Snapshot SKU, tên, giá, địa chỉ và phí tại lần xác nhận đặt; đơn cũ không đổi theo Catalog |
| BR-04 | Một đơn có một payment record. Không thử thanh toán FAILED lại trên cùng đơn trong MVP |
| BR-05 | Khách chỉ hủy AWAITING_CONFIRMATION; ADMIN hủy thêm PREPARING, luôn có lý do |
| BR-06 | Không hủy khi thanh toán đang PENDING. Trạng thái CANCELLING phải chặn xác nhận/giao |
| BR-07 | Chỉ CANCELLED sau giải phóng hàng và hủy nghĩa vụ COD/hoàn tiền nếu cần |
| BR-08 | Timeout chưa chứng minh thất bại. Tra cứu cùng orderId/paymentId, không tạo lần thu mới |
| BR-09 | available = on_hand − reserved; giữ, giải phóng, xuất và thu/hoàn chỉ một lần |
| BR-10 | Đã giao + Payment xác nhận SUCCEEDED mới COMPLETED. Thanh toán không có nghĩa đã giao |
| BR-11 | Một kho, VND, phí ship theo vùng (cùng tỉnh, cùng miền, khác miền) và miễn phí từ một mức tiền hàng, cấu hình server (DEC-24). Hoàn mô phỏng toàn bộ gồm phí ship trước giao |
| BR-12 | Giao thất bại đánh dấu cần xử lý; không tự hoàn tồn trước khi kiểm nhận hàng thực tế |

Đầu vào đề xuất: tên 1–150 ký tự sau trim, điện thoại 8–15 chữ số và dấu `+` đầu nếu có, địa chỉ gồm tỉnh/thành và phường/xã chọn từ danh mục cộng số nhà, tên đường 3–300 ký tự (DEC-23), ghi chú/lý do tối đa 1.000. Mật khẩu 10–128 ký tự. Tối đa 50 SKU/đơn, số lượng mỗi SKU 1–999; đây là giới hạn sản phẩm để nhóm review, không cam kết hiệu năng. Chặn payload trùng SKU thay vì tự gộp âm thầm khi checkout.

## 2. Danh mục use case

| Mã | Tên | Vai trò | Màn hình | Test chính |
| --- | --- | --- | --- | --- |
| UC-ID-01 | Đăng ký | Khách | UI-04 | AT-01 |
| UC-ID-02 | Đăng nhập/refresh/logout | Khách, ADMIN | UI-04 | AT-02 |
| UC-ID-03 | Đăng nhập bằng Google | Khách | UI-04 | AT-27 |
| UC-ID-04 | Liên kết tài khoản Google | CUSTOMER, ADMIN | UI-09 | AT-28 |
| UC-CAT-01 | Tìm/xem hàng | Mọi người | UI-01, UI-02 | AT-03 |
| UC-CART-01 | Quản lý giỏ | Khách | UI-03 | AT-04 |
| UC-ORD-01 | Đặt COD | CUSTOMER | UI-05, UI-06 | AT-05 |
| UC-ORD-02 | Đặt thanh toán mô phỏng | CUSTOMER | UI-05, UI-06 | AT-06 |
| UC-ORD-03 | Hủy đơn | Chủ đơn, ADMIN | UI-08, UI-A05 | AT-07–09 |
| UC-ORD-04 | Tra cứu đơn | Chủ đơn, ADMIN | UI-07, UI-08 | AT-10 |
| UC-ADM-01 | Quản lý danh mục/sản phẩm | ADMIN | UI-A02, UI-A03 | AT-11 |
| UC-INV-01 | Khởi tạo/nhập/điều chỉnh kho | ADMIN | UI-A04 | AT-12 |
| UC-ADM-02 | Xác nhận/bàn giao | ADMIN | UI-A05 | AT-13 |
| UC-ADM-03 | Hoàn thành/thu COD | ADMIN | UI-A05 | AT-14 |
| UC-ADM-04 | Ghi ngoại lệ giao hàng | ADMIN | UI-A05 | AT-15 |
| UC-ORD-05 | Đặt chuyển khoản payOS (thêm sau MVP) | CUSTOMER | UI-05, trang mã QR | AT-29 |
| UC-NOTI-01 | Email trạng thái đơn (thêm sau MVP) | Hệ thống → khách | Email | AT-30 |
| UC-ADM-05 | Tổng quan quản trị (thêm sau MVP) | ADMIN | UI-A01 | AT-31 |
| UC-ID-05 | Giới hạn đăng nhập/đăng ký sai (thêm sau MVP) | Mọi người | UI-04 | AT-32 |
| UC-ORD-06 | Mã giảm giá (thêm sau MVP) | CUSTOMER, ADMIN | UI-05, trang Mã giảm giá của admin | AT-33 |
| UC-ID-06 | Sổ địa chỉ, chọn Tỉnh → Phường/Xã (thêm sau MVP) | CUSTOMER | UI-05, trang Tài khoản | AT-34 |
| UC-ID-07 | Xác minh email khi đăng ký (thêm sau MVP) | CUSTOMER; ADMIN xác nhận hộ | UI-04, UI-05, trang Tài khoản, `/verify-email` | AT-44 |
| UC-ID-08 | Trang chính sách, đồng ý xử lý dữ liệu cá nhân (thêm sau MVP) | Mọi người xem; CUSTOMER đồng ý | Chân trang, `/policies`, UI-04, trang Tài khoản | AT-46 |
| UC-ORD-07 | Phí ship theo vùng (thêm sau MVP) | CUSTOMER | UI-05 | AT-35 |
| UC-ORD-08 | Đánh giá sản phẩm đã mua (thêm sau MVP) | Mọi người xem; CUSTOMER viết; ADMIN ẩn/hiện | UI-02, UI-03, trang Đánh giá của admin | AT-36 |
| UC-ORD-09 | Tra cứu đơn không cần đăng nhập (thêm sau MVP) | Khách vãng lai có mã đơn và số điện thoại | Trang `/track` | AT-43 |
| UC-ADM-06 | Báo cáo doanh thu (thêm sau MVP) | ADMIN | Trang Báo cáo của admin | AT-38 |
| UC-CAT-02 | Trang chủ bán hàng (thêm sau MVP) | Mọi người xem; ADMIN chọn hàng nổi bật | UI-01, form sản phẩm của admin | AT-39 |
| UC-CAT-03 | Lọc theo thông số (thêm sau MVP) | Mọi người | UI-01, UI-02 | AT-40 |
| UC-CAT-04 | Sản phẩm tương tự và mua kèm (thêm sau MVP) | Mọi người | UI-02 | AT-41 |
| UC-CAT-05 | Hỏi đáp dưới sản phẩm (thêm sau MVP) | Mọi người xem; CUSTOMER hỏi; ADMIN trả lời, ẩn | UI-02, trang Hỏi đáp của admin | AT-42 |

## 3. Đặc tả từng use case

### UC-ID-01 — Đăng ký

**Điều kiện:** chưa có email tương ứng. **Đầu vào:** họ tên, email, mật khẩu. Chuẩn hóa email, kiểm tra định dạng và độ dài, tạo CUSTOMER ACTIVE, băm mật khẩu. **Kết quả:** tài khoản tạo thành công, chuyển đăng nhập; không tự tạo ADMIN. Email trùng trả xung đột, lỗi validation chỉ rõ field; không lưu bản ghi dang dở hoặc mật khẩu trong log. Nghiệm thu AT-01.

### UC-ID-07 — Xác minh email khi đăng ký

Đăng ký xong (UC-ID-01), Identity gửi email có link xác minh tới địa chỉ vừa đăng ký, bằng ngôn ngữ của trang. Khách mở link (`/verify-email`), email được đánh dấu đã xác minh; mở lại link cũ của tài khoản đã xác minh vẫn báo thành công. Link chỉ dùng được khi là link mới nhất, chưa dùng và chưa quá 24 giờ; mọi lỗi khác báo chung "link không hợp lệ". Khi chưa xác minh, khách vẫn xem hàng, giỏ hàng và báo giá, nhưng không đặt được đơn: trang Đặt hàng hiện thông báo và khóa nút; nếu vẫn gửi, Order trả `EMAIL_NOT_VERIFIED`. Khách bấm "Gửi lại email xác minh" ở trang Tài khoản hoặc Đặt hàng (chung giới hạn 3 email mỗi giờ với quên mật khẩu). Email được coi là đã xác minh khi đăng ký bằng Google, liên kết Google cùng email, đặt lại mật khẩu thành công, hoặc ADMIN xác nhận hộ khi khách liên hệ cửa hàng. Tài khoản có từ trước được coi là đã xác minh. AT-44.

### UC-ID-08 — Trang chính sách và đồng ý xử lý dữ liệu cá nhân

Mọi người đọc được Điều khoản sử dụng, Chính sách bảo mật, Đổi trả và Giao hàng từ chân trang. Khi đăng ký, khách phải tự đánh dấu ô đồng ý với Điều khoản và Chính sách bảo mật (không đánh dấu sẵn); thiếu thì form báo lỗi và không gửi. Identity lưu thời điểm và phiên bản chính sách. Tài khoản chưa từng đồng ý (có từ trước, hoặc tạo bằng Google) được mời đồng ý ở trang Tài khoản; việc mua hàng không bị chặn. Các yêu cầu khác theo Nghị định 13/2023/NĐ-CP (xem, sửa, xóa, rút lại đồng ý) gửi cho cửa hàng qua kênh liên hệ, xử lý thủ công. AT-46.

### UC-ID-02 — Đăng nhập và phiên

Nhập email/mật khẩu → kiểm tra ACTIVE → cấp access token và refresh cookie. Lỗi đăng nhập có thông báo chung, không tiết lộ mật khẩu/email nào sai. Frontend refresh một lần khi access token hết hạn; nhiều request đồng thời dùng chung một lần refresh. Token cũ được rotate và phát hiện tái sử dụng theo family. Logout thu hồi refresh session và xóa cookie; access token đã cấp còn hiệu lực đến hạn nếu chưa bổ sung thu hồi. DISABLED không được đăng nhập/refresh. AT-02.

### UC-ID-03 — Đăng nhập bằng Google

Khách chọn đăng nhập bằng Google (popup, dự phòng điều hướng cả trang). Identity xác minh ID Token (chữ ký, `iss`, `aud`, hạn, `nonce`, `email_verified`), tìm User theo Google `sub`, hoặc tạo CUSTOMER ACTIVE nếu chưa có và email chưa thuộc tài khoản nào; không bao giờ tạo ADMIN. Họ tên lấy từ Google, thiếu thì dùng phần trước `@` của email. Thành công thì Identity cấp access token và refresh cookie của hệ thống như UC-ID-02; Google token không được lưu và không dùng làm token hệ thống; kết quả báo về trang không chứa token. Email Google trùng tài khoản đã có (chưa liên kết) không cấp phiên và không tự gộp: báo `ACCOUNT_LINK_REQUIRED`, người dùng đăng nhập bằng mật khẩu rồi làm UC-ID-04. Mọi lỗi xác minh và User DISABLED dùng một thông báo chung. Đặc tả kênh kết quả: mục 5A của [HTTP-API.md](../contracts/HTTP-API.md). AT-27.

### UC-ID-04 — Liên kết tài khoản Google

**Điều kiện:** đã đăng nhập, User chưa có Google identity (MVP tối đa một). Người dùng nhập lại mật khẩu; sai mật khẩu hoặc tài khoản không có mật khẩu thì `REAUTH_FAILED`. Sau đó đăng nhập Google; chỉ liên kết khi email Google đã xác minh và khớp email nội bộ, và Google `sub` chưa gắn User khác. Không có hủy liên kết trong MVP. Tài khoản chỉ có Google chưa đặt được mật khẩu và đăng ký chưa xác minh email: hoãn khỏi MVP. AT-28.

### UC-CAT-01 — Tìm và xem hàng

Xem danh sách ACTIVE, tìm tên, lọc danh mục/giá, sắp xếp, phân trang → mở chi tiết. Không kết quả hiển thị rỗng; không lấy được tồn hiển thị chưa xác định, không giả định còn hàng. Giá/tồn có thể thay đổi trước checkout. Khách không đọc sản phẩm DRAFT/ngừng bán qua API công khai. AT-03.

Địa chỉ chi tiết là `/products/{slug}`, ví dụ `/products/chuot-logitech-g102` (DEC-26). Link cũ theo mã sản phẩm hoặc theo slug trước khi admin đổi vẫn mở đúng sản phẩm và chuyển sang địa chỉ mới. Trang có sẵn tên, giá, mô tả khi tải, nên công cụ tìm kiếm và ứng dụng chia sẻ link đọc được. AT-37.

### UC-CART-01 — Giỏ hàng

Chọn số lượng hợp lệ → thêm SKU; thêm lại cộng số lượng trong giới hạn → sửa/xóa → tính tiền tham khảo. Lưu cùng trình duyệt, không đồng bộ thiết bị, giữ qua đăng nhập. Giỏ không chứa địa chỉ hoặc dữ liệu thanh toán nhạy cảm. Chỉ xóa các dòng của snapshot checkout khi đơn tiếp nhận; mặt hàng được thêm mới trong lúc chờ không bị xóa theo. Tạo đơn bị từ chối giữ nguyên giỏ. AT-04.

### UC-ORD-01 — Đặt COD

**Trước:** CUSTOMER, giỏ hợp lệ, đủ thông tin nhận hàng. **Luồng:**

1. Tải báo giá checkout gồm giá hiện tại và phí ship; khách đọc và xác nhận.
2. Gửi giỏ, giá đã xác nhận, phí đã xác nhận, địa chỉ, COD và Idempotency-Key.
3. Kiểm tra giá lại; khác giá/phí thì trả PRICE_CHANGED, chưa tiếp nhận và yêu cầu xác nhận lại với key mới.
4. Tạo PROCESSING cùng mã tra cứu; giữ đủ hàng; tạo nghĩa vụ COD trong Payment.
5. Sau StockReserved và PaymentInitialized, chuyển AWAITING_CONFIRMATION.

**Ngoại lệ:** thiếu hàng → REJECTED, không giữ sót; dependency đọc giá lỗi trước tiếp nhận → báo lỗi có thể thử lại; đã tiếp nhận mà chưa rõ kết quả → hiển thị đang xử lý và tra cứu, gửi lại cùng key. Không tự tạo key mới khi timeout. AT-05, AT-16–19.

### UC-ORD-02 — Đặt thanh toán mô phỏng

Giống UC-ORD-01 đến giữ hàng, sau đó ProcessPayment. SUCCESS → AWAITING_CONFIRMATION. FAILURE xác định → giải phóng hàng → CANCELLED với lý do PAYMENT_FAILED. DELAYED vẫn PROCESSING/PENDING, polling và đối chiếu; không tự giải phóng hàng. Không đủ hàng thì không gọi Payment. Chế độ demo do ADMIN cấu hình; khách không được truyền kết quả thành công vào checkout. Không nhập thẻ thật. AT-06, AT-18–20.

### UC-ORD-03 — Hủy đơn

**Trước:** chủ đơn ở AWAITING_CONFIRMATION hoặc ADMIN ở trạng thái đó/PREPARING; lý do không rỗng. Order khóa chuyển trạng thái → CANCELLING → yêu cầu giải phóng reservation và CancelCodPayment hoặc RefundPayment. Chỉ CANCELLED khi hai nhánh hoàn tất. Refund lỗi giữ đang hủy, cờ cần xử lý; tiếp tục cùng operationId. Đơn đã hủy trả trạng thái hiện tại, không bù trừ lần nữa. Nếu xác nhận/giao thắng cạnh tranh trước, trả ORDER_STATE_CONFLICT và cập nhật giao diện. AT-07–09, AT-21.

### UC-ORD-04 — Tra cứu đơn

Khách xem danh sách chỉ của mình, lọc trạng thái, mở snapshot và lịch sử; ADMIN có danh sách chung. Cả PROCESSING/REJECTED đều có thể tra cứu để không mất dấu yêu cầu. Truy cập đơn người khác trả 404 để không tiết lộ tồn tại đơn. Không trả địa chỉ khách khác, token, payload message hoặc lỗi nội bộ. AT-10.

### UC-ADM-01 — Danh mục và sản phẩm

ADMIN thêm danh mục, tạo DRAFT với SKU duy nhất, sửa tên/giá/ảnh, ACTIVE/ngừng bán. Giá không âm, VND, ảnh kiểm tra trước lưu. SKU và slug duy nhất; không đổi SKU sau tạo trong MVP. Ẩn danh mục chỉ ẩn điều hướng, không tự ngừng bán sản phẩm. Không xóa lịch sử đã mua. Tạo sản phẩm chưa tạo hàng trong kho: tiếp tục UC-INV-01; thiếu stock_item coi có thể bán 0. AT-11.

### UC-INV-01 — Quản lý kho

ADMIN chọn sản phẩm Catalog hợp lệ → khởi tạo stock_item với tồn 0 → nhập/điều chỉnh bằng delta và lý do. Trước/ sau đều phải on_hand >= reserved >= 0. Lưu operationId, actor, movement và kết quả; gửi lại không cộng thêm. Hai chỉnh sửa cạnh tranh phải phát hiện version cũ. Không chỉnh số reserved trực tiếp. AT-12.

### UC-ADM-02 — Xác nhận và bàn giao

AWAITING_CONFIRMATION → xác nhận → PREPARING, không giữ lần nữa. Bàn giao: đặt workflow DISPATCH đang chạy, chặn hủy đồng thời, gửi CommitStock; chỉ SHIPPING sau StockCommitted. Gửi lại bàn giao không xuất thêm. Không được bàn giao khi chưa đủ điều kiện thanh toán (COD đã tạo hoặc mô phỏng SUCCEEDED). AT-13, AT-21.

### UC-ADM-03 — Hoàn thành

**Trước:** SHIPPING. Mô phỏng đã trả: ADMIN xác nhận giao thành công → COMPLETED. COD: phải xác nhận đã giao và đã thu đủ tiền → RecordCodCollection → CodCollected → COMPLETED. Chưa có event thì hiển thị đang hoàn tất; không tự sửa Payment DB. Gửi lặp chỉ thu một lần. AT-14.

### UC-ADM-04 — Ngoại lệ giao hàng

ADMIN ghi lý do giao không thành công/thiếu thông tin bằng note, đánh requires_attention. Giữ SHIPPING; không báo COMPLETED, không tự hoàn tiền/hoàn tồn. Quy trình nhận lại hàng và đổi trả sau giao ngoài MVP, phải hiển thị rõ giới hạn này trong demo. AT-15.

### UC-ORD-05 — Đặt chuyển khoản payOS

Giống UC-ORD-01 đến giữ hàng, sau đó Payment tạo link payOS (chế độ `stub` mặc định, `live` khi cửa hàng có tài khoản). Đơn ở PROCESSING/PENDING; khách mở trang mã VietQR. Webhook payOS có chữ ký HMAC đúng và đúng số tiền → payment SUCCEEDED → AWAITING_CONFIRMATION. Sai chữ ký trả 401; sai số tiền trả 409 và giữ PENDING để người kiểm tra. Hết hạn link cộng thời gian chờ webhook muộn → PAYOS_LINK_EXPIRED → giải phóng hàng → CANCELLED. payOS lỗi tạm thời thì thử lại, không hủy đơn. Đơn đã trả không có thao tác hủy vì payOS không có API hoàn tiền. AT-29.

### UC-NOTI-01 — Email trạng thái đơn

Mỗi lần đơn sang chờ xác nhận, đã xác nhận, đang giao, đã giao, đã hủy hoặc bị từ chối, notification-service gửi một email tới email tài khoản khách, theo ngôn ngữ khách dùng khi đặt. Mỗi trạng thái của một đơn chỉ gửi một lần, kể cả khi message lặp hoặc hai worker chạy song song. SMTP lỗi thì thử lại giãn dần, quá số lần thì đánh FAILED; lỗi gửi email không ảnh hưởng đơn. AT-30.

### UC-ADM-05 — Tổng quan quản trị

ADMIN vào `/admin` thấy số đơn chờ xác nhận, cần xử lý, chuẩn bị hàng, đang giao và số mặt hàng sắp hết; mỗi thẻ mở danh sách đã lọc. Số đơn theo trạng thái lấy từ `GET /admin/orders/summary`. Order hoặc Inventory lỗi thì phần của service đó báo lỗi, phần còn lại vẫn hiện. Người không phải ADMIN không thấy sidebar quản trị. AT-31.

### UC-ID-05 — Giới hạn đăng nhập và đăng ký sai

Đăng nhập sai quá 10 lần trong 15 phút, đăng ký quá 5 lần trong 1 giờ cho một email trả 429 kèm số giây phải chờ; web hiện "thử lại sau N phút". Trình duyệt đã từng đăng nhập thành công có bộ đếm riêng (cookie `loginDevice`), nên người khác cố đoán mật khẩu không khóa được chủ tài khoản trên trình duyệt quen. `GET /users/me` không bao giờ bị giới hạn. AT-32.

### UC-ORD-06 — Mã giảm giá

ADMIN tạo mã ở `/admin/coupons`. Mã giảm theo % (có thể đặt mức giảm tối đa) hoặc giảm một số tiền, kèm tiền hàng tối thiểu, thời điểm hết hạn, tổng lượt dùng và số lượt mỗi khách (mặc định 1). ADMIN có thể tắt hoặc bật lại mã. Khách nhập mã ở trang đặt hàng, không phân biệt hoa thường. Bảng giá hiện dòng "Giảm giá (MÃ)", và tổng tiền đã trừ phần giảm. Mã chỉ trừ vào tiền hàng, không trừ phí giao. Mã không dùng được thì web nói rõ lý do: không có hoặc đã tắt, hết hạn, đơn chưa đủ tối thiểu (kèm số tiền), hết lượt, khách đã dùng. Bảng giá giữ nguyên như trước khi nhập mã. Lúc bấm đặt hàng, Order kiểm tra lại mã. Nếu mã vừa hết lượt thì đơn không được tạo; web bỏ mã và yêu cầu xem lại giá. Đơn bị hủy hoặc bị từ chối trả lại lượt dùng. AT-33.

### UC-ID-06 — Sổ địa chỉ và chọn Tỉnh → Phường/Xã

Khi đặt hàng, khách chọn tỉnh/thành, rồi chọn phường/xã thuộc tỉnh đó (gõ để lọc, không cần dấu), rồi nhập số nhà, tên đường. Danh mục là hai cấp áp dụng từ 1/7/2025: 34 tỉnh/thành, 3.321 phường/xã/đặc khu. Đơn lưu địa chỉ đầy đủ dạng chữ và mã tỉnh, mã phường/xã. Ở trang Tài khoản, khách lưu tối đa 10 địa chỉ, sửa, xóa và chọn một địa chỉ mặc định. Trang đặt hàng điền sẵn địa chỉ mặc định, cho chọn địa chỉ khác trong sổ, hoặc nhập địa chỉ mới và tick "Lưu vào sổ địa chỉ". Lưu thất bại thì đơn vẫn được đặt. Sửa hay xóa địa chỉ trong sổ không đổi đơn đã đặt. Địa chỉ có phường/xã không còn trong danh mục được đánh dấu "cần sửa" và không được điền sẵn. Chỉ khách thấy sổ của mình; admin không có sổ và không xem được sổ của khách, chỉ thấy địa chỉ trên đơn. AT-34.

### UC-ORD-07 — Phí ship theo vùng

Phí giao hàng tính theo tỉnh/thành nhận hàng so với tỉnh của cửa hàng: cùng tỉnh, cùng miền (Bắc, Trung, Nam) hoặc khác miền. Chưa chọn tỉnh thì bảng giá ghi "tạm tính" và dùng mức cao nhất. Chọn hoặc đổi tỉnh thì trang tự xem giá lại và ghi vùng cạnh phí. Tiền hàng (trước mã giảm giá) từ mức cấu hình thì miễn phí giao; chưa đủ thì trang ghi "Mua thêm X để được miễn phí giao hàng". Lúc đặt, Order tính lại phí theo tỉnh của người nhận; phí khác với phí khách đã thấy thì đơn không được tạo và khách xem lại bảng giá mới. AT-35.

### UC-ORD-08 — Đánh giá sản phẩm đã mua

Thẻ sản phẩm ở trang chủ và trang danh sách hiện số sao trung bình và số đánh giá; sản phẩm chưa có đánh giá thì không hiện gì. Trang chi tiết có khu "Đánh giá của khách hàng": điểm trung bình, số đánh giá theo từng mức sao và 10 đánh giá mới nhất, bấm "Xem thêm" để tải tiếp. Mỗi đánh giá ghi tên rút gọn của người viết, số sao, ngày và nhận xét. Khách chưa đăng nhập được mời đăng nhập. Khách đã có đơn ở trạng thái Hoàn thành chứa sản phẩm thì chọn 1–5 sao, viết nhận xét không bắt buộc (tối đa 1.000 ký tự) và gửi; sau đó có thể sửa hoặc xóa. Mỗi khách chỉ có một đánh giá cho mỗi sản phẩm. Khách chưa nhận hàng thấy dòng "Bạn có thể đánh giá sau khi nhận được sản phẩm này". ADMIN xem mọi đánh giá ở `/admin/reviews`, lọc đang hiện/đã ẩn, ẩn hoặc hiện lại; không sửa được nội dung. Đánh giá bị ẩn không hiện cho người khác và không tính vào điểm; người viết vẫn thấy kèm thông báo đã bị ẩn. AT-36.

### UC-ADM-06 — Báo cáo doanh thu

ADMIN mở `/admin/reports`, chọn 7 ngày, 30 ngày (mặc định), tháng này, 12 tháng, hoặc tự chọn từ ngày, đến ngày và xem theo ngày hay theo tháng. Trang hiện doanh thu, số đơn hoàn thành, trung bình mỗi đơn, số sản phẩm đã bán, biểu đồ doanh thu từng ngày/tháng (kèm bảng số liệu) và 10 sản phẩm bán chạy. Chỉ đơn đã hoàn thành được tính, vào ngày hoàn thành theo giờ Việt Nam. Khoảng sai (ngày bắt đầu sau ngày kết thúc, quá 366 ngày hoặc 36 tháng) được báo ngay, không gửi đi. Khách không xem được báo cáo. AT-38.

### UC-CAT-02 — Trang chủ bán hàng

Dưới phần giới thiệu, trang chủ có banner ba khuyến mãi tự chuyển mỗi 6 giây; khách bấm chấm để chọn, bấm "Tạm dừng" để dừng; banner đứng yên khi rê chuột, khi đang focus và khi máy đặt giảm chuyển động. Tiếp theo là các kệ: "Nổi bật" (tối đa 8 sản phẩm admin đánh dấu nổi bật ở form sản phẩm), "Bán chạy" (4 sản phẩm bán nhiều nhất trong 30 ngày qua, tính đơn đã hoàn thành), "Bạn đã xem gần đây" (4 sản phẩm khách mở gần nhất trên trình duyệt này), rồi các kệ theo danh mục như trước. Sản phẩm ngừng bán không hiện ở kệ nào. Kệ không có sản phẩm hoặc không tải được thì ẩn. Khách không thấy số lượng đã bán. AT-39.

### UC-CAT-03 — Lọc theo thông số

Trang danh sách có cột "Lọc theo thông số" (điện thoại: gập dưới một nút). Mỗi thông số (ví dụ Hãng, Kết nối, DPI) là một nhóm ô chọn, cạnh mỗi giá trị là số sản phẩm đang bán có giá trị đó trong danh mục, từ khóa và khoảng giá hiện tại. Khách chọn một hay nhiều giá trị: trong một thông số là "hoặc", giữa các thông số là "và". Lựa chọn hiện thành nhãn có nút bỏ, được giữ trên địa chỉ trang (gửi link, tải lại vẫn còn) và đưa về trang 1. Thông số có hơn 6 giá trị hiện 6 giá trị đầu và nút "Xem thêm". Không tải được giá trị lọc thì cột này ẩn, danh sách vẫn dùng được. Trang chi tiết hiện bảng thông số. Admin được gợi ý tên thông số thường dùng để các sản phẩm ghi giống nhau. AT-40.

### UC-CAT-04 — Sản phẩm tương tự và mua kèm

Dưới mô tả và bảng thông số của trang chi tiết có kệ "Thường được mua cùng": tối đa 4 sản phẩm đang bán có mặt cùng sản phẩm này trong ít nhất 2 đơn đã hoàn thành trong 180 ngày qua, nhiều đơn trước. Tiếp theo là kệ "Sản phẩm tương tự": tối đa 4 sản phẩm đang bán cùng danh mục, giống thông số nhất rồi giá gần nhất, không lặp sản phẩm đã có ở kệ trên. Kệ không có sản phẩm hoặc không tải được thì ẩn. Khách không thấy ai mua gì hay mua bao nhiêu. AT-41.

### UC-ORD-09 — Tra cứu đơn không cần đăng nhập

Từ trang chủ hoặc chân trang, khách mở "Tra cứu đơn hàng" (`/track`), nhập mã đơn trong email xác nhận và số điện thoại nhận hàng. Form kiểm tra trước: mã chỉ gồm chữ A–F và số, số điện thoại 8–15 chữ số. Khớp cả hai thì thấy trạng thái, các bước trạng thái theo thời gian, sản phẩm, tiền và phương thức thanh toán, tên người nhận rút gọn; không thấy địa chỉ, số điện thoại hay ghi chú, và không có nút hủy. Sai mã hoặc sai số đều báo "Không tìm thấy đơn với mã và số điện thoại này". Sai 5 lần với một mã trong 15 phút thì mã đó bị chặn đến hết 15 phút. Khách có tài khoản được gợi ý "Xem đơn của tôi". AT-43.

### UC-CAT-05 — Hỏi đáp dưới sản phẩm

Trang chi tiết có khu "Hỏi đáp" dưới phần đánh giá: các câu hỏi đã được cửa hàng trả lời (5 câu đầu, bấm "Xem thêm câu hỏi" để tải tiếp), mỗi câu ghi tên rút gọn người hỏi, ngày hỏi, câu trả lời và ngày trả lời. Khách chưa đăng nhập được mời đăng nhập. Khách đã đăng nhập gõ câu hỏi (tối đa 500 ký tự) và gửi; câu hỏi chỉ hiện cho người khác sau khi cửa hàng trả lời, còn người hỏi thấy ngay ở "Câu hỏi của bạn" kèm "đang chờ trả lời". Mỗi khách có tối đa 3 câu chờ trả lời cho một sản phẩm. Sản phẩm không còn bán thì không nhận câu hỏi. ADMIN mở `/admin/questions`, mặc định thấy các câu chờ trả lời (cũ nhất trước), trả lời hoặc sửa câu trả lời, ẩn hoặc hiện lại; câu bị ẩn không hiện cho khách khác. AT-42.

## 4. Giới hạn và điểm phải review

Đề xuất chi tiết mới: checkout quote không giữ giá/tồn; chỉ lần tạo đơn chốt snapshot. Ngưỡng số dòng/số lượng, độ dài đầu vào, giới hạn ảnh và thời gian cảnh báo tiến trình cần nhóm duyệt. Không thêm khách mua không tài khoản, sửa đơn sau đặt, giao một phần hoặc thanh toán lại cùng đơn vào MVP.
