# Kế hoạch kiểm thử và nghiệm thu

Đây là kế hoạch. Kết quả chạy thật ở [Báo cáo kiểm thử](BAO-CAO-KIEM-THU.md); chỉ báo cáo đó được kết luận pass/fail. Mã AT dùng chung cho use case và task. Các mã MVP-xx trong tài liệu hệ thống là tiêu chí tổng quát; AT dưới đây chi tiết hóa, không thay đổi ý nghĩa.

## 1. Tầng kiểm thử

Backend FastAPI: pytest + HTTPX; test async dùng AnyIO và quản lý lifespan tài nguyên. Kiểm tra thêm response validation được chuẩn hóa 400, tiền bigint serialize thành chuỗi, JSON camelCase, cookie/CSRF và OpenAPI tương thích contract. Frontend E2E giữ Playwright.

- Unit: tính tiền, transition, điều kiện hủy/thu/hoàn, validation; không mock toàn bộ rồi coi như integration.
- Integration: PostgreSQL thật cho transaction/cạnh tranh; RabbitMQ thật cho outbox/inbox/ack và recovery, môi trường test riêng.
- Contract: payload producer tương thích consumer, OpenAPI request/response và schema message.
- E2E: khách mua, ADMIN xử lý, khách tra cứu/hủy qua trình duyệt.
- Fault/concurrency: dừng đúng điểm, gửi message trùng/cũ và tranh tồn; kiểm tra cả trạng thái DB cuối, không chỉ mã HTTP.

## 2. Dữ liệu mẫu đề xuất

**Môi trường đã chốt:** dev hằng ngày dùng Supabase chung một database/5 schema; FastAPI có thể chạy trên laptop của thành viên. Kiểm chứng dữ liệu tạo từ một máy được máy khác đọc với đúng quyền. Test tự động/reset/fault dùng DB/broker riêng cùng tên schema, không dùng URL dev. Kiểm tra role không truy cập chéo, migration chỉ thay schema mình, pool giới hạn và worker gửi đúng broker dev. Production chưa quyết định; chưa có kết quả kiểm thử Supabase thực tế.

| Fixture | Thiết lập |
| --- | --- |
| CUSTOMER_A, CUSTOMER_B | Hai tài khoản ACTIVE khác nhau |
| ADMIN_A | Quản trị seed riêng; secret không commit |
| USER_DISABLED | Không được login/refresh |
| GOOGLE_STUB | ID Token ký bằng khóa RSA test, JWKS giả qua `httpx.MockTransport`; không gọi Google thật |
| PROD_MOUSE | ACTIVE, 200.000 VND, tồn thực tế 10, giữ 0 |
| PROD_KEYBOARD | ACTIVE, 500.000 VND, tồn 5 |
| PROD_LAST | ACTIVE, 100.000 VND, tồn 1 |
| PROD_ZERO | ACTIVE, tồn 0 |
| PROD_DRAFT / PROD_STOPPED | Không mua mới được |
| Phí ship demo | 30.000 VND, chỉ là fixture test |
| Scenario Payment | SUCCESS, FAILURE, DELAYED_SUCCESS, DELAYED_FAILURE |
| Scenario Refund | SUCCESS, DELAYED_SUCCESS, FAIL_UNTIL_RETRY |

Reset dữ liệu giữa test độc lập. Test song song dùng đơn/SKU/key riêng. Không chạy seed/reset phá dữ liệu demo hoặc dữ liệu thật.

## 3. Ma trận ca kiểm thử

| Mã | Thao tác / tiền điều kiện | Kết quả cần xác minh |
| --- | --- | --- |
| AT-01 | Register hợp lệ, email trùng/chữ hoa, input sai | CUSTOMER duy nhất, mật khẩu hash, lỗi field đúng |
| AT-02 | Login/refresh/logout, reuse token, DISABLED | Quyền đúng, rotate/revoke family, cookie xóa; ghi nhận giới hạn access token còn hạn |
| AT-03 | Browse/filter/page/chi tiết DRAFT | Chỉ ACTIVE; lọc đúng, rỗng rõ, không lộ sản phẩm nội bộ |
| AT-04 | Thêm/sửa/xóa giỏ, login, submit chậm rồi thêm món khác | Giỏ giữ qua login, không giữ tồn, không xóa nhầm dòng mới |
| AT-05 | Đặt COD 2 chuột | Tiền 400000 + 30000; giữ 2; Payment AWAITING_COLLECTION; đơn chờ xác nhận |
| AT-06 | Đặt mô phỏng success/fail/delay | Success tiếp nhận; fail giải phóng rồi hủy; delay vẫn processing, chưa thu lại |
| AT-07 | Khách hủy COD khi chờ | Release và cancel COD xong mới CANCELLED |
| AT-08 | Khách hủy mô phỏng đã trả | Refund đủ 430000, giữ về 0, kết thúc hủy |
| AT-09 | Refund lỗi rồi thử lại, message lặp | CANCELLING/REFUND_PENDING khi lỗi; chỉ một refund thành công |
| AT-10 | A xem đơn B, ADMIN xem, list có processing/rejected | Không lộ đơn B; ADMIN đúng quyền; có dấu vết yêu cầu chưa tiếp nhận |
| AT-11 | CRUD danh mục/hàng/ảnh; giá đổi; SKU trùng | Validate, chặn file sai, ngừng bán không mất snapshot cũ |
| AT-12 | Tồn 10 giữ 3, điều chỉnh xuống 2; adjustment lặp | Từ chối âm khả năng bán; không cộng tồn thêm lần hai |
| AT-13 | Confirm/dispatch lặp | Một commit; tồn và giữ giảm đúng; SHIPPING sau event |
| AT-14 | Complete COD lặp, complete mô phỏng | Thu COD một lần; mô phỏng không thu lại; đã giao và paid mới completed |
| AT-15 | Giao thất bại | Cờ ngoại lệ, chưa complete, không tự hoàn tồn |
| AT-16 | 20 yêu cầu mua PROD_LAST mỗi yêu cầu 1 | Một reservation thành công; available không âm; không gọi Payment cho đơn thiếu hàng |
| AT-17 | Hai dòng, một hết; các command release/commit trùng | Không giữ một phần; không làm counters lệch |
| AT-18 | Cùng key/payload song song; key cũ payload khác | Một orderId, một snapshot; khác hash trả 409 |
| AT-19 | Mất HTTP sau commit; tắt broker rồi bật | Replay cùng key lấy được đơn; outbox còn việc rồi gửi lại |
| AT-20 | Payment commit success rồi chết trước event | Recovery publish kết quả, một lần thu; không tự release do timeout |
| AT-21 | Cancel cạnh tranh confirm/dispatch | Một transition hợp lệ; không RELEASED và COMMITTED cùng reservation |
| AT-22 | Event payment/refund cũ, messageId mới cùng operationId | Không đảo trạng thái, thu/hoàn lần hai; payload khác bị từ chối |
| AT-23 | Giá/phí đổi giữa quote và submit | 409 yêu cầu xác nhận mới; không tạo đơn giá khách chưa chấp nhận |
| AT-24 | Message lỗi schema/version, poison message | Retry phù hợp rồi DLQ; cảnh báo, không báo nghiệp vụ xong |
| AT-25 | Restart Order/Inventory, worker claim hết lease | Phục hồi từ workflow/outbox; không mất việc hoặc làm lại tác dụng |
| AT-26 | Backup DB/ảnh rồi restore môi trường riêng | Đơn, payment, tồn, ảnh và các công việc pending có thể đối chiếu/tiếp tục |
| AT-27 | Đăng nhập Google: token hợp lệ; sai `aud`, sai `iss`, hết hạn, sai `nonce`, `alg` HS256 hoặc none; `state` sai; User DISABLED; email trùng tài khoản cũ | Hợp lệ tạo CUSTOMER ACTIVE và cấp phiên; mọi ca sai trả GOOGLE_AUTH_FAILED, không cấp phiên; email trùng trả ACCOUNT_LINK_REQUIRED, không gộp; kết quả popup/URL không chứa token. Popup với Google thật (COOP, `window.opener`) kiểm riêng bằng tay |
| AT-28 | Liên kết Google: sai mật khẩu; ticket hết hạn hoặc của User khác; email Google lệch hoặc chưa xác minh; `sub` đã gắn User khác; đã có Google identity; hai liên kết cùng `sub` song song | REAUTH_FAILED 403 không kích hoạt refresh; GOOGLE_EMAIL_MISMATCH, GOOGLE_EMAIL_UNVERIFIED, GOOGLE_IDENTITY_TAKEN, GOOGLE_ALREADY_LINKED đúng; chỉ ca hợp lệ tạo một dòng user_identities; song song chỉ một bên thành công |
| AT-29 | Đặt hàng payOS: tạo link, webhook ký sai, webhook khác số tiền, link quá hạn, payOS lỗi tạm thời hoặc từ chối | Chữ ký kiểm trước mọi xử lý; sai chữ ký hoặc sai số tiền không đổi gì; quá hạn thì thanh toán thất bại; lỗi tạm thời được thử lại, từ chối thì thất bại |
| AT-30 | Đơn đổi trạng thái; SMTP lỗi rồi phục hồi; event lặp | Đúng một email mỗi sự kiện; lỗi thì thử lại có backoff; không gửi trùng |
| AT-31 | Admin mở tổng quan và sidebar | Số đơn theo trạng thái khớp dữ liệu; chỉ tài khoản admin xem được |
| AT-32 | Nhập sai mật khẩu nhiều lần từ thiết bị lạ, rồi chủ tài khoản đăng nhập từ thiết bị đã dùng | Thiết bị lạ nhận 429 kèm thời gian chờ; chủ tài khoản không bị khóa theo |
| AT-33 | Mã giảm giá: mã đúng; viết thường có khoảng trắng; không có, đã tắt, chưa bắt đầu, hết hạn, chưa đủ tối thiểu; khách dùng lần hai; hai khách cùng lấy lượt cuối; mức giảm đổi sau quote; đơn có mã bị hủy | Chỉ trừ tiền hàng, tổng = hàng − giảm + phí; mỗi ca sai có mã lỗi riêng, không tạo đơn; song song chỉ một đơn được tạo; mức giảm đổi trả PRICE_CHANGED kèm quote mới; hủy đơn thì mã dùng lại được |
| AT-34 | Sổ địa chỉ: thêm, sửa, xóa, đặt mặc định; thêm địa chỉ thứ 11 (cả hai request cùng lúc); xem/sửa địa chỉ của người khác; tài khoản bị khóa; phường/xã không thuộc tỉnh; phường/xã đã rời danh mục; đặt hàng bằng địa chỉ mặc định, địa chỉ khác và địa chỉ mới có lưu | Luôn đúng một địa chỉ mặc định; địa chỉ thứ 11 trả 409 `ADDRESS_LIMIT_REACHED`, song song vẫn tối đa 10; địa chỉ người khác trả 404; tài khoản khóa trả 403; sai tỉnh/phường trả 400 ở cả Identity và Order; địa chỉ cũ có `current: false` và không được điền sẵn; đơn lưu địa chỉ chữ cùng hai mã; lưu sổ lỗi vẫn đặt được đơn |
| AT-35 | Phí ship theo vùng: xem giá chưa chọn tỉnh; chọn tỉnh cùng tỉnh, cùng miền, khác miền; đổi tỉnh; tiền hàng ngay dưới và đúng mức miễn phí; có mã giảm giá đưa tiền sau giảm xuống dưới mức; đặt đơn với phí của tỉnh khác; tỉnh không tồn tại | Chưa có tỉnh là mức cao nhất và ghi "tạm tính"; mỗi vùng đúng phí cấu hình; đổi tỉnh tự xem giá lại; từ đúng mức thì phí 0, mã giảm giá không làm mất miễn phí; phí khác trả PRICE_CHANGED kèm quote mới và không tạo đơn; tỉnh sai trả 400 |
| AT-36 | Đánh giá sản phẩm: khách chưa có đơn, có đơn đang giao, có đơn bị hủy và có đơn Hoàn thành; viết, viết lại, xóa; số sao 0, 6, 4.5, "5"; nhận xét chỉ khoảng trắng và 1.001 ký tự; khách khác xem; admin ẩn rồi hiện lại; điểm của 100 và 101 sản phẩm; tài khoản admin viết | Chỉ đơn Hoàn thành mới viết được, còn lại 403 `REVIEW_NOT_ALLOWED`; mỗi khách một đánh giá, viết lại thay nội dung; số sao sai và nhận xét quá dài trả 400, nhận xét trắng thành không có; trang công khai không có mã khách; đánh giá ẩn biến khỏi danh sách và điểm nhưng người viết vẫn thấy; trung bình làm tròn 1 chữ số; 101 sản phẩm trả 400; admin bị 403 |
| AT-37 | SEO: mở trang sản phẩm theo slug; theo mã cũ; theo slug cũ sau khi admin đổi slug hai lần; slug của sản phẩm ngừng bán, slug không có, slug sai dạng; tên sản phẩm có `<`; gateway không trả lời server; sitemap, robots.txt | HTML trả về có tên, giá, `title`, mô tả, canonical và JSON-LD `Product` (có điểm sao khi có đánh giá); mã cũ và slug cũ chuyển 308 sang slug hiện tại; ngừng bán, không có và sai dạng trả 404 kèm noindex; JSON-LD không đóng được thẻ script; gateway lỗi thì trang vẫn tải ở trình duyệt và URL đổi sang slug; sitemap có mọi sản phẩm đang bán; robots chặn admin, tài khoản, đặt hàng, đơn và `/api/` |
| AT-46 | Chính sách và đồng ý: mở bốn trang từ chân trang, slug lạ; đăng ký không đánh dấu ô đồng ý, có đánh dấu; gọi API đăng ký thiếu hoặc sai `acceptedPolicyVersion`; tài khoản cũ hoặc Google mở trang Tài khoản và bấm Tôi đồng ý; gọi `privacy-consent` không đăng nhập, sai dạng | Bốn trang hiện đúng nội dung và ngày cập nhật, slug lạ 404, có trong sitemap; form không gửi khi chưa đánh dấu; API thiếu hoặc sai trả 400 và không tạo tài khoản; đăng ký lưu thời điểm và phiên bản; `privacyPolicyVersion` null thì có khung mời, bấm đồng ý thì 204 và khung biến mất; không đăng nhập 401, sai dạng 400 |
| AT-45 | Nút chat: cấu hình cả Zalo và Messenger, chỉ một, không có, giá trị sai dạng (URL, ký tự lạ); mở, đóng bằng Esc; vào khu admin | Có cấu hình thì nút nổi mở được hai link `https://zalo.me/<số>` và `https://m.me/<trang>` ở tab mới với `rel=noopener noreferrer`; thiếu hay sai dạng thì mục đó ẩn, không có mục nào thì không có nút; Esc đóng; khu admin không có nút; trang không tải script bên ngoài |
| AT-44 | Xác minh email: đăng ký (email thật và `example.com`); mở link; mở lại link; link cũ sau khi gửi lại, link sai dạng, hết hạn; gửi lại 4 lần trong giờ; gửi lại khi đã xác minh; đặt đơn khi chưa xác minh; đặt lại mật khẩu khi chưa xác minh; ADMIN và CUSTOMER gọi route xác nhận hộ | Email thật nhận link, `example.com` không nhận; link đúng → `emailVerified: true`, mở lại vẫn 204; link dùng rồi, bị thay, sai dạng, hết hạn cùng 400 `VERIFY_LINK_INVALID`; lần gửi thứ 4 trả 429; đã xác minh trả 409 `EMAIL_ALREADY_VERIFIED`; `POST /orders` chưa xác minh trả 403 `EMAIL_NOT_VERIFIED`, trang Đặt hàng khóa nút; đặt lại mật khẩu thì đã xác minh; CUSTOMER gọi route admin 403, email không có 404 |
| AT-43 | Tra cứu đơn không đăng nhập: đúng mã và số (mã chữ thường, có `#`, số dạng +84); đúng mã sai số; mã không có; body sai dạng; 6 lần sai liên tiếp với một mã rồi nhập đúng; form trống hoặc mã có ký tự lạ | Đúng thì 200 chỉ có trạng thái, lịch sử, sản phẩm, tiền, tên rút gọn (không địa chỉ, số điện thoại, id); sai số và mã không có trả cùng 404; sai dạng 400; sau 5 lần sai trả 429 `RATE_LIMITED` kèm `retryAfterSeconds` kể cả khi số đúng; form báo lỗi mà không gửi request |
| AT-42 | Hỏi đáp: khách chưa đăng nhập; câu hỏi rỗng, 501 ký tự, có khoảng trắng thừa; câu thứ 4 khi 3 câu đang chờ; sản phẩm ngừng bán; Catalog không trả lời; admin lọc chờ trả lời, trả lời, sửa câu trả lời, ẩn; khách khác xem; admin gọi route của khách; khách gọi route admin | Chưa đăng nhập được mời đăng nhập (gateway 401); sai dạng trả 400; câu thứ 4 trả 409 `QUESTION_LIMIT`; ngừng bán 404, Catalog lỗi 503; câu chưa trả lời chỉ người hỏi thấy; đã trả lời hiện công khai kèm cache; câu bị ẩn chỉ người hỏi và admin thấy; không lộ `customerId`; sai vai trò trả 403 |
| AT-41 | Sản phẩm tương tự và mua kèm: sản phẩm cùng danh mục trùng 2, 1, 0 thông số, giá gần và xa; sản phẩm nháp, ngừng bán, khác danh mục; sản phẩm gốc ngừng bán; sản phẩm chung 1 đơn và 2 đơn hoàn thành; đơn đã hủy; đơn hoàn thành 200 ngày trước; `limit` 0, 9, `x`; một sản phẩm có ở cả hai kệ; Order không trả lời | Tương tự xếp theo số thông số trùng rồi giá gần; hàng không bán và khác danh mục không ra; gốc không bán trả 404; mua kèm chỉ có sản phẩm từ 2 đơn COMPLETED trong 180 ngày, chỉ trả id, có cache công khai; limit sai trả 400; sản phẩm không lặp giữa hai kệ; kệ lỗi thì ẩn, trang vẫn hiện |
| AT-40 | Lọc theo thông số: một giá trị; hai giá trị cùng thông số; hai thông số; giá trị có khoảng trắng thừa; khác hoa thường; sản phẩm nháp và ngừng bán có giá trị riêng; `spec=Hãng` (thiếu `:`), 11 lần `spec`; giá trị lọc theo danh mục và khoảng giá; thông số chỉ có một giá trị; khách tick, bỏ nhãn, tải lại, xóa bộ lọc; giá trị lọc không tải được | Đúng "hoặc" trong một thông số, "và" giữa các thông số; khoảng trắng hai đầu được bỏ, khác hoa thường không khớp; hàng không bán không được đếm và không ra; sai dạng trả 400; thông số một giá trị không được đưa ra lọc; địa chỉ trang giữ lựa chọn, về trang 1; lỗi giá trị lọc thì danh sách vẫn hiện |
| AT-39 | Trang chủ: admin bật nổi bật cho một sản phẩm; lọc `featured=true`, `false`, `maybe`; `isFeatured: "true"`; bán chạy với đơn hoàn thành trong và ngoài 30 ngày, đơn đã hủy; `limit` 0, 13, `x`; khách mở hai sản phẩm rồi về trang chủ; id đã xem là sản phẩm ngừng bán hoặc dữ liệu hỏng; Order không trả lời; banner tạm dừng, chọn chấm, rê chuột, giảm chuyển động | Lọc nổi bật đúng, giá trị sai trả 400; bán chạy chỉ trả id của đơn COMPLETED trong 30 ngày, nhiều số lượng trước, kèm cache công khai; limit sai trả 400; kệ đã xem có sản phẩm vừa mở đứng đầu, không có hàng ngừng bán; Order lỗi thì kệ bán chạy ẩn, các kệ khác vẫn hiện; banner không tự chuyển khi bị giữ hoặc giảm chuyển động |
| AT-38 | Báo cáo doanh thu: đơn hoàn thành lúc 23:59 và 00:00 giờ Việt Nam; đơn đã hủy và đơn đang giao trong khoảng; ngày không có đơn; xem theo tháng; khoảng không có đơn nào; `to` trước `from`, 367 ngày, 37 tháng, năm 1990, `groupBy=WEEK`, thiếu `from`; khách gọi báo cáo | Hai đơn sát nửa đêm rơi vào hai ngày khác nhau; chỉ đơn COMPLETED được tính; ngày trống có giá trị 0; tổng = tiền hàng − giảm giá + phí giao; bán chạy xếp theo số lượng; khoảng trống trả trung bình 0 và danh sách bán chạy rỗng; khoảng sai trả 400; khách bị 403 |

## 4. Kiểm tra bất biến sau các test lỗi

`0 <= reserved <= on_hand`; tổng reservation RESERVED khớp reserved counter; COMMITTED không bị RELEASED sau đó; một payment/order; một refund/payment trong MVP; đơn CANCELLED không còn hàng đang giữ và không còn nghĩa vụ tiền chưa xử lý. Không có Order COMPLETED với Payment chưa SUCCEEDED. Snapshot tiền bằng tổng dòng − giảm giá + phí, và giảm giá không lớn hơn tổng dòng.

Các kiểm tra trên cần chạy trong trạng thái đã ổn định hoặc đối chiếu tiến trình còn chạy; không kết luận sai chỉ vì đọc giữa hai transaction ở hai service.

## 5. Ghi bằng chứng và điều kiện release

Mỗi lần chạy ghi mã test, commit, cấu hình môi trường, fixture, thao tác, expected/actual, pass/fail, log orderId/paymentId/operationId và issue nếu lỗi. Lần chạy gần nhất: [Báo cáo kiểm thử](BAO-CAO-KIEM-THU.md).

Release demo cần các luồng cốt lõi pass và không còn lỗi mất dữ liệu, vượt tồn, thu/hoàn trùng hoặc lộ quyền. Lỗi nhỏ giao diện có thể được ghi giới hạn, không tự đổi test fail thành pass. Load test chỉ báo thông số đã đo trên cấu hình cụ thể, không cam kết microservices nhanh hơn monolith.
