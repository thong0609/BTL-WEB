"""Seed demo shop data through the services' own HTTP APIs (never straight into the database).

Creates a computer-accessories shop: categories, products with specifications and a picture,
initial stock, two discount codes,
demo customers and, with --with-orders, orders in every state. Prices, catalog versions,
stock movements and order history therefore go through the same rules as real traffic.

Dry run by default; --apply writes. Re-running is safe: categories are matched by slug,
products by SKU, discount codes by code and customers by the accounts file, so only what is
missing is created.
Orders are new on every --with-orders run.

The ADMIN is not created here: create one with `python -m commerce_identity create-admin`
and pass its email; the password is asked at a hidden prompt. Customer passwords are random
and saved to infra/.local/seed-accounts.json (ignored by Git).
"""

from __future__ import annotations

import argparse
import getpass
import json
import secrets
import sys
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from commerce_backend_common import divisions

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS_FILE = ROOT / "infra/.local/seed-accounts.json"
# Original artwork drawn by apps/web/tools/product-art.mjs; one <slug>.jpg per product.
IMAGES_DIR = ROOT / "scripts/seed_images"
ORIGIN = "http://localhost:3100"
# The privacy policy the demo customers agreed to (apps/web/src/i18n/messages/policies.ts).
POLICY_VERSION = "2026-12-16"
STOCK_REASON = "Nhập kho ban đầu (dữ liệu demo)"


@dataclass(frozen=True)
class Category:
    name: str
    slug: str
    description: str


@dataclass(frozen=True)
class Product:
    category: str
    sku: str
    name: str
    price: int
    stock: int
    status: str
    specifications: dict[str, str]
    description: str

    @property
    def slug(self) -> str:
        return self.sku.lower()


@dataclass(frozen=True)
class Customer:
    full_name: str
    email: str
    phone: str
    street: str
    province_code: str
    ward_name: str  # looked up in the unit list, so a code is never typed by hand

    def recipient(self) -> dict[str, str]:
        province = divisions.provinces()[self.province_code]
        ward = next(code for code, name in province.wards.items() if name == self.ward_name)
        return {
            "name": self.full_name,
            "phone": self.phone,
            "provinceCode": self.province_code,
            "wardCode": ward,
            "streetAddress": self.street,
        }


@dataclass(frozen=True)
class OrderPlan:
    customer: int
    lines: tuple[tuple[str, int], ...]
    payment_method: str
    target: str  # wait | confirm | ship | complete | customer-cancel | admin-cancel
    note: str = ""


CATEGORIES = [
    Category("Chuột máy tính", "chuot-may-tinh", "Chuột có dây, không dây và chuột gaming."),
    Category("Bàn phím", "ban-phim", "Bàn phím cơ, văn phòng và không dây."),
    Category("Tai nghe", "tai-nghe", "Tai nghe chụp tai, in-ear và tai nghe gaming."),
    Category("Màn hình", "man-hinh", "Màn hình văn phòng, đồ họa và gaming."),
    Category("Phụ kiện laptop", "phu-kien-laptop", "Đế tản nhiệt, hub, sạc và túi chống sốc."),
    Category("Lưu trữ", "luu-tru", "Ổ SSD, ổ cứng di động và thẻ nhớ."),
]

PRODUCTS = [
    Product(
        "chuot-may-tinh",
        "MOU-001",
        "Chuột không dây Silent M220",
        249000,
        120,
        "ACTIVE",
        {"Kết nối": "USB 2.4GHz", "DPI": "1000", "Pin": "AA, 18 tháng"},
        "Chuột không dây click êm, phù hợp văn phòng và thư viện.",
    ),
    Product(
        "chuot-may-tinh",
        "MOU-002",
        "Chuột gaming Viper RGB 16000",
        690000,
        35,
        "ACTIVE",
        {"Kết nối": "USB có dây", "DPI": "16000", "Nút": "7 nút lập trình"},
        "Cảm biến quang học chính xác, đèn RGB 16,8 triệu màu.",
    ),
    Product(
        "chuot-may-tinh",
        "MOU-003",
        "Chuột Bluetooth đa thiết bị Flow 3",
        890000,
        4,
        "ACTIVE",
        {"Kết nối": "Bluetooth 5.0 + USB", "Thiết bị": "3", "Sạc": "USB-C"},
        "Chuyển nhanh giữa 3 thiết bị, sạc 1 phút dùng 3 giờ.",
    ),
    Product(
        "chuot-may-tinh",
        "MOU-004",
        "Chuột công thái học Vertical V1",
        459000,
        0,
        "ACTIVE",
        {"Kiểu": "Dọc 57°", "DPI": "800/1200/1600"},
        "Giảm mỏi cổ tay khi làm việc lâu.",
    ),
    Product(
        "ban-phim",
        "KEY-001",
        "Bàn phím cơ K87 Red Switch",
        1190000,
        40,
        "ACTIVE",
        {"Layout": "TKL 87 phím", "Switch": "Red linear", "Đèn": "RGB"},
        "Bàn phím cơ tenkeyless, keycap PBT double-shot.",
    ),
    Product(
        "ban-phim",
        "KEY-002",
        "Bàn phím không dây Slim K380",
        590000,
        75,
        "ACTIVE",
        {"Kết nối": "Bluetooth", "Pin": "2 x AAA", "Thiết bị": "3"},
        "Mỏng nhẹ, mang theo cùng laptop và máy tính bảng.",
    ),
    Product(
        "ban-phim",
        "KEY-003",
        "Bàn phím cơ 75% Hot-swap Pro",
        1890000,
        12,
        "ACTIVE",
        {"Layout": "75%", "Switch": "Hot-swap 5 pin", "Kết nối": "USB-C / BT / 2.4GHz"},
        "Thay switch không cần hàn, gasket mount gõ êm.",
    ),
    Product(
        "ban-phim",
        "KEY-004",
        "Combo phím chuột văn phòng MK270",
        450000,
        3,
        "ACTIVE",
        {"Kết nối": "USB 2.4GHz", "Bao gồm": "Bàn phím + chuột"},
        "Combo không dây giá tốt cho văn phòng.",
    ),
    Product(
        "tai-nghe",
        "AUD-001",
        "Tai nghe chụp tai ANC Quiet 45",
        2490000,
        25,
        "ACTIVE",
        {"Chống ồn": "ANC chủ động", "Pin": "30 giờ", "Kết nối": "Bluetooth 5.3"},
        "Chống ồn chủ động, đàm thoại rõ với 4 micro.",
    ),
    Product(
        "tai-nghe",
        "AUD-002",
        "Tai nghe gaming 7.1 Storm",
        990000,
        50,
        "ACTIVE",
        {"Âm thanh": "Giả lập 7.1", "Micro": "Tháo rời", "Kết nối": "USB"},
        "Đệm tai memory foam, micro khử ồn.",
    ),
    Product(
        "tai-nghe",
        "AUD-003",
        "Tai nghe true wireless Buds Air",
        790000,
        0,
        "ACTIVE",
        {"Pin": "6 + 24 giờ", "Chống nước": "IPX4"},
        "Nhỏ gọn, kết nối nhanh, hộp sạc USB-C.",
    ),
    Product(
        "tai-nghe",
        "AUD-004",
        "Tai nghe in-ear có dây Basic",
        150000,
        200,
        "ACTIVE",
        {"Jack": "3.5 mm", "Micro": "Có"},
        "Tai nghe có dây giá rẻ, âm thanh cân bằng.",
    ),
    Product(
        "man-hinh",
        "MON-001",
        "Màn hình 24 inch IPS 75Hz",
        2690000,
        18,
        "ACTIVE",
        {"Kích thước": "23,8 inch", "Độ phân giải": "1920 x 1080", "Tấm nền": "IPS"},
        "Viền mỏng ba cạnh, chống chói, có HDMI và VGA.",
    ),
    Product(
        "man-hinh",
        "MON-002",
        "Màn hình 27 inch 2K 165Hz",
        5490000,
        9,
        "ACTIVE",
        {"Kích thước": "27 inch", "Độ phân giải": "2560 x 1440", "Tần số quét": "165Hz"},
        "Phù hợp chơi game và thiết kế, hỗ trợ FreeSync.",
    ),
    Product(
        "man-hinh",
        "MON-003",
        "Màn hình 32 inch 4K đồ họa",
        8990000,
        2,
        "ACTIVE",
        {"Kích thước": "31,5 inch", "Độ phân giải": "3840 x 2160", "Màu": "99% sRGB"},
        "Màu sắc chính xác cho chỉnh ảnh và dựng video.",
    ),
    Product(
        "phu-kien-laptop",
        "ACC-001",
        "Đế tản nhiệt laptop 5 quạt",
        320000,
        60,
        "ACTIVE",
        {"Quạt": "5", "Kích thước hỗ trợ": "12-17 inch"},
        "Nâng góc nhìn, làm mát nhanh, chỉnh 6 độ cao.",
    ),
    Product(
        "phu-kien-laptop",
        "ACC-002",
        "Hub USB-C 7 in 1",
        650000,
        45,
        "ACTIVE",
        {"Cổng": "HDMI 4K, 3 USB-A, SD, microSD, PD 100W"},
        "Mở rộng cổng cho laptop mỏng nhẹ.",
    ),
    Product(
        "phu-kien-laptop",
        "ACC-003",
        "Sạc GaN 65W 3 cổng",
        790000,
        30,
        "ACTIVE",
        {"Công suất": "65W", "Cổng": "2 USB-C + 1 USB-A"},
        "Nhỏ gọn, sạc được laptop, điện thoại và máy tính bảng.",
    ),
    Product(
        "phu-kien-laptop",
        "ACC-004",
        "Túi chống sốc laptop 14 inch",
        190000,
        80,
        "ACTIVE",
        {"Kích thước": "14 inch", "Chất liệu": "Neoprene"},
        "Chống sốc, chống nước nhẹ, có ngăn phụ kiện.",
    ),
    Product(
        "phu-kien-laptop",
        "ACC-005",
        "Giá đỡ laptop nhôm gấp gọn",
        280000,
        0,
        "DISCONTINUED",
        {"Chất liệu": "Nhôm"},
        "Mẫu cũ, đã ngừng kinh doanh.",
    ),
    Product(
        "luu-tru",
        "STO-001",
        "SSD NVMe 1TB Gen4",
        1690000,
        28,
        "ACTIVE",
        {"Dung lượng": "1TB", "Chuẩn": "PCIe 4.0 x4", "Đọc": "7000 MB/s"},
        "Tăng tốc khởi động và tải game.",
    ),
    Product(
        "luu-tru",
        "STO-002",
        "SSD di động 500GB USB-C",
        1290000,
        22,
        "ACTIVE",
        {"Dung lượng": "500GB", "Tốc độ": "1050 MB/s"},
        "Nhỏ như thẻ tín dụng, chống va đập.",
    ),
    Product(
        "luu-tru",
        "STO-003",
        "Thẻ nhớ microSD 128GB A2",
        290000,
        150,
        "ACTIVE",
        {"Dung lượng": "128GB", "Chuẩn": "U3 V30 A2"},
        "Cho điện thoại, camera hành trình và máy chơi game.",
    ),
    Product(
        "luu-tru",
        "STO-004",
        "Ổ cứng di động 2TB",
        1890000,
        0,
        "DRAFT",
        {"Dung lượng": "2TB", "Kết nối": "USB 3.2"},
        "Sắp mở bán.",
    ),
]

CUSTOMERS = [
    Customer(
        "Nguyễn Văn An",
        "an.nguyen.demo@example.com",
        "0901234567",
        "12 Nguyễn Trãi",
        "79",
        "Phường Bến Thành",
    ),
    Customer(
        "Trần Thị Bình",
        "binh.tran.demo@example.com",
        "0912345678",
        "45 Cầu Giấy",
        "01",
        "Phường Cầu Giấy",
    ),
    Customer(
        "Lê Hoàng Cường",
        "cuong.le.demo@example.com",
        "0987654321",
        "78 Lê Duẩn",
        "48",
        "Phường Hải Châu",
    ),
    Customer(
        "Phạm Thu Dung",
        "dung.pham.demo@example.com",
        "0938765432",
        "9 Trần Phú",
        "56",
        "Phường Nha Trang",
    ),
]

# Discount codes (Order's admin API). Unchanged on re-runs, even if an admin edited them.
COUPONS: list[dict[str, Any]] = [
    {
        "code": "CHAOBAN",
        "description": "Mã demo: giảm 10% cho đơn đầu, tối đa 100.000 ₫",
        "percentOff": 10,
        "maxDiscountAmount": "100000",
        "minSubtotalAmount": "300000",
        "perCustomerLimit": 1,
    },
    {
        "code": "GIAM50K",
        "description": "Mã demo: giảm 50.000 ₫ cho đơn từ 1.000.000 ₫, 100 lượt",
        "amountOff": "50000",
        "minSubtotalAmount": "1000000",
        "usageLimit": 100,
        "perCustomerLimit": None,
    },
]

ORDER_PLANS = [
    OrderPlan(0, (("KEY-001", 1), ("MOU-002", 1)), "COD", "complete", "Giao giờ hành chính"),
    OrderPlan(1, (("AUD-001", 1),), "SIMULATED", "complete"),
    OrderPlan(2, (("MON-001", 2), ("ACC-002", 1)), "COD", "ship"),
    OrderPlan(3, (("STO-001", 1), ("STO-003", 2)), "SIMULATED", "confirm", "Gọi trước khi giao"),
    OrderPlan(0, (("AUD-002", 1),), "COD", "wait"),
    OrderPlan(1, (("ACC-001", 1), ("ACC-004", 1)), "COD", "wait"),
    OrderPlan(2, (("KEY-002", 1),), "COD", "customer-cancel"),
    OrderPlan(3, (("MON-002", 1),), "SIMULATED", "admin-cancel"),
]


class SeedError(RuntimeError):
    """A readable problem; the message never contains tokens or passwords."""


@dataclass
class Urls:
    identity: str = "http://127.0.0.1:3001"
    catalog: str = "http://127.0.0.1:3002"
    inventory: str = "http://127.0.0.1:3003"
    order: str = "http://127.0.0.1:3004"


@dataclass
class Report:
    created: dict[str, int] = field(default_factory=dict)

    def add(self, kind: str, count: int = 1) -> None:
        self.created[kind] = self.created.get(kind, 0) + count


class Api:
    """Calls the services directly (no gateway) so slow database round trips do not hit
    the gateway's upstream timeout. Only idempotent requests are retried."""

    def __init__(
        self, urls: Urls, *, timeout: float = 60, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.urls = urls
        self.http = httpx.Client(timeout=timeout, transport=transport, trust_env=False)

    def close(self) -> None:
        self.http.close()

    def call(
        self,
        method: str,
        url: str,
        token: str | None = None,
        *,
        idempotent: bool = False,
        allow: Sequence[int] = (),
        **kwargs: Any,
    ) -> tuple[int, Any]:
        headers = {"Origin": ORIGIN, **kwargs.pop("headers", {})}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if idempotent and method != "GET":
            headers["Idempotency-Key"] = str(uuid.uuid4())
        retry = method == "GET" or idempotent
        for attempt in range(3):
            try:
                response = self.http.request(method, url, headers=headers, **kwargs)
            except httpx.TimeoutException as exc:
                if retry and attempt < 2:
                    continue
                raise SeedError(f"{method} {url} timed out; re-run the seed to continue") from exc
            except httpx.RequestError as exc:
                raise SeedError(f"{method} {url} is unreachable; is the service running?") from exc
            if response.status_code == 503 and retry and attempt < 2:
                time.sleep(2)
                continue
            break
        if response.is_success or response.status_code in allow:
            return response.status_code, response.json() if response.content else None
        code = ""
        try:
            code = str(response.json().get("code", ""))
        except ValueError:
            pass
        raise SeedError(f"{method} {url} answered {response.status_code} {code}".rstrip())

    def login(self, email: str, password: str) -> str:
        _, body = self.call(
            "POST",
            f"{self.urls.identity}/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        return str(body["accessToken"])

    def all_pages(self, url: str, token: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            _, body = self.call("GET", url, token, params={"page": page, "pageSize": 100})
            items += body["items"]
            if len(items) >= body["total"] or not body["items"]:
                return items
            page += 1


def load_accounts(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def save_accounts(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def seed_catalog(
    api: Api, admin: str, report: Report, log: Callable[[str], None]
) -> dict[str, str]:
    urls = api.urls
    categories = {
        c["slug"]: c["id"] for c in api.all_pages(f"{urls.catalog}/api/v1/admin/categories", admin)
    }
    for category in CATEGORIES:
        if category.slug in categories:
            continue
        _, body = api.call(
            "POST",
            f"{urls.catalog}/api/v1/admin/categories",
            admin,
            json={
                "name": category.name,
                "slug": category.slug,
                "description": category.description,
            },
        )
        categories[category.slug] = body["id"]
        report.add("categories")
    log(f"categories: {len(CATEGORIES)} ready")

    listed = api.all_pages(f"{urls.catalog}/api/v1/admin/products", admin)
    products = {p["sku"]: p["id"] for p in listed}
    pictured = {p["sku"] for p in listed if p.get("images")}
    for product in PRODUCTS:
        if product.sku in products:
            continue
        _, body = api.call(
            "POST",
            f"{urls.catalog}/api/v1/admin/products",
            admin,
            json={
                "sku": product.sku,
                "slug": product.slug,
                "name": product.name,
                "categoryId": categories[product.category],
                "description": product.description,
                "specifications": product.specifications,
                "priceAmount": product.price,
                "status": product.status,
            },
        )
        products[product.sku] = body["id"]
        report.add("products")
    log(f"products: {len(PRODUCTS)} ready")

    # A product that already has any picture is left alone: an admin may have replaced ours.
    for product in PRODUCTS:
        picture = IMAGES_DIR / f"{product.slug}.jpg"
        if product.sku in pictured or not picture.is_file():
            continue
        api.call(
            "POST",
            f"{urls.catalog}/api/v1/admin/products/{products[product.sku]}/images",
            admin,
            files={"file": (picture.name, picture.read_bytes(), "image/jpeg")},
            data={"altText": product.name},
        )
        report.add("images")
    log("images: ready")

    # Initializing a tracked product answers 201 with its current stock, so check first:
    # stocking it again would add the initial quantity twice.
    tracked = {
        i["productId"] for i in api.all_pages(f"{urls.inventory}/api/v1/admin/inventory", admin)
    }
    for product in PRODUCTS:
        if product.status == "DRAFT" or products[product.sku] in tracked:
            continue
        _, item = api.call(
            "POST",
            f"{urls.inventory}/api/v1/admin/inventory/items",
            admin,
            idempotent=True,
            json={"productId": products[product.sku], "lowStockThreshold": 5},
        )
        report.add("stock items")
        if product.stock:
            api.call(
                "POST",
                f"{urls.inventory}/api/v1/admin/inventory/adjustments",
                admin,
                idempotent=True,
                json={
                    "productId": products[product.sku],
                    "delta": product.stock,
                    "reason": STOCK_REASON,
                    "expectedVersion": item["version"],
                },
            )
    log("stock: ready")
    return products


def seed_coupons(api: Api, admin: str, report: Report, log: Callable[[str], None]) -> None:
    _, body = api.call("GET", f"{api.urls.order}/api/v1/admin/coupons", admin)
    existing = {item["code"] for item in body["items"]}
    for coupon in COUPONS:
        if coupon["code"] in existing:
            continue
        # 409: created by a run that lost its answer; the code is there either way.
        status, _ = api.call(
            "POST", f"{api.urls.order}/api/v1/admin/coupons", admin, allow=(409,), json=coupon
        )
        if status != 409:
            report.add("coupons")
    log(f"coupons: {', '.join(str(c['code']) for c in COUPONS)}")


def seed_customers(
    api: Api, admin: str, accounts: dict[str, Any], report: Report, log: Callable[[str], None]
) -> list[dict[str, str]]:
    saved: list[dict[str, str]] = accounts.setdefault("customers", [])
    known = {c["email"] for c in saved}
    for customer in CUSTOMERS:
        if customer.email in known:
            continue
        password = "Demo-" + secrets.token_urlsafe(12)
        status, _ = api.call(
            "POST",
            f"{api.urls.identity}/api/v1/auth/register",
            allow=(409,),
            json={
                "email": customer.email,
                "fullName": customer.full_name,
                "password": password,
                # The demo customers stand for people who ticked "I agree" (DEC-35).
                "acceptedPolicyVersion": POLICY_VERSION,
            },
        )
        if status == 409:
            log(f"customer {customer.email} already exists with an unknown password; skipped")
            continue
        saved.append(
            {"email": customer.email, "fullName": customer.full_name, "password": password}
        )
        report.add("customers")
        # Demo mailboxes (example.com) get no verification email; the ADMIN vouches for them
        # so they can order (DEC-33).
        api.call(
            "POST",
            f"{api.urls.identity}/api/v1/admin/users/email-verification",
            admin,
            json={"email": customer.email},
        )
    log(f"customers: {len(saved)} with saved passwords")
    return saved


def seed_addresses(
    api: Api, customers: list[dict[str, str]], report: Report, log: Callable[[str], None]
) -> None:
    """One default address in each demo customer's address book, if the book is empty."""
    profiles = {c.email: c for c in CUSTOMERS}
    for account in customers:
        profile = profiles.get(account["email"])
        if profile is None:
            continue
        token = api.login(account["email"], account["password"])
        book = f"{api.urls.identity}/api/v1/users/me/addresses"
        _, body = api.call("GET", book, token)
        if body["items"]:
            continue
        recipient = profile.recipient()
        api.call(
            "POST",
            book,
            token,
            json={
                "label": "Nhà",
                "recipientName": recipient["name"],
                "phone": recipient["phone"],
                "provinceCode": recipient["provinceCode"],
                "wardCode": recipient["wardCode"],
                "streetAddress": recipient["streetAddress"],
                "isDefault": True,
            },
        )
        report.add("addresses")
    log("addresses: one default address per demo customer")


def seed_orders(
    api: Api,
    admin: str,
    products: dict[str, str],
    customers: list[dict[str, str]],
    report: Report,
    log: Callable[[str], None],
    *,
    wait_seconds: float = 120,
    poll_seconds: float = 2,
) -> None:
    by_email = {c["email"]: c for c in customers}
    tokens: dict[str, str] = {}
    base = f"{api.urls.order}/api/v1"

    def wait(order_id: str, wanted: set[str]) -> dict[str, Any]:
        deadline = time.monotonic() + wait_seconds
        while True:
            _, order = api.call("GET", f"{base}/admin/orders/{order_id}", admin)
            if order["status"] in wanted and order["workflow"]["state"] == "DONE":
                return dict(order)
            if order["status"] == "REJECTED" and "REJECTED" not in wanted:
                raise SeedError(f"order {order['orderNumber']} was REJECTED (stock or payment)")
            if time.monotonic() > deadline:
                raise SeedError(
                    f"order {order['orderNumber']} is still {order['status']}; are the Order, "
                    "Inventory and Payment workers running (dev.ps1 worker <service> --mode all)?"
                )
            time.sleep(poll_seconds)

    def admin_action(order_id: str, action: str, body: dict[str, Any] | None = None) -> None:
        kwargs = {"json": body} if body is not None else {}
        api.call(
            "POST", f"{base}/admin/orders/{order_id}/{action}", admin, idempotent=True, **kwargs
        )

    for plan in ORDER_PLANS:
        profile = CUSTOMERS[plan.customer]
        account = by_email.get(profile.email)
        if account is None:
            log(f"order for {profile.email} skipped: no saved password")
            continue
        token = tokens.get(profile.email) or api.login(profile.email, account["password"])
        tokens[profile.email] = token
        _, quote = api.call(
            "POST",
            f"{base}/orders/quote",
            token,
            json={
                "items": [{"productId": products[sku], "quantity": n} for sku, n in plan.lines],
                # The fee depends on where it goes (DEC-24).
                "provinceCode": profile.province_code,
            },
        )
        _, accepted = api.call(
            "POST",
            f"{base}/orders",
            token,
            idempotent=True,
            json={
                "items": [
                    {
                        "productId": item["productId"],
                        "quantity": item["quantity"],
                        "expectedUnitPriceAmount": item["unitPriceAmount"],
                        "expectedCatalogVersion": item["catalogVersion"],
                    }
                    for item in quote["items"]
                ],
                "expectedShippingFeeAmount": quote["shippingFeeAmount"],
                "recipient": profile.recipient(),
                "paymentMethod": plan.payment_method,
                "note": plan.note,
            },
        )
        order_id = accepted["orderId"]
        order = wait(order_id, {"AWAITING_CONFIRMATION"})
        if plan.target in {"confirm", "ship", "complete"}:
            admin_action(order_id, "confirm")
            order = wait(order_id, {"PREPARING"})
        if plan.target in {"ship", "complete"}:
            admin_action(order_id, "dispatch")
            order = wait(order_id, {"SHIPPING"})
        if plan.target == "complete":
            admin_action(
                order_id,
                "complete",
                {"delivered": True, "codCollected": plan.payment_method == "COD"},
            )
            order = wait(order_id, {"COMPLETED"})
        if plan.target == "customer-cancel":
            api.call(
                "POST",
                f"{base}/orders/{order_id}/cancel",
                token,
                idempotent=True,
                json={"reason": "Đặt nhầm mẫu"},
            )
            order = wait(order_id, {"CANCELLED"})
        if plan.target == "admin-cancel":
            admin_action(order_id, "cancel", {"reason": "Khách yêu cầu hủy qua điện thoại"})
            order = wait(order_id, {"CANCELLED"})
        report.add("orders")
        log(f"order {order['orderNumber'][:8]} {plan.payment_method} -> {order['status']}")


def describe(with_orders: bool) -> str:
    active = sum(p.status == "ACTIVE" for p in PRODUCTS)
    text = (
        f"{len(CATEGORIES)} categories, {len(PRODUCTS)} products ({active} ACTIVE) with "
        f"stock, {len(COUPONS)} discount codes, {len(CUSTOMERS)} customers"
    )
    return text + (f", {len(ORDER_PLANS)} orders" if with_orders else "")


def run(
    api: Api,
    admin_email: str,
    admin_password: str,
    *,
    with_orders: bool,
    accounts_file: Path,
    log: Callable[[str], None] = print,
) -> Report:
    report = Report()
    admin = api.login(admin_email, admin_password)
    products = seed_catalog(api, admin, report, log)
    seed_coupons(api, admin, report, log)
    accounts = load_accounts(accounts_file)
    try:
        customers = seed_customers(api, admin, accounts, report, log)
    finally:
        save_accounts(accounts_file, accounts)  # never lose a password that was registered
    seed_addresses(api, customers, report, log)
    if with_orders:
        seed_orders(api, admin, products, customers, report, log)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--admin-email", required=True, help="An existing ADMIN account")
    parser.add_argument("--apply", action="store_true", help="Write data (otherwise dry run)")
    parser.add_argument(
        "--with-orders",
        action="store_true",
        help="Also place orders; needs the three business workers running",
    )
    parser.add_argument("--accounts-file", type=Path, default=ACCOUNTS_FILE)
    for name, default in vars(Urls()).items():
        parser.add_argument(f"--{name}-url", default=default)
    args = parser.parse_args(argv)
    urls = Urls(args.identity_url, args.catalog_url, args.inventory_url, args.order_url)
    print(f"Plan: {describe(args.with_orders)}")
    print(f"Targets: {urls.identity} {urls.catalog} {urls.inventory} {urls.order}")
    if not args.apply:
        print("Dry run: nothing was written. Add --apply to seed.")
        return 0
    password = getpass.getpass(f"Password for {args.admin_email}: ")
    api = Api(urls)
    try:
        report = run(
            api,
            args.admin_email,
            password,
            with_orders=args.with_orders,
            accounts_file=args.accounts_file,
        )
    except SeedError as exc:
        print(f"Seed stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        api.close()
    created = ", ".join(f"{n} {kind}" for kind, n in report.created.items()) or "nothing new"
    print(f"Done: created {created}. Customer passwords: {args.accounts_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
