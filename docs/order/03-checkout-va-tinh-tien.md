# 03 — Checkout, báo giá và tạo đơn

[Mục lục](README.md) · Trước: [Trạng thái](02-nghiep-vu-va-trang-thai.md) · Tiếp: [HTTP](04-http-api.md)

## 1. Hai bước tách biệt

**Quote:** khách gửi sản phẩm/số lượng, tỉnh giao hàng và coupon nếu có. Order lấy sản phẩm hiện tại từ Catalog, tính giá/ship/giảm giá và trả báo giá. Chưa có đơn và chưa giữ hàng. Quote không bảo đảm tồn kho đến lúc đặt.

Adapter gọi Catalog `POST /internal/products/batch` với `productIds` và Bearer service token. Thiếu sản phẩm hoặc sản phẩm không ACTIVE trả 404; response sai cấu trúc/trùng SKU/không đúng batch hay phụ thuộc lỗi trả 503. Không dùng giá từ giỏ trình duyệt để thay thế khi Catalog lỗi.

**Create:** khách gửi những giá/phí/giảm giá đã xác nhận. Order kiểm tra lại rồi mới ghi nhận đơn. Như vậy khách không bị âm thầm mua theo giá khác khi Catalog hay coupon vừa thay đổi.

## 2. Quy tắc dữ liệu và tiền

- Một yêu cầu có 1–50 dòng, mỗi dòng 1–999 sản phẩm; không lặp `productId`. Snapshot cũng không cho lặp SKU.
- Tiền là số nguyên VND trong Python/PostgreSQL; trên JSON là chuỗi chữ số, ví dụ `"210000"`. Không dùng số thực để tính tiền.
- Giá trị bị giới hạn theo `BIGINT`; dòng tiền và tổng tiền đều được kiểm tra tránh tràn.
- Giá, SKU, tên, `catalogVersion` do Catalog cung cấp. Client gửi giá kỳ vọng để so sánh, không được quyết định giá bán.

```text
lineTotalAmount = unitPriceAmount × quantity
subtotalAmount = tổng lineTotalAmount
totalAmount = subtotalAmount − discountAmount + shippingFeeAmount
0 ≤ discountAmount ≤ subtotalAmount
```

Ví dụ xuyên suốt: `200000 − 20000 + 30000 = 210000`.

## 3. Địa chỉ và phí ship

Đầu vào người nhận gồm `name`, `phone`, `provinceCode`, `wardCode`, `streetAddress`. Mã tỉnh có 2 chữ số, phường/xã 5 chữ số và phải đúng cặp trong danh mục 34 tỉnh của repository. Đây là kiểm tra danh mục trong code, không gọi hệ thống vận chuyển.

Tên 1–150 ký tự, điện thoại dạng `+` tùy chọn và 8–15 chữ số, đường/số nhà 3–300 ký tự. Order lưu địa chỉ ghép đầy đủ cùng mã tỉnh/phường; đơn cũ có thể thiếu hai mã này.

Phí chia ba vùng: cùng tỉnh cửa hàng, cùng miền, khác miền. `SHIPPING_ORIGIN_PROVINCE` mặc định `79`; **không có phí ship mặc định**. Mỗi phí vùng chưa đặt sẽ dùng `SHIPPING_FEE_AMOUNT`; thiếu phí cần thiết thì quote không sẵn sàng.

Quote chưa có tỉnh trả mức cao nhất trong ba phí. Nếu có `FREE_SHIPPING_MIN_SUBTOTAL`, đạt ngưỡng tiền hàng **trước coupon** thì miễn ship. Coupon không làm thay đổi điều kiện miễn ship.

## 4. Coupon

Mã được trim và đổi sang chữ hoa; dài 3–32 ký tự thuộc chữ/số/`-`/`_`, bắt đầu bằng chữ hoặc số. Coupon giảm theo phần trăm hoặc số tiền cố định; phần trăm có thể kèm trần giảm. Chỉ giảm tiền hàng; không giảm phí ship. Phần trăm được làm tròn xuống đơn vị VND, mức giảm bị chặn không quá subtotal; xem [`domain/coupons.py`](../../apps/order-service/src/commerce_order/domain/coupons.py).

Trước khi áp dụng, kiểm tra: tồn tại và đang bật, đã đến giờ bắt đầu, chưa hết hạn, đạt tiền hàng tối thiểu, còn lượt chung và còn lượt của khách. Thời gian lấy từ DB.

Quote chỉ tham khảo lượt dùng; create khóa dòng coupon để hai khách không cùng lấy lượt cuối. Một lượt dùng là một đơn có coupon chưa `CANCELLED` hoặc `REJECTED`. Vì vậy đơn `CANCELLING` vẫn giữ lượt; sau hủy xong lượt mới được trả lại qua cách đếm dữ liệu, không cần bộ đếm riêng.

Admin tạo/sửa coupon qua API. Sửa cần `expectedVersion`; mã và kiểu giảm được giữ cố định, muốn đổi loại ưu đãi thì tạo mã mới.

## 5. Tạo đơn thực thi thế nào?

1. Xác minh CUSTOMER qua Identity. Khi tạo đơn, `emailVerified` phải là `true`.
2. Kiểm tra `Idempotency-Key`; nếu đã chấp nhận cùng key/body thì trả lại kết quả đã lưu.
3. Gọi Catalog để lấy quote mới, dùng tỉnh từ địa chỉ người nhận. Không giữ transaction/khóa DB trong lúc gọi mạng.
4. Mở transaction, kiểm tra replay lần nữa; so sánh số lượng, đơn giá, `catalogVersion`, phí ship với giá trị kỳ vọng.
5. Nếu có coupon, khóa/kiểm tra lại và so sánh `expectedDiscountAmount`.
6. Ghi đồng thời đơn, items, workflow, lịch sử ban đầu, kết quả idempotency, outbox `ReserveStock` và event `OrderStatusChanged`.
7. Commit rồi trả **202**, gồm `orderId`, `orderNumber`, `status: PROCESSING`.

`orderNumber` hiện là UUID ngẫu nhiên bỏ dấu gạch, viết hoa, dài 32 ký tự. Không phải số thứ tự tăng dần.

Giá/phí/version hoặc số giảm khác kỳ vọng → **409 `PRICE_CHANGED`**, có `details.quote` để khách xem và xác nhận lại. Coupon không còn hợp lệ trả lỗi coupon riêng. Sau timeout chưa rõ kết quả, gửi lại nguyên key/body; xem [phần 07](07-do-tin-cay-va-phuc-hoi.md).

## 6. Ví dụ request tạo đơn

Các mã/giá dưới đây chỉ minh họa cấu trúc; thực tế phải lấy từ quote và danh mục địa chỉ hiện có.

```json
{
  "items": [{
    "productId": "11111111-1111-4111-8111-111111111111",
    "quantity": 2,
    "expectedUnitPriceAmount": "100000",
    "expectedCatalogVersion": 3
  }],
  "expectedShippingFeeAmount": "30000",
  "recipient": {
    "name": "Nguyễn An",
    "phone": "0901234567",
    "provinceCode": "79",
    "wardCode": "25747",
    "streetAddress": "123 Đường Ví Dụ"
  },
  "paymentMethod": "COD",
  "couponCode": "SALE10",
  "expectedDiscountAmount": "20000",
  "locale": "vi",
  "note": "Gọi trước khi giao"
}
```

Nguồn: [`api/schemas.py`](../../apps/order-service/src/commerce_order/api/schemas.py), [`services/quote.py`](../../apps/order-service/src/commerce_order/services/quote.py), [`services/persistence.py`](../../apps/order-service/src/commerce_order/services/persistence.py), [`domain/shipping.py`](../../apps/order-service/src/commerce_order/domain/shipping.py), [`services/coupons.py`](../../apps/order-service/src/commerce_order/services/coupons.py).
