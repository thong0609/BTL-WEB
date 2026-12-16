"""Related products: same category, most specification values in common, closest price."""

import pytest
from test_catalog_api import HEADERS_ADMIN, catalog_database  # noqa: F401
from test_catalog_pricing import shop  # noqa: F401


@pytest.mark.integration
def test_related_products_share_the_category_and_most_specifications(shop):  # noqa: F811
    def make(price, specs, status="ACTIVE", category=None):
        product = shop.create(price)
        body = {"expectedVersion": product["version"], "specifications": specs, "status": status}
        if category:
            body["categoryId"] = category
        response = shop.client.patch(
            f"/api/v1/admin/products/{product['id']}", json=body, headers=HEADERS_ADMIN
        )
        assert response.status_code == 200, response.text
        return response.json()["id"]

    source = make(500_000, {"Hãng": "Alpha", "Kết nối": "Bluetooth", "DPI": "1600"})
    two_alike = make(900_000, {"Hãng": "Alpha", "Kết nối": " Bluetooth "})
    one_alike_near = make(520_000, {"Hãng": "Alpha", "Kết nối": "USB"})
    one_alike_far = make(100_000, {"Hãng": "Beta", "DPI": "1600"})
    nothing_alike = make(500_000, {"Hãng": "Gamma"})
    make(500_000, {"Hãng": "Alpha", "Kết nối": "Bluetooth", "DPI": "1600"}, status="DRAFT")
    other = shop.client.post(
        "/api/v1/admin/categories",
        json={"name": "Bàn phím", "slug": f"ban-phim-{source[:8]}"},
        headers=HEADERS_ADMIN,
    ).json()["id"]
    make(500_000, {"Hãng": "Alpha", "Kết nối": "Bluetooth", "DPI": "1600"}, category=other)

    def related(product_id, **params):
        return shop.client.get(f"/api/v1/products/{product_id}/related", params=params)

    response = related(source)
    assert response.status_code == 200, response.text
    ids = [item["id"] for item in response.json()["items"]]
    assert ids == [two_alike, one_alike_near, one_alike_far, nothing_alike]
    assert response.json()["items"][0]["availability"] in {"IN_STOCK", "OUT_OF_STOCK", "UNKNOWN"}
    assert [i["id"] for i in related(source, limit=2).json()["items"]] == ids[:2]
    for bad in (0, 9, "x"):
        assert related(source, limit=bad).status_code == 400

    hidden = make(500_000, {}, status="DISCONTINUED")
    assert related(hidden).status_code == 404
    assert related("00000000-0000-4000-8000-000000000000").status_code == 404
