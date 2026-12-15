"""Readable product links: a product is found by its slug, and by the slugs it had (SEO)."""

from typing import Any

import pytest
from test_catalog_api import HEADERS_ADMIN, catalog_database  # noqa: F401
from test_catalog_pricing import Shop, shop  # noqa: F401


def rename(shop: Shop, product: dict[str, Any], slug: str, status: int = 200) -> dict[str, Any]:  # noqa: F811
    response = shop.client.patch(
        f"/api/v1/admin/products/{product['id']}",
        json={"expectedVersion": product["version"], "slug": slug},
        headers=HEADERS_ADMIN,
    )
    assert response.status_code == status, response.text
    return response.json()


def by_slug(shop: Shop, slug: str) -> Any:  # noqa: F811
    return shop.client.get(f"/api/v1/products/by-slug/{slug}")


@pytest.mark.integration
def test_a_product_is_found_by_its_slug_and_by_the_slugs_it_had(shop):  # noqa: F811
    product = shop.create(300_000)
    first = product["slug"]
    found = by_slug(shop, first)
    assert found.status_code == 200 and found.json()["id"] == product["id"]

    renamed = rename(shop, product, f"{first}-moi")
    assert by_slug(shop, f"{first}-moi").json()["slug"] == f"{first}-moi"
    # The old link still finds it; the answer carries the current slug to move to.
    old = by_slug(shop, first)
    assert old.status_code == 200
    assert (old.json()["id"], old.json()["slug"]) == (product["id"], f"{first}-moi")

    # Back to the first slug: both still lead to it.
    rename(shop, renamed, first)
    assert by_slug(shop, f"{first}-moi").json()["slug"] == first
    assert by_slug(shop, first).json()["slug"] == first


@pytest.mark.integration
def test_a_slug_left_behind_goes_to_whoever_holds_or_last_left_it(shop):  # noqa: F811
    one = shop.create(100_000)
    two = shop.create(200_000)
    freed = one["slug"]
    rename(shop, one, f"{freed}-cu")
    # Another product takes the freed slug: the current holder wins over the history.
    two = rename(shop, two, freed)
    assert by_slug(shop, freed).json()["id"] == two["id"]
    # It leaves it too: the slug now leads to the last product that had it.
    rename(shop, two, f"{freed}-khac")
    assert by_slug(shop, freed).json()["id"] == two["id"]


@pytest.mark.integration
def test_only_products_on_sale_are_found_and_bad_slugs_are_refused(shop):  # noqa: F811
    product = shop.create(100_000)
    stopped = shop.client.patch(
        f"/api/v1/admin/products/{product['id']}",
        json={"expectedVersion": product["version"], "status": "DISCONTINUED"},
        headers=HEADERS_ADMIN,
    )
    assert stopped.status_code == 200
    assert by_slug(shop, product["slug"]).status_code == 404
    assert by_slug(shop, "khong-co-san-pham-nay").status_code == 404
    for bad in ("Chuot", "chuot_g102", "a--b", "a" * 181):
        assert by_slug(shop, bad).status_code == 400
