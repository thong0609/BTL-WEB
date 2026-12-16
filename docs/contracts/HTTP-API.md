# Hợp đồng HTTP và quy ước tích hợp

Phiên bản thiết kế 0.1. [openapi.yaml](openapi.yaml) là cấu trúc máy đọc cho request/response. File này giải thích ngữ nghĩa, quyền và những endpoint còn cần mở rộng khi triển khai. Order/Gateway đã có 12 endpoint Order và test riêng; các service nghiệp vụ khác, auth và tích hợp toàn hệ thống còn chờ triển khai/ghép nhóm.

Cập nhật INV-01: bốn API quản trị kho và routing gateway đã được triển khai;
xem [cách chạy và giới hạn tích hợp](../development/INV-01.md). Các endpoint khác
trong bảng vẫn là contract thiết kế nếu service tương ứng chưa triển khai.

## 1. Quy ước chung

Triển khai backend bằng FastAPI/Python theo quyết định 28/10/2026. Pydantic alias/serializer phải giữ đúng contract camelCase, tiền dạng chuỗi và Error envelope bên dưới. Validation mặc định 422 của FastAPI cần handler chuẩn hóa sang 400 theo hợp đồng; schema tự sinh của service không tự động thay thế OpenAPI public đã thống nhất.

- Public base path: `/api/v1`. Frontend không gọi thẳng database, broker hoặc endpoint internal.
- JSON camelCase, ID UUID, timestamp ISO 8601 UTC, tiền VND là **chuỗi số nguyên** như `"430000"`; số lượng là integer.
- Bearer access token; refresh token trong cookie HttpOnly. ADMIN được kiểm tra tại service, không chỉ ẩn menu.
- Danh sách: `page` từ 1, `pageSize` 1–100 (mặc định 20); phản hồi `{items, page, pageSize, total}`.
- Lỗi: `{code, message, requestId, details?}`. details không chứa stack trace, secret hoặc dữ liệu khách khác.
- 400 đầu vào sai; 401 thiếu/hết phiên; 403 thiếu quyền; 404 không tồn tại/không được thấy tài nguyên; 409 xung đột trạng thái/key/giá; 429 giới hạn yêu cầu; 503 dependency chưa sẵn sàng.
- Header `X-Request-Id` do gateway tạo/chuẩn hóa và truyền nội bộ. Không tin header nhận dạng người dùng từ client.
- `Idempotency-Key` bắt buộc khi tạo đơn, điều chỉnh kho và thao tác đổi trạng thái đơn. Cùng key cùng actor/scope/payload trả cùng tài nguyên/kết quả tiếp nhận; khác payload trả IDEMPOTENCY_CONFLICT. Key lưu cùng command/workflow/history hoặc bảng kỹ thuật tương ứng, không chỉ lưu trong RAM.

Order Step 5 chuẩn hóa hash từ DTO đã validate: items sắp theo productId, UUID/money theo giá trị, text trim theo schema và các optional field có default được đưa về cùng biểu diễn; thứ tự key raw JSON không ảnh hưởng. Thay dữ liệu nghiệp vụ thực tế làm hash khác. Replay tạo đơn trả response tiếp nhận ban đầu, còn trạng thái hiện tại đọc GET; không tự hết hạn/xóa key trong MVP. Xem [chi tiết persistence](../order/step-5.md).

Schema OpenAPI tập trung các API MVP. Security trong OpenAPI thể hiện cần token; vai trò và chủ sở hữu vẫn phải triển khai bằng kiểm tra nghiệp vụ.

## 2. Checkout quote và tạo đơn

`POST /orders/quote`: CUSTOMER gửi `{items:[{productId,quantity}]}`. Order đọc Catalog, tính giá và phí cấu hình. Phản hồi gồm dòng hàng có sku/name/unitPriceAmount/lineTotalAmount/catalogVersion, subtotalAmount, shippingFeeAmount, totalAmount, currency và quotedAt.

Quote không giữ giá hoặc tồn. `POST /orders` gửi snapshot giá khách đã xác nhận:

```json
{
  "items": [{"productId":"11111111-1111-4111-8111-111111111111","quantity":2,"expectedUnitPriceAmount":"200000","expectedCatalogVersion":3}],
  "expectedShippingFeeAmount":"30000",
  "recipient":{"name":"Nguyễn An","phone":"0901234567","provinceCode":"79","wardCode":"26743","streetAddress":"12 Nguyễn Trãi"},
  "paymentMethod":"SIMULATED",
  "note":"Gọi trước khi giao",
  "locale":"vi"
}
```

Người nhận (DEC-23): `provinceCode` (2 chữ số) và `wardCode` (5 chữ số) là mã đơn vị hành chính hai cấp áp dụng từ 1/7/2025 (34 tỉnh/thành, 3.321 phường/xã/đặc khu), `streetAddress` là số nhà, tên đường (3–300 ký tự). Cả ba đều bắt buộc. Phường/xã phải thuộc tỉnh đã chọn; sai thì trả 400 `VALIDATION_ERROR` với field `body.recipient`. Order lưu địa chỉ đầy đủ dạng chữ `"12 Nguyễn Trãi, Phường Bến Thành, Thành phố Hồ Chí Minh"` vào `shipping_address`, cùng hai mã ở `shipping_province_code` và `shipping_ward_code`. Chi tiết đơn trả `recipient: {name, phone, address, provinceCode, wardCode}`; đơn tạo trước thay đổi này có hai mã là `null`. Danh mục đơn vị nằm trong `packages/backend-common/.../data/vn_divisions.json` và bản giống hệt cho web ở `apps/web/public/data/vn-divisions.json`; cập nhật bằng `scripts/update_divisions.py`.

`locale` (`vi` hoặc `en`, không bắt buộc, mặc định `vi`) là ngôn ngữ của email thông báo đơn; web gửi ngôn ngữ trang đang hiển thị. Order lưu ở `orders.customer_locale` và đưa vào event `OrderStatusChanged`. Khi tính hash idempotency, `locale: "vi"` được coi như không gửi, nên key lưu trước khi có field này vẫn replay đúng.

Phí giao hàng theo vùng (DEC-24): quote nhận thêm `provinceCode` (không bắt buộc, phải là một trong 34 tỉnh/thành). Phí lấy theo vùng so với tỉnh của cửa hàng (`SHIPPING_ORIGIN_PROVINCE`, mặc định `79`): cùng tỉnh (`SAME_PROVINCE`), cùng miền Bắc/Trung/Nam (`SAME_REGION`) hoặc khác miền (`OTHER_REGION`). Quote trả `shippingZone` (null khi không gửi tỉnh; phí khi đó là mức cao nhất, nên chọn tỉnh không bao giờ làm phí tăng) và `freeShippingMinSubtotalAmount` (null khi không có ưu đãi). Tiền hàng (`subtotalAmount`, trước mã giảm giá) từ mức này thì phí là `0`; mã giảm giá không làm đổi phí. Khi tạo đơn, Order tính lại phí theo `recipient.provinceCode`; `expectedShippingFeeAmount` khác thì trả `PRICE_CHANGED` kèm quote mới. Cấu hình: `SHIPPING_FEE_SAME_PROVINCE`, `SHIPPING_FEE_SAME_REGION`, `SHIPPING_FEE_OTHER_REGION` (mức nào không đặt thì lấy `SHIPPING_FEE_AMOUNT`) và `FREE_SHIPPING_MIN_SUBTOTAL` (không đặt thì không miễn phí). Không vùng nào có phí thì quote trả 503 như trước.

Mã giảm giá (DEC-22): quote nhận thêm `couponCode` (không bắt buộc). Order bỏ khoảng trắng hai đầu và đổi sang chữ hoa, nên ` sale10 ` là `SALE10`. Mã hợp lệ có 3–32 ký tự A–Z, 0–9, `-`, `_`; sai dạng trả 400 `VALIDATION_ERROR`. Quote luôn có `discountAmount` (chuỗi tiền, `"0"` khi không có mã) và `couponCode` (null khi không có). `totalAmount = subtotalAmount − discountAmount + shippingFeeAmount`: mã chỉ trừ vào tiền hàng, không trừ phí giao và không bao giờ lớn hơn tiền hàng. Giảm theo % làm tròn xuống đồng, có thể giới hạn bởi `maxDiscountAmount`. Tạo đơn gửi lại `couponCode` và `expectedDiscountAmount` (mức giảm khách đã thấy, mặc định `"0"`, khác 0 thì phải có mã). Order khóa dòng mã trong transaction tạo đơn rồi kiểm tra lại. Mức giảm khác thì trả `PRICE_CHANGED` kèm quote mới; mã không còn dùng được thì trả một trong các mã `COUPON_*` ở mục 5. Hai field này được bỏ khỏi hash idempotency khi không có mã, nên key cũ vẫn replay đúng. Đơn lưu `coupon_id`, `coupon_code` và `discount_amount`. Chi tiết đơn có `discountAmount` và `couponCode`. Event `OrderStatusChanged` và số tiền gửi Payment vẫn dùng `totalAmount`, tức là số tiền sau giảm.

Không có customerId, status, amount phải thu hoặc simulationScenario do khách tự chỉ định. Lấy customerId từ phiên. Order kiểm tra giá/phiên bản trước tạo; PRICE_CHANGED trả quote mới để khách xác nhận với key mới. Khi chấp nhận trả 202 `{orderId, orderNumber, status:"PROCESSING"}`. Thiếu tồn được biết sau đó qua workflow và GET chi tiết, không phải 202 bảo đảm mua thành công.

Validation thất bại trước khi tiếp nhận chưa giữ key. Đã tạo order thì replay cùng key trả phản hồi tiếp nhận cũ, GET chi tiết trả trạng thái hiện tại. Key cũ khác payload trả 409. Cùng actor nhưng hai key khác được coi hai yêu cầu mua khác, UI phải tránh tự sinh lại khi timeout.

Triển khai Order Step 7–8 đã có hai POST ở Order/Gateway. PRICE_CHANGED dùng HTTP 409 và quote mới ở `details.quote`, có đủ field Quote như response báo giá; vị trí này đã có code/test và đang chờ frontend/reviewer xác nhận (ORD-OPEN-08). Xem [ví dụ lỗi](../order/step-8.md#3-price_changed-trả-ở-đâu). Không tự tạo đơn theo giá mới khi khách chưa xác nhận.

Caller Catalog đang theo [OpenAPI internal dự thảo](catalog-internal.openapi.yaml), chưa phải API Catalog producer đã triển khai/đồng ý. Theo dự thảo, thiếu sản phẩm hoặc status khác ACTIVE trả 404 NOT_FOUND chung, không trả tên/giá inactive; timeout/lỗi/response sai trả 503 DEPENDENCY_UNAVAILABLE. Phí ship lấy từ SHIPPING_FEE_AMOUNT của server, chưa có giá mặc định; thiếu phí hoặc credential service cũng trả 503 cho quote/yêu cầu mới. Replay đơn đã tiếp nhận không cần gọi lại Catalog hoặc đọc phí hiện tại. Phép tính vượt bigint trả 400 VALIDATION_ERROR.

202 chỉ được trả sau commit nguyên khối order/items/workflow/history/key và một ReserveStock outbox. Không chờ broker hoặc gọi Inventory/Payment HTTP trong transaction. Worker đã có ở Step 9, các luồng/action ở Step 10–14; auth Identity thật vẫn là điểm mở Step 6.

## 3. Endpoint và quyền

| HTTP | Route sau base path | Chủ sở hữu / quyền | Kết quả |
| --- | --- | --- | --- |
| POST | `/auth/register` | Identity, public | 201 user CUSTOMER |
| POST | `/auth/login` | Identity, public | Access token + Set-Cookie refresh |
| POST | `/auth/refresh` | Identity, cookie + Origin/CSRF | Access token mới, rotate cookie |
| POST | `/auth/logout` | Identity, cookie + Origin/CSRF | 204, thu hồi phiên |
| POST | `/auth/password/forgot` | Identity, public | 202, gửi email link đặt lại mật khẩu nếu email có tài khoản |
| POST | `/auth/password/reset` | Identity, public, cần token trong email | 204, đặt mật khẩu mới và thu hồi mọi phiên |
| POST | `/auth/email/verify` | Identity, public, cần token trong email | 204, xác minh email của tài khoản; mục 5B (DEC-33) |
| POST | `/users/me/email-verification` | Identity, đã login | 202, gửi lại email xác minh |
| POST | `/admin/users/email-verification` | Identity ADMIN | 204, đánh dấu email của khách đã xác minh (khách xác nhận với cửa hàng) |
| POST | `/users/me/privacy-consent` | Identity, đã login | 204, ghi nhận đồng ý với một phiên bản chính sách (DEC-35) |
| GET | `/users/me` | Identity, đã login | Hồ sơ, kèm `emailVerified` và `privacyPolicyVersion` |
| GET | `/users/me/identities` | Identity, đã login | `{hasPassword, identities:[{provider, email}]}` |
| GET | `/users/me/addresses` | Identity, đã login, ACTIVE | `{items:[Address], limit:10}`; mục 5D |
| POST | `/users/me/addresses` | Identity, đã login, ACTIVE | 201 `Address` |
| PATCH | `/users/me/addresses/{addressId}` | Identity, chủ địa chỉ | 200 `Address` |
| DELETE | `/users/me/addresses/{addressId}` | Identity, chủ địa chỉ | 204 |
| GET | `/auth/google/start` | Identity, public, mở bằng trình duyệt | 302 sang Google + cookie `googleOAuth` |
| GET | `/auth/google/callback` | Identity, public, Google gọi qua trình duyệt | Trang HTML (popup) hoặc 302 (redirect); xem mục 5A |
| POST | `/auth/google/link/begin` | Identity, đã login, Origin/Referer | 204 + cookie `googleLinkTicket` |
| GET | `/products`, `/products/{id}`, `/categories` | Catalog public | Chỉ dữ liệu bán công khai |
| GET | `/products/facets?q=&categoryId=&minPrice=&maxPrice=` | Catalog public | `FacetList`: thông số và giá trị để lọc, kèm số sản phẩm; mục 5H |
| GET | `/products/suggest?q=` | Catalog public | Tối đa 8 sản phẩm ACTIVE cho gợi ý khi gõ; không kèm tồn kho |
| GET | `/products/by-slug/{slug}` | Catalog public | `Product` ACTIVE có slug này, hoặc từng có slug này (DEC-26); `slug` trong kết quả là slug hiện tại. Slug sai dạng trả 400, không có trả 404 |
| GET | `/products/{id}/reviews?page=&pageSize=` | Order public | `ReviewPage`: điểm tổng hợp và đánh giá đang hiện, mới nhất trước; mục 5E |
| GET | `/reviews/summary?productId=&productId=` | Order public | `{items:[RatingSummary]}` cho 1–100 sản phẩm |
| GET | `/best-sellers?limit=` | Order public | `{days, productIds}`: id bán chạy 30 ngày qua; mục 5G |
| GET | `/products/{id}/related?limit=` | Catalog public | `{items:[Product]}`: sản phẩm tương tự cùng danh mục; mục 5I |
| GET | `/products/{id}/bought-together?limit=` | Order public | `{days, productIds}`: id thường được mua cùng (từ 2 đơn); mục 5I |
| GET/PUT/DELETE | `/products/{id}/reviews/mine` | Order CUSTOMER | Đánh giá của chính mình: xem, viết hoặc sửa, xóa (204) |
| GET | `/products/{id}/questions?page=&pageSize=` | Order public | `QuestionPage`: câu hỏi đã trả lời, đang hiện; mục 5J |
| GET/POST | `/products/{id}/questions/mine` | Order CUSTOMER | Câu hỏi của chính mình (`MyQuestions`); đặt câu hỏi mới (201) |
| POST | `/order-lookup` | Order public | Tra cứu đơn không cần đăng nhập bằng mã đơn và số điện thoại nhận hàng (`TrackedOrder`); mục 5K |
| POST | `/orders/quote` | Order CUSTOMER | Quote không giữ hàng |
| POST | `/orders` | Order CUSTOMER | 202 + orderId |
| GET | `/orders`, `/orders/{id}` | Order chủ đơn | Kể cả PROCESSING/REJECTED |
| POST | `/orders/{id}/cancel` | Order chủ đơn | 202, hoặc trạng thái hiện có nếu đã hủy |
| GET | `/payments/{id}` | Payment chủ sở hữu (qua Gateway) | Payment và refund tóm tắt; khi có link payOS thì có thêm `payos` (`checkoutUrl`, `orderCode`, `qrCode`, `expiresAt`), không secret cổng |
| POST | `/webhooks/payos` | payOS (chữ ký HMAC), gọi thẳng payment-service | Ghi nhận chuyển khoản, xem mục 5C |
| GET/POST/PATCH | `/admin/products`, `/admin/products/{id}` | Catalog ADMIN | Sản phẩm gồm DRAFT/ngừng bán |
| POST/DELETE | `/admin/products/{id}/images`, `/admin/products/{id}/images/{imageId}` | Catalog ADMIN | Upload ảnh/loại ảnh |
| GET/POST/PATCH | `/admin/categories`, `/admin/categories/{id}` | Catalog ADMIN | Danh mục |
| GET | `/admin/inventory`, `/admin/inventory/{productId}/movements` | Inventory ADMIN | Tồn và nhật ký |
| POST | `/admin/inventory/items` | Inventory ADMIN | Khởi tạo tồn 0, xác minh sản phẩm Catalog |
| POST | `/admin/inventory/adjustments` | Inventory ADMIN | Điều chỉnh onHand bằng delta + lý do + expectedVersion |
| GET | `/admin/orders`, `/admin/orders/{id}` | Order ADMIN | Đơn toàn cửa hàng |
| GET | `/admin/orders/summary` | Order ADMIN | Số đơn theo trạng thái và số đơn cần xử lý, cho trang tổng quan |
| POST | `/admin/orders/{id}/confirm`, `/cancel`, `/dispatch`, `/complete` | Order ADMIN | Đồng bộ 200 hoặc tiếp nhận 202 tùy thao tác |
| POST | `/admin/orders/{id}/exceptions` | Order ADMIN | Note và cờ cần xử lý |
| GET | `/admin/coupons` | Order ADMIN | Tối đa 500 mã mới nhất, kèm `usedCount` |
| POST | `/admin/coupons` | Order ADMIN | 201 mã mới; 409 `CONFLICT` nếu mã đã có |
| PATCH | `/admin/coupons/{id}` | Order ADMIN | Sửa hoặc tắt mã, cần `expectedVersion`; không đổi được mã và kiểu giảm |
| GET | `/admin/reviews?page=&pageSize=&hidden=&productId=` | Order ADMIN | Mọi đánh giá kể cả đã ẩn, mới nhất trước |
| PATCH | `/admin/reviews/{id}` | Order ADMIN | `{isHidden}`: ẩn hoặc hiện lại |
| GET | `/admin/questions?page=&pageSize=&state=&productId=` | Order ADMIN | Mọi câu hỏi; `state` = PENDING (cũ nhất trước), ANSWERED, HIDDEN |
| PUT | `/admin/questions/{id}/answer` | Order ADMIN | `{answer}`: trả lời hoặc sửa câu trả lời |
| PATCH | `/admin/questions/{id}` | Order ADMIN | `{isHidden}`: ẩn hoặc hiện lại |
| GET | `/admin/reports/revenue?from=&to=&groupBy=` | Order ADMIN | `RevenueReport`: doanh thu đơn COMPLETED theo ngày/tháng giờ Việt Nam, 10 sản phẩm bán chạy; mục 5F |
| GET | `/admin/overview` | Gateway ADMIN | Tổng hợp đếm đơn và sắp hết hàng, có generatedAt |
| GET/PUT | `/admin/demo/payment-scenario` | Payment ADMIN, chỉ môi trường demo | Cấu hình kịch bản mới, không sửa kết quả cũ |

Tìm kiếm sản phẩm (`q` của `/products`, `/admin/products` và `/products/suggest`): mọi từ phải có trong tên hoặc SKU, không phân biệt hoa thường và dấu tiếng Việt ("ban phim" ra "Bàn phím", "den" ra "Đèn"). Nếu không có kết quả nào và `q` dài từ 4 ký tự, Catalog tìm các tên gần giống để chịu lỗi gõ ("keycron" ra "Keychron"); SKU luôn phải khớp đúng. Có `q` mà không gửi `sort` thì xếp theo `RELEVANCE`: tên bắt đầu bằng cụm tìm kiếm, rồi một từ bắt đầu bằng cụm đó, rồi phần còn lại. Cần extension `unaccent` và `pg_trgm`, do bootstrap database cài (`scripts/database.py bootstrap`), trước migration `0003_product_search`.

Giá gạch ngang (`compareAtPriceAmount`, `saleEndsAt` trong `Product` và `ProductSuggestion`) do Catalog tự tính, client không gửi được; gửi các field này lên POST/PATCH sản phẩm bị 400.
- Mỗi lần đổi giá, Catalog ghi một dòng lịch sử (bảng `product_prices`, migration `0004_price_history`).
- Khi giá bị hạ, giá gạch ngang là giá **thấp nhất** sản phẩm đã có trong 30 ngày trước lần hạ. Nó chỉ hiện khi cao hơn giá mới và sản phẩm đã có đủ 30 ngày lịch sử giá.
- Nhãn hiện tối đa 30 ngày (`saleEndsAt`). Tăng giá thì nhãn mất.
- Hệ quả: tăng giá tạm rồi hạ lại, hoặc tạo sản phẩm mới với giá ảo rồi hạ ngay, đều không hiện giảm giá. Sản phẩm có sẵn trước migration 0004 bắt đầu lịch sử từ ngày tạo.
- `recentLowestPriceAmount` (giá thấp nhất 30 ngày qua) chỉ có ở `GET /admin/products/{id}`, để form sửa giá xem trước nhãn.
- Order không đổi: vẫn chụp `priceAmount` lúc báo giá và tạo đơn.

Upload đề xuất JPEG/PNG/WebP tối đa 5 MiB/file, tối đa 5 ảnh/sản phẩm; kiểm tra magic bytes, decode hợp lệ, không chỉ tin Content-Type. Sắp ảnh bằng danh sách imageId trên PATCH sản phẩm trong transaction metadata, không nhận đường dẫn file tùy ý.

`complete` nhận `{delivered:true,codCollected:true}` với COD; mô phỏng chỉ cần delivered. Khách không gọi được API thu COD hoặc truyền trạng thái tiền trực tiếp.

Triển khai Step 12–13 đã có các POST hủy/customer và confirm/cancel/dispatch/complete/exceptions của admin, cùng routing Gateway. Key/payload được replay trước kiểm tra lại trạng thái; khác payload trả 409. Hủy đơn đã CANCELLED bằng key mới trả 202 với trạng thái hiện có, không phát thêm lệnh. Confirm/exceptions trả 200; cancel/dispatch/complete giữ 202, kể cả complete mô phỏng hoàn thành ngay.

Mọi action lưu input đã validate ở cột audit riêng, không đưa vào response. Ngoại lệ giao hàng không đổi status và không tạo history chuyển trạng thái giả; reason/actor/time vẫn được lưu. Guard trạng thái, khóa và outbox đều nằm trong transaction; lỗi trước commit chưa chiếm key.

Mã giảm giá có đúng một trong hai: `percentOff` (1–100) hoặc `amountOff`. Các trường khác:

- `maxDiscountAmount`: mức giảm tối đa, chỉ dùng cho mã giảm theo %.
- `minSubtotalAmount`: tiền hàng tối thiểu, mặc định 0.
- `startsAt`: thời điểm bắt đầu, mặc định là lúc tạo.
- `endsAt`: thời điểm hết hạn; null là không hết hạn.
- `usageLimit`: tổng lượt dùng; null là không giới hạn.
- `perCustomerLimit`: số lượt mỗi khách, mặc định 1; null là không giới hạn.
- `isActive`: mã có đang bật hay không.

Một lượt dùng là một đơn có mã đó và chưa CANCELLED hoặc REJECTED, nên đơn bị hủy hoặc bị từ chối trả lại lượt mà không cần bước nào thêm. `usedCount` đếm theo cách này. Thời gian so bằng đồng hồ của database. PATCH chỉ đổi các field được gửi. Gửi null cho `description`, `maxDiscountAmount`, `endsAt`, `usageLimit` hoặc `perCustomerLimit` nghĩa là bỏ giá trị đó. Sai `expectedVersion` trả 409 `CONFLICT`. Gateway chuyển tiếp ba route này giống các route Order khác, có thêm body của PATCH và mã 201.

## 4. View chi tiết đơn

Order trả `status`, `paymentStatus`, snapshot, timeline và `workflow:{phase,state,requiresAttention}`. Có `allowedActions` (ví dụ CANCEL/CONFIRM/DISPATCH/COMPLETE) do server tính cho người gọi; frontend dùng để hiển thị nhưng backend vẫn kiểm tra khi nhận thao tác.

Không trả trực tiếp order_workflows với operationId, retry payload hay stack trace cho khách. Đơn của người khác trả 404. Phân trang sắp xếp ổn định theo createdAt + id; response không bao giờ là danh sách không giới hạn.

Triển khai Order Step 6: danh sách dùng createdAt giảm dần rồi id giảm dần; count và items đọc trong cùng snapshot. `q` của `/admin/orders` tìm chuỗi con trong orderNumber, không phân biệt hoa/thường; khoảng trắng hai đầu được bỏ và ký tự `%`/`_` được hiểu theo nghĩa ký tự thường. Chưa tìm theo tên/điện thoại. `attention=true` chỉ lấy đơn cần xử lý (cờ `requiresAttention` hoặc workflow `NEEDS_ATTENTION`). `/admin/orders/summary` trả `{byStatus, requiresAttention, total}`; `byStatus` luôn có đủ mọi trạng thái, kể cả trạng thái bằng 0. API đọc đơn trả `Cache-Control: no-store`.

Xác thực của Order: mỗi request có Bearer được Order kiểm bằng Identity `GET /api/v1/users/me` (`IDENTITY_BASE_URL`), không cache. Thiếu Bearer hoặc Identity trả 401 thì Order trả 401 `AUTH_INVALID`; User không ACTIVE trả 403 `FORBIDDEN`; Identity không gọi được, trả mã khác hoặc body sai dạng thì trả 503 `AUTH_UNAVAILABLE` (đóng mặc định). Không lấy user/role từ X-User-Id/X-Role của client.

## 5. Mã lỗi nghiệp vụ

| code | HTTP / vị trí | Cách xử lý |
| --- | --- | --- |
| VALIDATION_ERROR | 400 | Chỉ rõ field |
| AUTH_INVALID / SESSION_EXPIRED | 401 | Login/refresh phù hợp |
| FORBIDDEN | 403 | Không thử lại cùng quyền |
| CONFLICT | 409 của `/auth/register` | Email đã được đăng ký (không phân biệt hoa thường); báo lỗi ở ô email |
| REAUTH_FAILED | 403 của `/auth/google/link/begin` | Mật khẩu xác thực lại sai hoặc tài khoản không có mật khẩu; không gọi refresh (đề xuất) |
| RESET_LINK_INVALID | 400 của `/auth/password/reset` | Link đặt lại mật khẩu không dùng được (mọi lý do cùng một mã); mời yêu cầu link mới |
| VERIFY_LINK_INVALID | 400 của `/auth/email/verify` | Link xác minh không dùng được (mọi lý do cùng một mã); mời gửi lại email xác minh |
| EMAIL_ALREADY_VERIFIED | 409 của `/users/me/email-verification` | Email đã xác minh, không gửi link nữa |
| EMAIL_NOT_VERIFIED | 403 của `POST /orders` | CUSTOMER chưa xác minh email; mời xác minh hoặc gửi lại email (DEC-33) |
| RATE_LIMITED | 429 của `/auth/login`, `/auth/register`, `/auth/password/forgot`, `/auth/google/link/begin`, `/users/me/email-verification`, `/order-lookup` (mục 5K) | Message chung `Too many requests`; chờ `details.retryAfterSeconds` giây rồi thử lại; xem mục 5B |
| NOT_FOUND | 404 | Không lộ tài nguyên người khác |
| ADDRESS_LIMIT_REACHED | 409 của `POST /users/me/addresses` | Sổ đã có 10 địa chỉ; `details.limit` là 10. Xóa bớt rồi thêm |
| PRICE_CHANGED | 409 trước tạo đơn | Xem quote mới, xác nhận lại |
| COUPON_INVALID | 409 của quote/tạo đơn | Mã không có, đã tắt hoặc chưa tới ngày bắt đầu (cùng một mã lỗi để không lộ mã sắp chạy) |
| COUPON_EXPIRED | 409 của quote/tạo đơn | Mã đã hết hạn |
| COUPON_MIN_SUBTOTAL | 409 của quote/tạo đơn | Tiền hàng chưa đạt mức tối thiểu; `details.minSubtotalAmount` là mức đó |
| COUPON_USED_UP | 409 của quote/tạo đơn | Mã hết tổng lượt dùng |
| COUPON_LIMIT_REACHED | 409 của quote/tạo đơn | Khách đã dùng hết số lượt của mình |
| REVIEW_NOT_ALLOWED | 403 của `PUT /products/{id}/reviews/mine` | Khách chưa có đơn COMPLETED chứa sản phẩm này |
| QUESTION_LIMIT | 409 của `POST /products/{id}/questions/mine` | Khách đã có 3 câu hỏi chưa trả lời cho sản phẩm này |
| IDEMPOTENCY_CONFLICT | 409 | Không dùng key cũ cho payload mới |
| ORDER_STATE_CONFLICT | 409 | Tải trạng thái mới |
| STOCK_VERSION_CONFLICT | 409 | Tải tồn rồi xác nhận điều chỉnh lại |
| INSUFFICIENT_STOCK | Kết quả workflow/inventory | Không tự retry thành đơn mới |
| PAYMENT_FAILED | Kết quả workflow | Chờ hủy xong rồi đặt lại nếu muốn |
| DEPENDENCY_UNAVAILABLE | 503 trước tiếp nhận | Retry có kiểm soát; nếu mất phản hồi vẫn replay cùng key |
| UPSTREAM_TIMEOUT | 504 do Gateway trả khi Order không trả lời trong `ORDER_TIMEOUT_SECONDS` (mặc định 25 giây) | Kết quả chưa rõ, yêu cầu có thể đã được ghi: gửi lại đúng body với cùng Idempotency-Key, không tạo key mới |

## 5A. Đăng nhập Google và liên kết tài khoản

Trạng thái: đã triển khai trong Identity và đi qua Gateway (DEC-15, xem mục "Gateway và Identity" ở 5B). Các quyết định chi tiết cookie và redirect (DEC-16, DEC-17, DEC-18) vẫn là đề xuất cho tới khi nhóm duyệt. Spike Next rewrite (Next 16.4.3, chế độ standalone, upstream giả, kiểm bằng curl) cho thấy `302` kèm `Location`, nhiều `Set-Cookie` và `204` đi nguyên qua rewrite; Gateway giờ cũng chuyển tiếp chúng (DEC-15). Chưa kiểm bằng trình duyệt thật, `next dev`, HTTPS, Google thật và COOP; xem rủi ro `window.opener` bên dưới.

Google chỉ xác thực danh tính. Identity xác minh ID Token, tìm hoặc tạo User nội bộ rồi cấp token của hệ thống; Google token không được lưu và không dùng làm token hệ thống.

Luồng:

- Đăng nhập: client mở `GET /auth/google/start` (`intent=login`, mặc định) bằng popup hoặc điều hướng cả trang. Callback đặt refresh cookie nếu thành công, client gọi `POST /auth/refresh` để lấy access token.
- Liên kết: người dùng đang đăng nhập gọi `POST /auth/google/link/begin` với `{password}`; thành công trả 204 và cookie `googleLinkTicket`; client mở `GET /auth/google/start?intent=link`. Điều kiện ở callback: ticket còn hạn và đúng User, ID Token hợp lệ, `email_verified` đúng, email Google khớp email nội bộ, `sub` chưa gắn User khác, User chưa có Google identity (MVP: tối đa một).
- Email Google trùng tài khoản đã có nhưng chưa liên kết: không cấp phiên, không tự gộp tài khoản; kết quả `ACCOUNT_LINK_REQUIRED`, người dùng đăng nhập bằng mật khẩu rồi liên kết từ trang hồ sơ.
- Tài khoản tạo bằng Google: `fullName` lấy từ claim `name`; nếu trống thì lấy phần trước `@` của email, cắt khoảng trắng, tối đa 150 ký tự, tối thiểu 1 ký tự; nếu vẫn rỗng trả `GOOGLE_AUTH_FAILED`.

Cookie (đều HttpOnly, SameSite=Lax, Path `/api/v1/auth/google`, Secure khi HTTPS, nội dung mã hóa có xác thực và không có ý nghĩa với client, bị xóa ở callback):

| Cookie | TTL | Đặt bởi |
| --- | --- | --- |
| `googleOAuth` | 10 phút | `/auth/google/start` |
| `googleLinkTicket` | 5 phút | `/auth/google/link/begin` |

Kết quả của callback không dùng Error envelope và không phải HTTP status JSON, vì trình duyệt đang điều hướng. Kết quả gồm `status` (`success` hoặc `error`) và, khi lỗi, `code`:

| code | Ý nghĩa |
| --- | --- |
| ACCOUNT_LINK_REQUIRED | Email Google trùng tài khoản đã có; cần đăng nhập mật khẩu rồi liên kết |
| GOOGLE_AUTH_FAILED | Xác minh thất bại (state, nonce, chữ ký, `aud`, `iss`, hết hạn, thiếu code) hoặc User bị khóa; thông báo chung, không phân biệt lý do |
| GOOGLE_EMAIL_UNVERIFIED | Google báo email chưa xác minh |
| GOOGLE_EMAIL_MISMATCH | Email Google không khớp email nội bộ khi liên kết |
| GOOGLE_IDENTITY_TAKEN | `sub` đã gắn User khác |
| GOOGLE_ALREADY_LINKED | User đã có Google identity |

Cách báo kết quả:

- `display=popup`: callback trả HTML nhỏ, gửi `{type: "google-auth", status, code?}` bằng `postMessage` (với `targetOrigin = location.origin`) tới cửa sổ mở popup và qua `BroadcastChannel` tên `commerce-google-auth` cùng origin, rồi tự đóng cửa sổ. Bên nhận kiểm tra `event.origin === location.origin`. Message không chứa token. Trang HTML có `Cache-Control: no-store`, `Referrer-Policy: no-referrer` và `Content-Security-Policy` chỉ cho phép đúng đoạn script của trang.
- `display=redirect`: callback trả 302 về một route frontend do cấu hình phía server quyết định, không nhận URL từ request; kết quả nằm trong query string: `google=success`, hoặc `google=error&code=<code>` với `code` thuộc bảng trên. Route lấy từ cấu hình `GOOGLE_RESULT_REDIRECT_PATH` (mặc định `/login`, chỉ nhận đường dẫn dạng `/abc`, sai thì service không khởi động). Với liên kết thành công, frontend tự chuyển tiếp sang trang hồ sơ. Dùng khi `window.open` trả null, khi trình duyệt làm mất `window.opener`, hoặc khi người dùng chọn.
- Rủi ro chưa kiểm chứng: việc trang Google có làm mất `window.opener` hay không cần test với Google thật; kênh `BroadcastChannel` và `display=redirect` là phương án giảm rủi ro, không phải bảo đảm.

Tham số sai của `/auth/google/start` (giá trị `intent` hoặc `display` ngoài danh sách, hoặc `intent=link` thiếu ticket hợp lệ) trả 400 `VALIDATION_ERROR` dạng JSON.

`/auth/google/link/begin` kiểm tra Origin, thiếu thì Referer, theo cùng danh sách origin tin cậy như `/auth/refresh` và `/auth/logout`. `/auth/google/start` và `/auth/google/callback` không nằm trong danh sách này vì là điều hướng GET và được bảo vệ bằng `state`.

Hành vi đã triển khai:

- **Cấu hình:** cần đủ `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` và `OAUTH_COOKIE_SECRET`. Thiếu một trong bốn thì `/auth/google/start` và `/auth/google/callback` trả 503 `DEPENDENCY_UNAVAILABLE` (JSON), `/auth/google/link/begin` trả 503 khi thiếu `OAUTH_COOKIE_SECRET`; các endpoint khác vẫn chạy. Giá trị có nhưng sai (như `GOOGLE_REDIRECT_URI` không phải URL http(s) tuyệt đối) làm service không khởi động.
- **`/auth/google/start`:** tạo `state`, `nonce` và PKCE (`S256`) ngẫu nhiên cho mỗi lần, đặt cookie `googleOAuth` rồi 302 sang Google với scope `openid email profile`. Cookie chứa thêm `display` và, khi liên kết, id của User trong ticket.
- **`/auth/google/callback`:** kiểm theo thứ tự: cookie `googleOAuth` đọc được và còn hạn; không có `error`; có `code` và `state`; `state` khớp cookie; khi liên kết, ticket còn hạn và đúng User của luồng; đổi `code` lấy ID Token (kèm `code_verifier` và client secret); xác minh ID Token (chữ ký, `iss`, `aud`, hạn, `nonce`, email đã xác minh). Mọi lỗi trong các bước đầu và lỗi gọi Google (Google không trả lời, lỗi 5xx, chưa tải được khóa) cùng báo `GOOGLE_AUTH_FAILED`, vì người dùng chỉ có thể bắt đầu lại. Callback luôn xóa cả hai cookie `googleOAuth` và `googleLinkTicket`. Khi cookie không đọc được thì không biết `display`, nên trả trang popup.
- **Đăng nhập:** `sub` đã gắn với User thì đăng nhập User đó (email Google đổi không ảnh hưởng); User DISABLED nhận `GOOGLE_AUTH_FAILED`. `sub` chưa gắn: email đã có tài khoản thì `ACCOUNT_LINK_REQUIRED` và không thay đổi gì; email mới thì tạo User CUSTOMER ACTIVE không có mật khẩu kèm identity. Thành công đặt refresh cookie như `/auth/login` (mỗi lần một family mới); client gọi `POST /auth/refresh` để lấy access token. Hai request đồng thời cho cùng một tài khoản Google mới chỉ tạo một User.
- **Liên kết:** callback chỉ gắn identity, không mở phiên mới. Thứ tự kiểm: User đã có Google identity (`GOOGLE_ALREADY_LINKED`), `sub` đã gắn User khác (`GOOGLE_IDENTITY_TAKEN`), email Google (đã trim và chữ thường) khác email tài khoản (`GOOGLE_EMAIL_MISMATCH`). Ticket lưu id User; callback từ chối nếu ticket không đúng User của luồng.
- **`/auth/google/link/begin`:** kiểm Origin trước, rồi `Authorization: Bearer` (401 `AUTH_INVALID`), User DISABLED (403 `FORBIDDEN`), rồi nhập lại mật khẩu: sai, hoặc tài khoản không có mật khẩu, trả 403 `REAUTH_FAILED`. Mật khẩu 1–128 ký tự, body chỉ nhận `password`. Thành công: 204, cookie `googleLinkTicket`, `Cache-Control: no-store`.
- **`GET /users/me/identities`:** cần `Authorization: Bearer`; trả `{hasPassword, identities:[{provider: "GOOGLE", email}]}` với `email` là email Google đã chuẩn hóa lúc liên kết. Như `GET /users/me`, User DISABLED vẫn nhận 200. Có `Cache-Control: no-store`.
- Google token không được lưu và không có trong response nào.

Giới hạn tần suất và 429 của các endpoint auth được mô tả ở mục 5B (đoạn "Giới hạn tần suất"); Google `start` và `callback` chưa có 429 (là điều hướng của trình duyệt, JSON 429 sẽ hiện thô trong popup).

## 5B. Đăng ký và đăng nhập bằng Email/Password (đã triển khai trong Identity)

Các endpoint này chạy trong Identity và trình duyệt gọi qua Next rewrite `/api/v1` rồi Gateway.

**Gateway và Identity (DEC-15).** Gateway có router riêng cho Identity ([identity.py](../../apps/api-gateway/src/commerce_gateway/identity.py), `IDENTITY_BASE_URL`), không dùng chung hàm forward JSON của Catalog, Inventory, Order:
- Route cố định: `POST /auth/register|login|refresh|logout`, `POST /auth/password/forgot|reset`, `POST /auth/email/verify`, `POST /users/me/email-verification`, `POST /users/me/privacy-consent`, `POST /admin/users/email-verification`, `GET /users/me`, `GET /users/me/identities`, `GET /auth/google/start|callback`, `POST /auth/google/link/begin`. Path khác không được mở.
- Chiều vào: chuyển `Authorization`, `Origin`, `Referer`, `User-Agent` (giữ nguyên khi lặp, để Identity tự từ chối) và `X-Request-Id`. Header `Cookie` chỉ giữ `refreshToken`, `googleOAuth`, `googleLinkTicket`, `loginDevice`. Không chuyển `X-User-Id`, `X-Role`, `X-Forwarded-*`. Body chỉ nhận JSON. Query chỉ giữ `intent`, `display` (start) và `code`, `state`, `error` (callback).
- Chiều ra: giữ mọi `Set-Cookie`, cùng `Cache-Control` (mặc định `no-store`), `Content-Security-Policy`, `Referrer-Policy`, `X-Content-Type-Options`, `Retry-After`. Nhận 200, 201, 202 (không body), 204, 302, 400, 401, 403, 404, 409, 429, 503. `302` chỉ được tới một path trong site, riêng `/auth/google/start` được tới `https://accounts.google.com/`. HTML chỉ nhận từ `/auth/google/callback`. Lỗi JSON chỉ giữ `code`, `message`, `details` kèm `requestId` của Gateway. Trường hợp khác trả 502 `UPSTREAM_INVALID_RESPONSE`; không gọi được Identity trả 503 `DEPENDENCY_UNAVAILABLE`.

| Endpoint | Thành công | Lỗi |
| --- | --- | --- |
| `POST /auth/register` | 201 `User` (CUSTOMER, ACTIVE, `emailVerified: false`); gửi email xác minh; không đăng nhập, không đặt cookie | 400 `VALIDATION_ERROR`; 409 `CONFLICT` (email đã có); 429 `RATE_LIMITED`; 503 |
| `POST /auth/login` | 200 `Token` kèm `Set-Cookie` refresh và `loginDevice` | 400 `VALIDATION_ERROR`; 401 `AUTH_INVALID`; 403 `FORBIDDEN`; 429 `RATE_LIMITED`; 503 |
| `POST /auth/refresh` | 200 `Token` kèm `Set-Cookie` refresh mới | 401 `AUTH_INVALID` / `SESSION_EXPIRED`; 403 `FORBIDDEN` (sai Origin); 503 |
| `POST /auth/logout` | 204 kèm `Set-Cookie` xóa cookie | 403 `FORBIDDEN` (sai Origin); 503 |
| `GET /users/me` | 200 `User` | 401 `AUTH_INVALID`; 503 |
| `POST /auth/password/forgot` | 202, không body | 400 `VALIDATION_ERROR`; 429 `RATE_LIMITED`; 503 |
| `POST /auth/password/reset` | 204 | 400 `RESET_LINK_INVALID` / `VALIDATION_ERROR`; 503 |
| `POST /auth/email/verify` | 204 | 400 `VERIFY_LINK_INVALID` / `VALIDATION_ERROR`; 503 |
| `POST /users/me/email-verification` | 202, không body | 401 `AUTH_INVALID`; 403 `FORBIDDEN`; 409 `EMAIL_ALREADY_VERIFIED`; 429 `RATE_LIMITED`; 503 |
| `POST /admin/users/email-verification` | 204 | 401 `AUTH_INVALID`; 403 `FORBIDDEN`; 404 `NOT_FOUND`; 503 |
| `POST /users/me/privacy-consent` | 204 | 400 `VALIDATION_ERROR`; 401 `AUTH_INVALID`; 403 `FORBIDDEN`; 503 |

- **Chuẩn hóa:** email được trim và đổi sang chữ thường trước khi lưu và tra cứu; họ tên được trim; mật khẩu giữ nguyên, không trim. Độ dài tính theo code point (emoji là một ký tự). Đăng ký: mật khẩu 10–128, họ tên 1–150, email tối đa 254. Đăng nhập: mật khẩu 1–128, không áp chính sách độ dài tối thiểu.
- **Body chỉ nhận đúng các field của contract.** Gửi thêm `role`, `status` hoặc `id` bị từ chối bằng 400; không có đường nào tự đặt role khi đăng ký.
- **Lỗi đăng nhập dùng một thông báo chung:** sai email, sai mật khẩu và tài khoản không có mật khẩu (chỉ đăng nhập bằng Google) cùng trả 401 `AUTH_INVALID` với thông báo giống hệt nhau. Tài khoản DISABLED chỉ nhận 403 `FORBIDDEN` sau khi mật khẩu đúng; mật khẩu sai vẫn là 401.
- **503** khi Identity chưa cấu hình khóa ký Access Token (`JWT_PRIVATE_KEY_PEM`) hoặc chưa kết nối được database.
- **Refresh cookie** (theo DEC-16, vẫn PROPOSED): tên `refreshToken`, HttpOnly, SameSite=Lax, Path `/api/v1/auth`, Max-Age 7 ngày, có cờ Secure khi Identity chạy với `REFRESH_COOKIE_SECURE=true`. Mỗi lần đăng nhập mở một family refresh mới (hạn tuyệt đối 30 ngày). Response đăng ký và đăng nhập có `Cache-Control: no-store`.
- **Refresh (rotation):** mỗi lần refresh thu hồi token cũ, tạo token mới cùng family và trả cookie mới; hạn idle trượt thêm 7 ngày nhưng không vượt hạn tuyệt đối 30 ngày của family. Token thiếu, sai dạng hoặc không có trong database trả 401 `AUTH_INVALID`; token quá hạn idle hoặc tuyệt đối trả 401 `SESSION_EXPIRED`. Token đã bị thay thế (đã rotate) mà được dùng lại bị coi là bị đánh cắp: cả family bị thu hồi và trả 401 `AUTH_INVALID`, kể cả token mới của người dùng thật. Không có grace window, nên hai request refresh đồng thời với cùng một token cho ra một 200 và một 401, rồi family bị thu hồi. User DISABLED không refresh được: family bị thu hồi và trả 401 `AUTH_INVALID`.
- **Logout:** thu hồi cả family của token trong cookie rồi xóa cookie (`Max-Age=0`, cùng Path/HttpOnly/SameSite/Secure). Luôn trả 204, kể cả khi thiếu cookie, cookie sai dạng hoặc token không tồn tại, để logout không dùng được để dò token. Access Token đã cấp vẫn dùng được đến khi hết hạn (tối đa 15 phút).
- **Kiểm tra nguồn gốc (DEC-17, vẫn PROPOSED):** `/auth/refresh` và `/auth/logout` chỉ nhận request có `Origin` khớp một origin trong `AUTH_TRUSTED_ORIGINS` (danh sách phân tách dấu phẩy, ví dụ `http://localhost:3100`); thiếu `Origin` thì dùng origin của `Referer`. `Origin: null`, `Origin` sai, nhiều header `Origin`/`Referer`, hoặc thiếu cả hai đều trả 403 `FORBIDDEN` và không đọc cookie hay database. `Origin` sai không được thay bằng `Referer`. Để trống `AUTH_TRUSTED_ORIGINS` thì hai endpoint này từ chối mọi request. Giá trị sai (không phải `scheme://host[:port]`, có path hoặc `*`) làm service không khởi động.
- **`GET /users/me`:** cần header `Authorization: Bearer <Access Token>`; mọi lỗi về token (thiếu, sai dạng, sai chữ ký hoặc issuer, hết hạn, user không còn tồn tại) trả 401 `AUTH_INVALID`. User DISABLED vẫn nhận 200 với `status: "DISABLED"`: người gọi (như Inventory) tự kiểm `status`. Role và status lấy từ database mỗi lần gọi, không lấy từ token. Có `Cache-Control: no-store`.
- **Giới hạn tần suất (429 `RATE_LIMITED`):**
  - Chỉ năm endpoint có thể trả 429: `POST /auth/login`, `POST /auth/register`, `POST /auth/password/forgot`, `POST /users/me/email-verification` và `POST /auth/google/link/begin`. `POST /auth/password/forgot` và `POST /users/me/email-verification` dùng chung một bộ đếm theo email, đếm mọi request hợp lệ (mặc định 3 lần mỗi giờ). `GET /users/me` và `GET /users/me/identities` không bao giờ trả 429 (Inventory, Catalog, Payment gọi từ cùng một địa chỉ, giới hạn sẽ chặn nhầm cả hệ thống). `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/google/start` và `GET /auth/google/callback` chưa có 429 ở giai đoạn đầu; việc thêm sau này là thay đổi contract riêng.
  - `POST /auth/login` chỉ tính các lần trả 401 `AUTH_INVALID`; lần trả 403 `FORBIDDEN` (tài khoản DISABLED, mật khẩu đúng) không được tính.
  - Đăng nhập thành công đặt thêm cookie `loginDevice` (HttpOnly, SameSite=Lax, path `/api/v1/auth/login`, 180 ngày, nội dung niêm phong, không đọc được). Lần đăng nhập sau gửi kèm cookie này cho đúng email đó được đếm riêng theo trình duyệt, nên người khác đoán sai mật khẩu không khóa được chủ tài khoản trên trình duyệt quen (IDN-24). Client không cần làm gì thêm: trình duyệt tự gửi cookie.
  - Response: HTTP 429, body theo Error envelope với `code` = `RATE_LIMITED`, `message` = `Too many requests` và `details.retryAfterSeconds` (số nguyên >= 1, số giây cần chờ). Header `Retry-After` (số nguyên giây) và `Cache-Control: no-store` đi kèm.
  - Giới hạn áp cho mọi email như nhau, kể cả email chưa đăng ký, nên response 429 không cho biết email có tồn tại hay không.
  - Gateway chuyển tiếp `Retry-After` (DEC-15), nhưng kênh đáng tin cậy vẫn là `details.retryAfterSeconds` trong body; client không được chỉ dựa vào header.
  - Ngưỡng, cửa sổ thời gian và cách đếm là cấu hình của Identity, không thuộc contract này.
- **Quên mật khẩu:**
  - `POST /auth/password/forgot` nhận `{email, locale}` (`locale` là `vi` hoặc `en`, mặc định `vi`, là ngôn ngữ của email). Luôn trả 202 không body khi body hợp lệ, dù email có tài khoản hay không. Chỉ tài khoản ACTIVE nhận email; tài khoản chỉ đăng nhập bằng Google cũng nhận được và đặt được mật khẩu.
  - Email do Identity gửi qua SMTP sau khi đã trả response (mặc định vào Mailpit), không đi qua notification-service vì service đó lưu nội dung email vào database. Gửi lỗi chỉ ghi log tên lỗi, không thử lại; người dùng yêu cầu link mới.
  - Link có dạng `<WEB_BASE_URL>/reset-password#token=<token>`. Token nằm sau `#` nên trình duyệt không gửi nó lên server, không lọt vào log hay header `Referer`. Database chỉ lưu SHA-256 của token.
  - Link dùng được một lần, hết hạn sau `RESET_LINK_TTL_MINUTES` (mặc định 30 phút). Yêu cầu link mới làm các link cũ của tài khoản đó hết dùng được.
  - `POST /auth/password/reset` nhận `{token, password}`; mật khẩu mới theo quy tắc đăng ký (10–128). Thành công: đổi mật khẩu, đánh dấu mọi link của tài khoản đã dùng, thu hồi mọi refresh session (đăng xuất mọi thiết bị). Access Token đã cấp vẫn dùng được đến khi hết hạn (tối đa 15 phút).
  - Link chưa từng cấp, sai dạng, đã dùng, hết hạn, đã bị link mới thay hoặc thuộc tài khoản DISABLED đều trả cùng 400 `RESET_LINK_INVALID`. Hai request cùng một link chạy song song chỉ một cái thành công.
- **Xác minh email (DEC-33):**
  - `User` có `emailVerified` (boolean). Order không nhận `POST /orders` của CUSTOMER khi `emailVerified` là `false`: 403 `EMAIL_NOT_VERIFIED`. Xem giá (`/orders/quote`), giỏ hàng, đánh giá, hỏi đáp không bị chặn.
  - `POST /auth/register` nhận thêm `locale` (`vi`/`en`, mặc định `vi`) và gửi email xác minh sau khi trả response. Link `<WEB_BASE_URL>/verify-email#token=<token>`, token như link đặt lại mật khẩu (256 bit, chỉ lưu SHA-256), hết hạn sau `VERIFY_LINK_TTL_HOURS` (mặc định 24 giờ). Không gửi tới tên miền dành riêng cho ví dụ, kiểm thử (`example.com|net|org`, `*.test`, `*.example`, `*.invalid`, `*.localhost`).
  - `POST /auth/email/verify` nhận `{token}`. Link chưa từng cấp, sai dạng, đã dùng, hết hạn, đã bị link mới thay, hoặc thuộc tài khoản DISABLED đều trả cùng 400 `VERIFY_LINK_INVALID`. Bấm lại link của tài khoản đã xác minh vẫn trả 204.
  - `POST /users/me/email-verification` nhận `{locale}`, cần Bearer: cấp link mới (link cũ hết dùng được) và gửi email. Đã xác minh trả 409 `EMAIL_ALREADY_VERIFIED`.
  - Email cũng được coi là đã xác minh khi: đăng ký bằng Google, liên kết Google cùng email, đặt lại mật khẩu thành công, ADMIN gọi `POST /admin/users/email-verification` `{email}` (404 nếu không có tài khoản), hoặc tài khoản được tạo bằng `create-admin`. Tài khoản có trước DEC-33 được coi là đã xác minh.
- **Đồng ý xử lý dữ liệu cá nhân (DEC-35):**
  - `POST /auth/register` bắt buộc có `acceptedPolicyVersion`: ngày của bản chính sách người dùng đã đánh dấu đồng ý (dạng `YYYY-MM-DD`, ví dụ `2026-12-16`). Thiếu hoặc sai dạng trả 400 `VALIDATION_ERROR`, không tạo tài khoản. Identity lưu thời điểm và phiên bản.
  - `User` có `privacyPolicyVersion` (string hoặc `null`). `null` là chưa từng đồng ý: tài khoản có trước DEC-35 hoặc tạo bằng Google. Web hỏi lại ở trang Tài khoản.
  - `POST /users/me/privacy-consent` nhận `{policyVersion}`, cần Bearer, tài khoản ACTIVE; ghi đè lần đồng ý trước bằng phiên bản mới.
- Đăng nhập Google, liên kết tài khoản và `GET /users/me/identities` nằm ở mục 5A.

## 5C. Thanh toán chuyển khoản qua payOS

- **Luồng:** đơn `paymentMethod=PAYOS` giữ hàng xong thì Order gửi `InitializePayOsPayment`. Payment tạo link payOS (`PAYOS_MODE=live`) hoặc link giả (`stub`, mặc định), lưu `checkoutUrl`, `qrCode` và `expiresAt = lúc tạo + PAYOS_LINK_TTL_SECONDS` (mặc định 900 giây). Đơn ở PROCESSING; web mở `/orders/{id}/pay`, vẽ mã VietQR và hỏi lại trạng thái mỗi 4 giây.
- **Webhook `POST /webhooks/payos`:** nằm trên payment-service (cổng 3005), không qua Gateway, vì chỉ payOS gọi và chữ ký HMAC-SHA256 bằng `PAYOS_CHECKSUM_KEY` là cách xác thực duy nhất. Khi chạy ở máy, mở cổng 3005 ra Internet bằng một tunnel và khai báo URL `https://<tunnel>/webhooks/payos` trong trang quản lý payOS.
  - Sai chữ ký: 401 `AUTH_INVALID`. Chưa cấu hình khóa hoặc DB không sẵn sàng: 503.
  - Hợp lệ: 200 `{"outcome": "applied" | "duplicate" | "ignored"}`. `duplicate` khi payment đã `SUCCEEDED`. `ignored` khi `success` không phải `true`, `data.code` khác `"00"`, hoặc `orderCode` không thuộc payment PAYOS nào (ví dụ dữ liệu thử payOS gửi lúc đăng ký webhook).
  - Số tiền khác số tiền của payment: 409 `AMOUNT_MISMATCH`, payment giữ PENDING để người kiểm tra.
  - Tiền về khi payment đã hết hạn: trả `ignored` và ghi log lỗi `payos_paid_after_close`; khoản này phải hoàn tay.
- **Hết hạn:** worker của Payment chuyển payment còn PENDING sang FAILED (`PAYOS_LINK_EXPIRED`) sau `expiresAt + PAYOS_LATE_WEBHOOK_SECONDS` (mặc định 120 giây, để webhook đến muộn vẫn được nhận). Order nhận `PaymentFailed`, hủy đơn và trả hàng về kho.
- **payOS lỗi:** không gọi được payOS, payOS trả 429/5xx hoặc trả dữ liệu hỏng thì lệnh được xử lý lại sau 5 giây, đơn vẫn chờ. payOS từ chối hẳn (4xx, `code` khác `"00"`) thì payment FAILED (`PAYOS_LINK_FAILED`) và đơn bị hủy.
- **Hoàn tiền:** payOS không có API hoàn tiền, nên đơn PAYOS không có thao tác CANCEL sau khi đã thanh toán; cửa hàng giao đơn như bình thường.

## 5D. Sổ địa chỉ (Identity)

Mỗi khách lưu tối đa 10 địa chỉ giao hàng. Đơn hàng chỉ chép địa chỉ lúc đặt, không trỏ tới dòng trong sổ, nên sửa hoặc xóa địa chỉ không đổi đơn cũ. Mọi route cần Bearer của tài khoản ACTIVE (DISABLED trả 403 `FORBIDDEN`) và trả `Cache-Control: no-store`. Địa chỉ của người khác trả 404 `NOT_FOUND`, giống như id không tồn tại. Admin không có route xem sổ của khách; admin chỉ thấy địa chỉ đã chép vào đơn.

- **`Address`:** `{id, label, recipientName, phone, provinceCode, provinceName, wardCode, wardName, streetAddress, fullAddress, isDefault, current, createdAt, updatedAt}`. `current: false` nghĩa là mã phường/xã không còn trong danh mục (sau khi danh mục được cập nhật); khi đó `provinceName`/`wardName`/`fullAddress` có thể là `null` và web yêu cầu sửa trước khi dùng.
- **`POST`:** nhận `{label?, recipientName, phone, provinceCode, wardCode, streetAddress, isDefault?}`. Quy tắc giống người nhận của đơn; `label` tối đa 40 ký tự, chuỗi rỗng thành `null`; số điện thoại được bỏ khoảng trắng, dấu chấm, gạch và ngoặc. Địa chỉ đầu tiên luôn là mặc định. Đủ 10 thì trả 409 `ADDRESS_LIMIT_REACHED`; giới hạn được kiểm khi đang khóa dòng user nên hai request đồng thời không vượt được 10.
- **`PATCH`:** gửi ít nhất một field. `provinceCode` và `wardCode` phải gửi cùng nhau; chỉ `label` được là `null`; `isDefault` chỉ nhận `true` (đặt địa chỉ khác làm mặc định để đổi).
- **`DELETE`:** xóa địa chỉ mặc định thì địa chỉ cập nhật gần nhất còn lại thành mặc định.
- Danh sách xếp địa chỉ mặc định trước, rồi theo thời gian cập nhật mới nhất. Database chỉ cho một địa chỉ mặc định mỗi user (unique index một phần).

## 5E. Đánh giá sản phẩm (Order)

Chỉ khách đã nhận hàng mới viết được (DEC-25). Đọc không cần đăng nhập.

- **`Review`:** `{id, authorName, rating, comment, createdAt, updatedAt}`. `authorName` là tên rút gọn ("T. H. Thông") hoặc `null`; `comment` có thể `null`. Không có `customerId`.
- **`RatingSummary`:** `{productId, count, average, distribution}`. `average` là chuỗi một chữ số thập phân ("4.5") hoặc `null` khi chưa có đánh giá; `distribution` là số đánh giá 1 sao đến 5 sao. Chỉ tính đánh giá đang hiện.
- **`GET /products/{id}/reviews`:** `{summary, items, page, pageSize, total}`; `pageSize` 1–50, mặc định 10. Sản phẩm không có đánh giá vẫn trả 200 với danh sách rỗng (Order không hỏi Catalog sản phẩm có tồn tại không). `Cache-Control: public, max-age=60`.
- **`GET /reviews/summary`:** lặp `productId` 1–100 lần; id trùng được gộp; sản phẩm chưa có đánh giá vẫn có mục với `count: 0`.
- **`GET .../reviews/mine`:** `{canReview, review, hidden}`. `canReview` cho biết khách có đơn COMPLETED chứa sản phẩm; `hidden` là `true` khi admin đã ẩn đánh giá của khách. Tài khoản ADMIN gọi các route `mine` bị 403.
- **`PUT .../reviews/mine`:** body `{rating, comment?}`; `rating` là số nguyên 1–5 (chuỗi hay số thực bị 400), `comment` tối đa 1.000 ký tự sau khi bỏ khoảng trắng hai đầu, rỗng thành `null`. Chưa đủ điều kiện trả 403 `REVIEW_NOT_ALLOWED`. Đã có thì thay nội dung, giữ `createdAt` và trạng thái ẩn. Trả `MyReview`.
- **`DELETE .../reviews/mine`:** 204; chưa có đánh giá thì 404 `NOT_FOUND`.
- **Admin:** `GET /admin/reviews` trả `{items:[AdminReview], page, pageSize, total}` (`pageSize` tối đa 100, mặc định 20). `AdminReview` thêm `productId`, `productName`, `customerId`, `isHidden`. Lọc bằng `hidden=true|false` và `productId`. `PATCH /admin/reviews/{id}` nhận `{isHidden}` và trả `AdminReview`; id không có trả 404.
- Route khách và admin trả `Cache-Control: no-store`. Gateway chuyển tiếp route công khai không kèm token và chỉ giữ cache công khai khi Order trả 200.

## 5F. Báo cáo doanh thu (Order)

Chỉ ADMIN (khách bị 403), `Cache-Control: no-store` (DEC-27).

- **Query:** `from`, `to` (bắt buộc, `YYYY-MM-DD`, từ 2000-01-01 đến 2100-12-31, `to` không trước `from`), `groupBy` = `DAY` (mặc định) hoặc `MONTH`. Theo ngày tối đa 366 ngày, theo tháng tối đa 36 tháng; vượt thì 400 `VALIDATION_ERROR`. Hai ngày là ngày theo giờ Việt Nam, tính cả hai đầu.
- **`RevenueReport`:** `{from, to, groupBy, timeZone:"Asia/Ho_Chi_Minh", totals, series, topProducts}`.
- **`totals`:** `{orderCount, revenueAmount, subtotalAmount, discountAmount, shippingFeeAmount, itemsSold, averageOrderAmount}` của các đơn `COMPLETED` có `completed_at` trong khoảng. `revenueAmount = subtotalAmount − discountAmount + shippingFeeAmount`. `averageOrderAmount` làm tròn xuống, `"0"` khi không có đơn.
- **`series`:** mỗi ngày (`YYYY-MM-DD`) hoặc tháng (`YYYY-MM`) của khoảng một mục `{period, orderCount, revenueAmount}`, kể cả kỳ bằng 0, theo thứ tự thời gian.
- **`topProducts`:** tối đa 10 `{productId, productName, productSku, quantity, revenueAmount}`, nhiều số lượng trước. `revenueAmount` là tiền hàng trước giảm giá của đơn.
- Tiền là chuỗi chữ số như mọi nơi khác. Gateway chỉ chuyển tiếp `from`, `to`, `groupBy`.

## 5G. Trang chủ: nổi bật và bán chạy

DEC-28.

- **Nổi bật (Catalog):** `Product` có `isFeatured` (boolean). `ProductInput` nhận `isFeatured` (mặc định `false`), `ProductPatch` nhận `isFeatured` hoặc bỏ qua; giá trị không phải boolean JSON bị 400. `GET /products` và `GET /admin/products` lọc bằng `featured=true|false`; giá trị khác bị 400.
- **`GET /best-sellers` (Order, công khai):** `limit` 1–12, mặc định 8; ngoài khoảng hoặc không phải số bị 400. Trả `{days: 30, productIds: [uuid]}`, nhiều số lượng bán trước, chỉ tính đơn `COMPLETED` hoàn thành trong 30 ngày qua. Không có số lượng, tên hay tiền. `Cache-Control: public, max-age=300`; database lỗi trả 503. Gateway chỉ chuyển tiếp `limit`, không kèm token.

## 5H. Lọc theo thông số (Catalog)

DEC-29.

- **`GET /products?spec=Key:Value`:** lặp tối đa 10 lần; tách ở dấu `:` đầu tiên, bỏ khoảng trắng hai đầu. Thiếu `:`, tên hoặc giá trị rỗng, tên quá 100 hay giá trị quá 500 ký tự, hơn 10 lần: 400 `VALIDATION_ERROR`. Cùng tên là "hoặc", khác tên là "và"; so đúng chuỗi (phân biệt hoa thường) với giá trị đã bỏ khoảng trắng hai đầu. Dùng chung với `q`, `categoryId`, giá, `sort`, `featured`. Gateway chuyển tiếp đủ mọi giá trị của một tham số lặp lại (trước đây chỉ giữ giá trị cuối).
- **`GET /products/facets`:** nhận `q`, `categoryId`, `minPrice`, `maxPrice` như danh sách. Trả `{items:[{key, values:[{value, count}]}]}` của các sản phẩm ACTIVE khớp. `count` là số sản phẩm. Chỉ có tên với 2–20 giá trị và không chứa `:`; tối đa 8 tên, nhiều sản phẩm trước, bằng nhau thì theo tên; giá trị nhiều sản phẩm trước, rồi theo chữ. Không có sản phẩm thì `items` rỗng.

## 5I. Sản phẩm tương tự và mua kèm

DEC-30.

- **`GET /products/{id}/related` (Catalog):** `limit` 1–8, mặc định 4; sai thì 400. Trả `{items:[Product]}` gồm sản phẩm ACTIVE khác cùng danh mục, nhiều thông số trùng (tên và giá trị) trước, rồi giá gần nhất, rồi mới nhất. Sản phẩm gốc không có hoặc không ACTIVE thì 404.
- **`GET /products/{id}/bought-together` (Order, công khai):** `limit` 1–8, mặc định 4; sai thì 400. Trả `{days: 180, productIds}`: sản phẩm nằm chung đơn `COMPLETED` (hoàn thành trong 180 ngày qua) với sản phẩm này ở ít nhất 2 đơn, nhiều đơn trước. Không có số liệu. `Cache-Control: public, max-age=300`; database lỗi trả 503. Gateway chỉ chuyển tiếp `limit`, không kèm token.

## 5J. Hỏi đáp sản phẩm (Order)

DEC-31.

- **`Question`:** `{id, authorName, question, answer, createdAt, answeredAt}`; không có `customerId`. `answer` và `answeredAt` là `null` khi chưa trả lời.
- **`GET /products/{id}/questions`:** chỉ câu đã trả lời và không bị ẩn, trả lời mới nhất trước. `pageSize` 1–50, mặc định 10. `Cache-Control: public, max-age=60`. Gateway không kèm token.
- **`GET .../questions/mine`:** `{items:[MyQuestion], canAsk}`; `MyQuestion` thêm `isHidden`. `canAsk` là `false` khi khách có 3 câu chưa trả lời. **`POST .../questions/mine`:** body `{question}` 1–500 ký tự sau khi bỏ khoảng trắng hai đầu; trả 201 `MyQuestion`. Sản phẩm không bán: 404; Catalog lỗi: 503; quá 3 câu chờ: 409 `QUESTION_LIMIT`. Tài khoản ADMIN gọi các route `mine` bị 403.
- **Admin:** `GET /admin/questions` trả `{items:[AdminQuestion], page, pageSize, total}` (`pageSize` tối đa 100, mặc định 20); `AdminQuestion` thêm `productId`, `productName`, `customerId`, `isHidden`. `state=PENDING` (chưa trả lời, chưa ẩn; cũ nhất trước), `ANSWERED`, `HIDDEN`; không có `state` thì mọi câu, mới nhất trước. `PUT /admin/questions/{id}/answer` nhận `{answer}` 1–2.000 ký tự; `PATCH /admin/questions/{id}` nhận `{isHidden}`. Id không có trả 404.
- Route khách và admin trả `Cache-Control: no-store`.

## 5K. Tra cứu đơn không cần đăng nhập (Order)

Theo DEC-32.

- **`POST /order-lookup`:** body `{orderNumber, phone}`. Mã đơn là 32 ký tự hex in trong email xác nhận; không phân biệt hoa thường, bỏ qua khoảng trắng, dấu `-` và `#` ở đầu. Số điện thoại chỉ so phần chữ số; `+84`/`84` coi như số 0 đầu.
- **Trả về 200 `TrackedOrder`:** mã đơn, trạng thái, phương thức và trạng thái thanh toán, tên người nhận rút gọn ("K. T. A"), sản phẩm (tên, số lượng, thành tiền), tiền hàng, giảm giá, phí giao, tổng, thời điểm đặt và lịch sử trạng thái (chỉ trạng thái và thời điểm). Không trả địa chỉ, số điện thoại, ghi chú, id khách, id đơn, lý do hủy hay mã giảm giá. Response `Cache-Control: no-store`.
- **Lỗi:** body sai dạng 400 `VALIDATION_ERROR`. Mã không có và số điện thoại sai đều trả **cùng một** 404 `NOT_FOUND` (`No order matches this number and phone`) để không lộ mã nào có thật. Sau 5 lần sai với một mã đơn trong 15 phút, mã đó bị từ chối 429 `RATE_LIMITED` (kể cả khi số điện thoại đúng) đến hết cửa sổ; `details.retryAfterSeconds` cho biết phải chờ bao lâu. Bộ đếm nằm trong bộ nhớ từng tiến trình Order.
- Gateway chuyển thẳng, không cần token.

## 6. API nội bộ

Chỉ mạng nội bộ + xác thực service, không đưa qua routing public:

- Catalog `POST /internal/products/batch`: lấy id/SKU/tên/status/price/currency/version cho tối đa 50 sản phẩm, xác thực bằng Bearer service credential. Contract trong [Catalog internal OpenAPI](catalog-internal.openapi.yaml); caller là Inventory (INV-01) và Order (báo giá, snapshot).
- Inventory `POST /internal/availability/batch`: trạng thái có thể bán theo danh sách ID (tối đa 50); không giữ hàng. Caller là Catalog, gửi `INVENTORY_SERVICE_TOKEN` (bằng `INVENTORY_CATALOG_TOKEN` của Inventory). Catalog điền `availability` của sản phẩm: có bản ghi kho và còn > 0 → `IN_STOCK`; có bản ghi nhưng = 0 → `OUT_OF_STOCK`; chưa khởi tạo kho, chưa cấu hình token hoặc Inventory lỗi/chậm quá `AVAILABILITY_TIMEOUT_SECONDS` → `UNKNOWN`. Trang sản phẩm không bao giờ lỗi vì Inventory; Order vẫn kiểm tra tồn kho khi đặt.
- Inventory `GET /internal/reservations/by-order/{orderId}`: đối chiếu reservation khi tiến trình treo.
- Payment `GET /internal/payments/by-order/{orderId}`: đối chiếu trạng thái/version và refund nếu có.

Step 14 có [OpenAPI recovery dự thảo](order-recovery.openapi.yaml) và caller Order. Producer cần xác nhận/triển khai response/auth. Trạng thái kết thúc cần kèm message kết quả gốc để replay qua inbox; PENDING chỉ được phản chiếu khi khớp đúng command/operation/số tiền. 404/timeout không tự tạo PaymentFailed hoặc hủy đơn. Endpoint nội bộ không được route qua Gateway.

MVP có thể dùng credential riêng từng caller trong secret cấu hình, truyền qua TLS khi qua host; không dùng chung JWT khách làm credential service. Rotation và giới hạn caller/route phải được ghi khi dựng môi trường. Các API internal cần đặc tả OpenAPI riêng trước khi triển khai caller, tránh đưa secret scheme vào API công khai.
