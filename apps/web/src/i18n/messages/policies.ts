import type { Locale } from "../config";

/**
 * The shop's policies (DEC-35), one text per language. They describe what the site really does;
 * change them together with the behaviour, and bump POLICY_VERSION when the meaning changes:
 * Identity stores the version each customer agreed to.
 */
export const POLICY_VERSION = "2026-12-16";
export const POLICY_SLUGS = ["terms", "privacy", "returns", "shipping"] as const;
export type PolicySlug = (typeof POLICY_SLUGS)[number];
export type Policy = { title: string; summary: string; sections: { heading: string; body: string[] }[] };

const vi: Record<PolicySlug, Policy> = {
  terms: {
    title: "Điều khoản sử dụng",
    summary: "Quy định khi dùng website và đặt hàng tại cửa hàng.",
    sections: [
      { heading: "Phạm vi", body: ["Điều khoản này áp dụng khi bạn xem hàng, tạo tài khoản và đặt hàng trên website. Khi đăng ký hoặc đặt hàng, bạn đồng ý với điều khoản này và với Chính sách bảo mật."] },
      { heading: "Tài khoản", body: ["Bạn cần một tài khoản với email đã xác minh để đặt hàng. Bạn chịu trách nhiệm giữ mật khẩu của mình và thông tin đăng ký phải là thông tin thật.", "Cửa hàng có thể khóa tài khoản dùng sai mục đích, ví dụ đặt đơn giả nhiều lần hoặc dùng thông tin của người khác."] },
      { heading: "Giá và đơn hàng", body: ["Giá hiển thị đã gồm VAT (nếu có), tính bằng đồng Việt Nam. Giá và phí giao hàng được chốt lúc bạn bấm Đặt hàng; nếu giá đổi sau khi bạn xem, website báo để bạn xác nhận lại.", "Đơn hàng được giữ hàng ngay khi đặt. Cửa hàng xác nhận đơn trước khi chuẩn bị và giao. Cửa hàng có thể từ chối đơn khi hết hàng hoặc thông tin giao hàng không liên lạc được, và báo cho bạn qua email."] },
      { heading: "Thanh toán", body: ["Bạn có thể trả tiền mặt khi nhận hàng (COD) hoặc chuyển khoản qua mã VietQR của payOS. Website không nhận và không lưu số thẻ ngân hàng."] },
      { heading: "Hủy đơn", body: ["Bạn tự hủy được đơn khi đơn còn chờ cửa hàng xác nhận. Đơn đã chuyển khoản qua payOS không hủy trên website được; hãy liên hệ cửa hàng để được hoàn tiền thủ công."] },
      { heading: "Đánh giá và hỏi đáp", body: ["Đánh giá và câu hỏi của bạn hiện công khai với tên rút gọn. Không đăng nội dung xúc phạm, quảng cáo hay thông tin cá nhân của người khác; cửa hàng có thể ẩn những nội dung đó."] },
      { heading: "Thay đổi điều khoản", body: ["Khi điều khoản thay đổi, ngày cập nhật ở đầu trang sẽ đổi theo. Đơn đã đặt vẫn theo điều khoản lúc đặt."] },
    ],
  },
  privacy: {
    title: "Chính sách bảo mật",
    summary: "Cửa hàng thu thập dữ liệu cá nhân nào, dùng để làm gì và quyền của bạn.",
    sections: [
      { heading: "Dữ liệu thu thập", body: ["Khi đăng ký: họ tên, email và mật khẩu (chỉ lưu dạng băm, không ai đọc được). Khi đăng nhập bằng Google: họ tên, email và mã tài khoản Google.", "Khi đặt hàng: tên, số điện thoại, địa chỉ người nhận, ghi chú và các sản phẩm trong đơn. Sổ địa chỉ lưu các địa chỉ bạn chọn giữ lại.", "Khi dùng website: giỏ hàng và sản phẩm vừa xem chỉ lưu trên trình duyệt của bạn; cookie phiên đăng nhập là cookie cần thiết, không dùng để quảng cáo."] },
      { heading: "Mục đích", body: ["Dữ liệu được dùng để tạo và bảo vệ tài khoản, giao hàng, liên hệ về đơn hàng, gửi email xác nhận và báo trạng thái đơn, và giải quyết khiếu nại. Cửa hàng không bán dữ liệu của bạn và không gửi email quảng cáo."] },
      { heading: "Chia sẻ", body: ["Dữ liệu chỉ được chia sẻ ở mức cần thiết với: đơn vị giao hàng (tên, số điện thoại, địa chỉ người nhận); payOS khi bạn chọn chuyển khoản (mã đơn và số tiền); nhà cung cấp dịch vụ email để gửi thư cho bạn; Google khi bạn chọn đăng nhập bằng Google. Cửa hàng cung cấp dữ liệu cho cơ quan nhà nước khi pháp luật yêu cầu."] },
      { heading: "Lưu trữ và bảo vệ", body: ["Dữ liệu tài khoản lưu đến khi bạn yêu cầu xóa. Dữ liệu đơn hàng lưu theo thời hạn kế toán, thuế của pháp luật. Mật khẩu được băm, kết nối được mã hóa, và chỉ nhân viên cần cho công việc mới xem được đơn hàng."] },
      { heading: "Quyền của bạn", body: ["Theo Nghị định 13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân, bạn có quyền được biết, đồng ý hoặc rút lại đồng ý, xem và sửa dữ liệu, yêu cầu xóa, hạn chế hoặc phản đối việc xử lý, và khiếu nại. Bạn sửa sổ địa chỉ trong trang Tài khoản; các yêu cầu khác gửi cho cửa hàng qua nút Chat hoặc trả lời email đơn hàng. Rút lại đồng ý thì cửa hàng không thể tiếp tục giao đơn đang xử lý cho bạn."] },
      { heading: "Sự đồng ý", body: ["Khi đăng ký, bạn đánh dấu đồng ý với chính sách này; cửa hàng lưu thời điểm và phiên bản chính sách bạn đã đồng ý."] },
    ],
  },
  returns: {
    title: "Chính sách đổi trả",
    summary: "Khi nào được đổi, trả hàng và cách gửi yêu cầu.",
    sections: [
      { heading: "Kiểm tra khi nhận", body: ["Bạn được xem hàng trước khi trả tiền với đơn COD. Nếu hàng sai mẫu, thiếu hoặc vỡ hỏng do vận chuyển, hãy từ chối nhận hoặc báo cửa hàng trong 48 giờ, kèm ảnh chụp."] },
      { heading: "Đổi trả trong 7 ngày", body: ["Trong 7 ngày kể từ khi nhận, sản phẩm lỗi do nhà sản xuất được đổi sản phẩm mới cùng loại, hoặc trả lại và hoàn tiền nếu hết hàng để đổi. Sản phẩm cần còn đủ hộp, phụ kiện, quà tặng kèm và không có dấu hiệu va đập, vào nước."] },
      { heading: "Không áp dụng", body: ["Không đổi trả khi lỗi do người dùng (rơi, vỡ, cháy nổ do nguồn điện), sản phẩm đã bị sửa chữa ở nơi khác, hoặc chỉ vì không còn muốn dùng sau khi đã mở niêm phong."] },
      { heading: "Bảo hành", body: ["Sau 7 ngày, sản phẩm được bảo hành theo chính sách của hãng và thời hạn ghi trên phiếu hoặc tem bảo hành."] },
      { heading: "Cách gửi yêu cầu và hoàn tiền", body: ["Liên hệ cửa hàng qua nút Chat hoặc trả lời email đơn hàng, kèm mã đơn. Cửa hàng chịu phí gửi hàng khi lỗi do cửa hàng hoặc nhà sản xuất. Tiền được hoàn bằng chuyển khoản trong 7 ngày làm việc sau khi cửa hàng nhận lại hàng."] },
    ],
  },
  shipping: {
    title: "Chính sách giao hàng",
    summary: "Phí giao hàng, nơi giao và thời gian dự kiến.",
    sections: [
      { heading: "Phạm vi giao", body: ["Cửa hàng giao đến 34 tỉnh, thành phố trên toàn quốc theo danh mục đơn vị hành chính hai cấp từ ngày 1/7/2025."] },
      { heading: "Phí giao hàng", body: ["Phí tính theo vùng của tỉnh nhận so với tỉnh của cửa hàng: cùng tỉnh, cùng miền hoặc khác miền. Phí của đơn hiện ở trang Đặt hàng khi bạn chọn tỉnh, trước khi bấm Đặt hàng.", "Đơn có tiền hàng từ mức cửa hàng công bố được miễn phí giao hàng; trang Đặt hàng cho biết còn thiếu bao nhiêu. Mã giảm giá không làm thay đổi phí giao hàng."] },
      { heading: "Thời gian giao", body: ["Đơn được xác nhận trong giờ làm việc. Thời gian giao dự kiến 1–2 ngày trong tỉnh, 2–4 ngày cùng miền và 3–6 ngày khác miền, có thể lâu hơn vào dịp lễ hoặc khi thời tiết xấu."] },
      { heading: "Theo dõi đơn", body: ["Bạn theo dõi đơn ở trang Đơn của tôi, hoặc tại trang Tra cứu đơn hàng bằng mã đơn và số điện thoại mà không cần đăng nhập. Mỗi lần đơn đổi trạng thái, cửa hàng gửi email cho bạn."] },
      { heading: "Không giao được", body: ["Nếu không liên lạc được người nhận sau nhiều lần, đơn được trả về cửa hàng và bị hủy; đơn đã chuyển khoản được hoàn tiền sau khi trừ phí giao hàng đã phát sinh."] },
    ],
  },
};

const en: Record<PolicySlug, Policy> = {
  terms: {
    title: "Terms of use",
    summary: "The rules for using the website and ordering from the shop.",
    sections: [
      { heading: "Scope", body: ["These terms apply when you browse, create an account and order on the website. By signing up or ordering you accept these terms and the Privacy policy."] },
      { heading: "Accounts", body: ["You need an account with a verified email to order. You are responsible for keeping your password safe, and your sign-up details must be real.", "The shop may disable accounts that are misused, for example for repeated fake orders or someone else's details."] },
      { heading: "Prices and orders", body: ["Prices include VAT where it applies and are in Vietnamese dong. The price and delivery fee are fixed when you press Place order; if a price changed after you looked, the website asks you to confirm again.", "Stock is held as soon as you order. The shop confirms an order before preparing and sending it. It may refuse an order when stock runs out or the recipient cannot be reached, and tells you by email."] },
      { heading: "Payment", body: ["You can pay cash on delivery (COD) or by bank transfer with a payOS VietQR code. The website never takes or stores card numbers."] },
      { heading: "Cancelling", body: ["You can cancel an order yourself while it waits for the shop's confirmation. An order paid by payOS transfer cannot be cancelled on the website; contact the shop for a manual refund."] },
      { heading: "Reviews and questions", body: ["Your reviews and questions are public under a shortened name. Do not post insults, advertising or other people's personal details; the shop may hide such content."] },
      { heading: "Changes", body: ["When these terms change, the date at the top of the page changes too. Orders already placed follow the terms in force when they were placed."] },
    ],
  },
  privacy: {
    title: "Privacy policy",
    summary: "What personal data the shop collects, what it is for and your rights.",
    sections: [
      { heading: "Data collected", body: ["At sign-up: full name, email and password (stored only as a hash nobody can read). With Google sign-in: full name, email and Google account id.", "When ordering: the recipient's name, phone number and address, the note and the products in the order. The address book keeps the addresses you choose to save.", "While browsing: the cart and recently viewed products stay in your browser only; the sign-in cookie is a necessary cookie and is not used for advertising."] },
      { heading: "Purpose", body: ["The data is used to create and protect your account, deliver orders, contact you about them, send order confirmations and status emails, and handle complaints. The shop does not sell your data and sends no marketing email."] },
      { heading: "Sharing", body: ["Data is shared only as far as needed with: the delivery company (recipient name, phone and address); payOS when you pay by transfer (order code and amount); the email provider that delivers our messages; Google when you choose Google sign-in. The shop gives data to authorities when the law requires it."] },
      { heading: "Storage and protection", body: ["Account data is kept until you ask for it to be deleted. Order data is kept for the periods accounting and tax law require. Passwords are hashed, connections are encrypted, and only staff who need them for their work can see orders."] },
      { heading: "Your rights", body: ["Under Decree 13/2023/ND-CP on personal data protection you may be informed, give or withdraw consent, see and correct your data, ask for deletion, restrict or object to processing, and complain. You edit your address book on the Account page; send other requests to the shop through the Chat button or by replying to an order email. If you withdraw consent, the shop cannot keep delivering orders in progress to you."] },
      { heading: "Consent", body: ["At sign-up you tick that you agree to this policy; the shop stores when you agreed and to which version."] },
    ],
  },
  returns: {
    title: "Returns policy",
    summary: "When products can be exchanged or returned, and how to ask.",
    sections: [
      { heading: "Check on delivery", body: ["With COD you may look at the goods before paying. If the product is the wrong model, incomplete or damaged in transit, refuse it or tell the shop within 48 hours, with photos."] },
      { heading: "Exchange or return within 7 days", body: ["Within 7 days of delivery, a product with a manufacturing fault is exchanged for a new one of the same kind, or returned and refunded if none is left to exchange. It must come with its box, accessories and gifts, and show no sign of knocks or water."] },
      { heading: "Not covered", body: ["No exchange or return for damage caused by use (drops, breakage, power surges), products repaired elsewhere, or a change of mind after the seal was opened."] },
      { heading: "Warranty", body: ["After 7 days, products are covered by the maker's warranty for the period on the warranty card or sticker."] },
      { heading: "How to ask, and refunds", body: ["Contact the shop through the Chat button or by replying to the order email, with the order number. The shop pays the postage when the fault is the shop's or the maker's. Refunds are paid by bank transfer within 7 working days after the shop receives the product."] },
    ],
  },
  shipping: {
    title: "Delivery policy",
    summary: "Delivery fees, where the shop delivers and how long it takes.",
    sections: [
      { heading: "Where", body: ["The shop delivers to all 34 provinces and cities, following the two-level list of administrative units in force since 1 July 2025."] },
      { heading: "Fees", body: ["The fee depends on the zone of the delivery province compared with the shop's: same province, same region or another region. The order's fee shows on the checkout page once you choose the province, before you press Place order.", "Orders whose goods reach the amount the shop announces ship free; the checkout page shows how much is missing. Discount codes do not change the delivery fee."] },
      { heading: "How long", body: ["Orders are confirmed during opening hours. Delivery usually takes 1–2 days in the same province, 2–4 days in the same region and 3–6 days elsewhere, longer around holidays or in bad weather."] },
      { heading: "Following an order", body: ["Follow orders on My orders, or on Track an order with the order number and phone number, without signing in. The shop emails you each time an order changes status."] },
      { heading: "Undeliverable orders", body: ["If the recipient cannot be reached after several tries, the order returns to the shop and is cancelled; a transfer is refunded less the delivery fee already incurred."] },
    ],
  },
};

export const POLICIES: Record<Locale, Record<PolicySlug, Policy>> = { vi, en };

export function isPolicySlug(value: string): value is PolicySlug {
  return (POLICY_SLUGS as readonly string[]).includes(value);
}
