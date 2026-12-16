"""Filtering the public list by specification values, and the values offered as filters."""

import pytest
from test_catalog_api import HEADERS_ADMIN, catalog_database  # noqa: F401
from test_catalog_pricing import shop  # noqa: F401

from commerce_backend_common.errors import ServiceError
from commerce_catalog.service import parse_spec_filters


def test_spec_filters_split_at_the_first_colon_and_group_by_key():
    assert parse_spec_filters(None) == {}
    assert parse_spec_filters(["Kết nối: Bluetooth", "DPI:16000", "Kết nối:USB", "DPI:16000"]) == {
        "Kết nối": ["Bluetooth", "USB"],
        "DPI": ["16000"],
    }
    assert parse_spec_filters(["Tỷ lệ:16:9"]) == {"Tỷ lệ": ["16:9"]}
    for bad in (["Hãng"], [":Logi"], ["Hãng: "], [f"{'k' * 101}:v"], [f"k:{'v' * 501}"]):
        with pytest.raises(ServiceError) as error:
            parse_spec_filters(bad)
        assert error.value.status == 400
    with pytest.raises(ServiceError):
        parse_spec_filters([f"k:{n}" for n in range(11)])


@pytest.mark.integration
def test_the_list_filters_by_spec_and_facets_count_the_values(shop):  # noqa: F811
    def make(price, specs, status="ACTIVE"):
        product = shop.create(price)
        response = shop.client.patch(
            f"/api/v1/admin/products/{product['id']}",
            json={"expectedVersion": product["version"], "specifications": specs, "status": status},
            headers=HEADERS_ADMIN,
        )
        assert response.status_code == 200, response.text
        return response.json()["id"]

    wired = make(100_000, {"Kết nối": "USB", "Hãng": "Alpha", "DPI": "800"})
    wireless = make(200_000, {"Kết nối": "Bluetooth", "Hãng": "Alpha", "DPI": "1600"})
    both = make(300_000, {"Kết nối": "Bluetooth", "Hãng": "Beta", "Màu": "Đen"})
    make(400_000, {"Kết nối": "2.4GHz", "Hãng": "Gamma"}, status="DRAFT")
    make(500_000, {"Kết nối": "Hồng ngoại", "Hãng": "Beta"}, status="DISCONTINUED")

    def ids(*specs, **params):
        response = shop.client.get(
            "/api/v1/products",
            params={"categoryId": shop.category_id, "spec": list(specs), **params},
        )
        assert response.status_code == 200, response.text
        return {item["id"] for item in response.json()["items"]}

    assert ids("Kết nối:Bluetooth") == {wireless, both}
    # Values of one key are alternatives; different keys must all match.
    assert ids("Kết nối:Bluetooth", "Kết nối:USB") == {wired, wireless, both}
    assert ids("Kết nối:Bluetooth", "Hãng:Alpha") == {wireless}
    assert ids("Hãng: Beta ") == {both}
    assert ids("Hãng:beta") == set()
    assert ids("Kết nối:2.4GHz") == set()
    assert ids("Màu:Đen", maxPrice="250000") == set()
    assert shop.client.get("/api/v1/products", params={"spec": "Hãng"}).status_code == 400

    facets = shop.client.get("/api/v1/products/facets", params={"categoryId": shop.category_id})
    assert facets.status_code == 200, facets.text
    by_key = {f["key"]: f["values"] for f in facets.json()["items"]}
    # Only products on sale are counted; a key with one value is no filter.
    assert by_key["Kết nối"] == [{"value": "Bluetooth", "count": 2}, {"value": "USB", "count": 1}]
    assert by_key["Hãng"] == [{"value": "Alpha", "count": 2}, {"value": "Beta", "count": 1}]
    assert by_key["DPI"] == [{"value": "1600", "count": 1}, {"value": "800", "count": 1}]
    assert "Màu" not in by_key
    assert [f["key"] for f in facets.json()["items"]][:2] == ["Hãng", "Kết nối"]

    cheap = shop.client.get(
        "/api/v1/products/facets", params={"categoryId": shop.category_id, "maxPrice": "150000"}
    ).json()
    assert cheap == {"items": []}
    assert shop.client.get("/api/v1/products/facets", params={"minPrice": "x"}).status_code == 400
