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

