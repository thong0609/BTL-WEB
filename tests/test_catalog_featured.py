"""Featured products for the home page: set by the admin, filtered on the public list."""

import pytest
from test_catalog_api import HEADERS_ADMIN, catalog_database  # noqa: F401
from test_catalog_pricing import shop  # noqa: F401

from commerce_catalog.schemas import ProductInput, ProductPatch


def test_the_flag_is_a_real_boolean():
    base = {
        "sku": "S",
        "slug": "s",
        "name": "N",
        "categoryId": "10000000-0000-4000-8000-000000000001",
        "priceAmount": "1",
    }
    assert ProductInput.model_validate(base).is_featured is False
    assert ProductInput.model_validate({**base, "isFeatured": True}).is_featured is True
    for bad in ("true", 1):
        with pytest.raises(ValueError):
            ProductInput.model_validate({**base, "isFeatured": bad})
    with pytest.raises(ValueError):
        ProductPatch.model_validate({"expectedVersion": 0, "isFeatured": None})


@pytest.mark.integration
def test_featured_products_are_listed_on_their_own(shop):  # noqa: F811
    plain = shop.create(100_000)
    starred = shop.create(200_000)
    assert starred["isFeatured"] is False
    changed = shop.client.patch(
        f"/api/v1/admin/products/{starred['id']}",
        json={"expectedVersion": starred["version"], "isFeatured": True},
        headers=HEADERS_ADMIN,
    )
    assert changed.status_code == 200 and changed.json()["isFeatured"] is True

    def ids(**params):
        response = shop.client.get(
            "/api/v1/products", params={"categoryId": shop.category_id, **params}
        )
        assert response.status_code == 200, response.text
        return [item["id"] for item in response.json()["items"]]

    assert ids(featured="true") == [starred["id"]]
    assert ids(featured="false") == [plain["id"]]
    assert set(ids()) == {plain["id"], starred["id"]}
    assert shop.client.get(f"/api/v1/products/{starred['id']}").json()["isFeatured"] is True
    admin = shop.client.get(
        "/api/v1/admin/products",
        params={"featured": "true", "categoryId": shop.category_id},
        headers=HEADERS_ADMIN,
    )
    assert [item["id"] for item in admin.json()["items"]] == [starred["id"]]
    assert shop.client.get("/api/v1/products", params={"featured": "maybe"}).status_code == 400
