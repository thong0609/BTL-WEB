"""Address book against a disposable PostgreSQL (``--run-postgres``), and the shared unit list."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_identity_auth_api import (  # noqa: F401
    PASSWORD,
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_backend_common import divisions
from commerce_identity.main import create_app

ROOT = Path(__file__).resolve().parents[1]
BOOK = "/api/v1/users/me/addresses"
HCM, HANOI = divisions.provinces()["79"], divisions.provinces()["01"]
HCM_WARD = sorted(HCM.wards)[0]
HANOI_WARD = sorted(HANOI.wards)[0]


# ---- The list of administrative units ----------------------------------------------------


def test_the_unit_list_is_the_2025_one_and_the_web_copy_is_identical():
    provinces = divisions.provinces()
    assert len(provinces) == 34
    assert sum(len(p.wards) for p in provinces.values()) == 3321
    assert HCM.name == "Thành phố Hồ Chí Minh" and HANOI.name == "Thành phố Hà Nội"
    every_ward = [code for p in provinces.values() for code in p.wards]
    assert len(every_ward) == len(set(every_ward))  # a ward code names one ward
    web = ROOT / "apps/web/public/data/vn-divisions.json"
    assert web.read_bytes() == divisions.DATA_FILE.read_bytes()
    assert json.loads(web.read_text(encoding="utf-8"))["provinces"][0]["code"] == "01"


def test_a_place_is_a_ward_of_its_own_province():
    found = divisions.place("79", HCM_WARD)
    assert found is not None and found.province_name == HCM.name
    assert divisions.place("79", HANOI_WARD) is None
    assert divisions.place("00", HCM_WARD) is None
    assert divisions.full_address("12 Lê Lợi", found) == f"12 Lê Lợi, {found.ward_name}, {HCM.name}"


# ---- The address book --------------------------------------------------------------------


@pytest.fixture
def app(identity_database):  # noqa: F811
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(identity_database)
    with TestClient(create_app(settings)) as client:
        yield client, identity_database


def sign_in(client, database, email="user@example.com", status="ACTIVE"):
    insert_user(database, email=email, status="ACTIVE")
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    if status != "ACTIVE":
        sql(
            database,
            "UPDATE commerce_identity.users SET status = :s WHERE email = :e",
            {"s": status, "e": email},
        )
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


def address(**extra):
    return {
        "recipientName": "Nguyễn An",
        "phone": "090 123 4567",
        "provinceCode": "79",
        "wardCode": HCM_WARD,
        "streetAddress": "12 Lê Lợi",
        **extra,
    }


@pytest.mark.integration
def test_add_list_edit_and_delete_with_one_default(app):
    client, database = app
    me = sign_in(client, database)
    assert client.get(BOOK, headers=me).json() == {"items": [], "limit": 10}

    home = client.post(BOOK, json=address(label="  Nhà "), headers=me)
    assert home.status_code == 201, home.text
    body = home.json()
    assert body["label"] == "Nhà" and body["phone"] == "0901234567"
    assert body["isDefault"] is True  # the first address is the default
    assert body["provinceName"] == HCM.name and body["current"] is True
    assert body["fullAddress"] == f"12 Lê Lợi, {HCM.wards[HCM_WARD]}, {HCM.name}"
    assert home.headers["cache-control"] == "no-store"

    work = client.post(
        BOOK,
        json=address(
            label="", provinceCode="01", wardCode=HANOI_WARD, streetAddress="1 Tràng Tiền"
        ),
        headers=me,
    ).json()
    assert work["isDefault"] is False and work["label"] is None
    listed = client.get(BOOK, headers=me).json()["items"]
    assert [a["id"] for a in listed] == [body["id"], work["id"]]  # the default comes first

    moved = client.patch(f"{BOOK}/{work['id']}", json={"isDefault": True}, headers=me)
    assert moved.status_code == 200 and moved.json()["isDefault"] is True
    listed = client.get(BOOK, headers=me).json()["items"]
    assert [(a["id"], a["isDefault"]) for a in listed] == [(work["id"], True), (body["id"], False)]

    edited = client.patch(
        f"{BOOK}/{body['id']}", json={"streetAddress": "99 Hai Bà Trưng", "label": None}, headers=me
    )
    assert edited.json()["streetAddress"] == "99 Hai Bà Trưng" and edited.json()["label"] is None

    # Deleting the default makes another address the default.
    assert client.delete(f"{BOOK}/{work['id']}", headers=me).status_code == 204
    [left] = client.get(BOOK, headers=me).json()["items"]
    assert left["id"] == body["id"] and left["isDefault"] is True
    assert client.delete(f"{BOOK}/{work['id']}", headers=me).status_code == 404


@pytest.mark.integration
@pytest.mark.parametrize(
    "change",
    [
        {"wardCode": HANOI_WARD},  # a ward of another province
        {"provinceCode": "00"},
        {"wardCode": "123"},
        {"phone": "12345"},
        {"streetAddress": "  a "},
        {"recipientName": ""},
        {"label": "x" * 41},
        {"isDefault": "yes"},
        {"streetAddress": "nhà\x00 số 1"},
    ],
)
def test_invalid_addresses_are_refused(app, change):
    client, database = app
    me = sign_in(client, database)
    response = client.post(BOOK, json=address(**change), headers=me)
    assert response.status_code == 400 and response.json()["code"] == "VALIDATION_ERROR"
    assert client.get(BOOK, headers=me).json()["items"] == []


@pytest.mark.integration
def test_patch_rules(app):
    client, database = app
    me = sign_in(client, database)
    one = client.post(BOOK, json=address(), headers=me).json()
    path = f"{BOOK}/{one['id']}"
    for bad in [
        {},
        {"isDefault": False},
        {"provinceCode": "01"},  # the ward must come along
        {"provinceCode": "01", "wardCode": HCM_WARD},
        {"phone": None},
    ]:
        response = client.patch(path, json=bad, headers=me)
        assert response.status_code == 400, bad
    moved = client.patch(path, json={"provinceCode": "01", "wardCode": HANOI_WARD}, headers=me)
    assert moved.json()["provinceName"] == HANOI.name


@pytest.mark.integration
def test_the_book_is_private_and_needs_an_active_account(app):
    client, database = app
    me = sign_in(client, database)
    mine = client.post(BOOK, json=address(), headers=me).json()
    other = sign_in(client, database, email="other@example.com")
    assert client.get(BOOK, headers=other).json()["items"] == []
    assert (
        client.patch(f"{BOOK}/{mine['id']}", json={"label": "x"}, headers=other).status_code == 404
    )
    assert client.delete(f"{BOOK}/{mine['id']}", headers=other).status_code == 404
    assert client.get(BOOK).status_code == 401
    disabled = sign_in(client, database, email="gone@example.com", status="DISABLED")
    assert client.get(BOOK, headers=disabled).status_code == 403
    assert client.post(BOOK, json=address(), headers=disabled).status_code == 403


@pytest.mark.integration
def test_ten_addresses_at_most_even_when_added_at_once(app):
    client, database = app
    me = sign_in(client, database)
    for n in range(8):
        assert client.post(BOOK, json=address(label=f"#{n}"), headers=me).status_code == 201
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(
            pool.map(lambda n: client.post(BOOK, json=address(), headers=me).status_code, range(4))
        )
    assert codes == [201, 201, 409, 409]
    full = client.post(BOOK, json=address(), headers=me)
    assert full.json()["code"] == "ADDRESS_LIMIT_REACHED" and full.json()["details"] == {
        "limit": 10
    }
    rows = sql(
        database,
        "SELECT count(*) AS n, count(*) FILTER (WHERE is_default) AS d"
        " FROM commerce_identity.user_addresses",
    )
    assert rows[0]["n"] == 10 and rows[0]["d"] == 1


@pytest.mark.integration
def test_an_address_whose_ward_left_the_list_is_still_shown(app):
    client, database = app
    me = sign_in(client, database)
    one = client.post(BOOK, json=address(), headers=me).json()
    sql(
        database,
        "UPDATE commerce_identity.user_addresses SET ward_code = '99999' WHERE id = :id",
        {"id": one["id"]},
    )
    [shown] = client.get(BOOK, headers=me).json()["items"]
    assert shown["current"] is False and shown["wardName"] is None and shown["fullAddress"] is None
    assert shown["provinceName"] == HCM.name
    fixed = client.patch(
        f"{BOOK}/{one['id']}", json={"provinceCode": "79", "wardCode": HCM_WARD}, headers=me
    )
    assert fixed.json()["current"] is True


@pytest.mark.integration
def test_deleting_a_user_deletes_their_addresses(app):
    client, database = app
    me = sign_in(client, database)
    client.post(BOOK, json=address(), headers=me)
    sql(database, "DELETE FROM commerce_identity.refresh_sessions")
    sql(database, "DELETE FROM commerce_identity.users WHERE email = 'user@example.com'")
    assert sql(database, "SELECT * FROM commerce_identity.user_addresses") == []
