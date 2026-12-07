"""Security tests for the Origin/Referer gate (DEC-17) on the three cookie-based endpoints.

``POST /auth/refresh``, ``POST /auth/logout`` and ``POST /auth/google/link/begin`` rely on a
cookie or on a fresh password check, so a request from another site must be refused before
anything is read or written. Most cases here need no database: the gate runs before the
database session is opened, so a refused request answers 403 and an accepted one gets as far
as ``503 DATABASE_UNAVAILABLE``. The last tests use a real database (``--run-postgres``).

Header values that a real HTTP parser would refuse (control characters) are sent straight
into the ASGI app by the test client; they approximate a hostile intermediary, not the wire.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    PEM,
    identity_database,
    insert_user,
    make_settings,
    sql,
)

from commerce_identity.main import create_app
from commerce_identity.origins import origin_of_url, parse_origin
from commerce_identity.settings import Settings

ORIGIN = "http://localhost:3100"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
LINK_BEGIN = "/api/v1/auth/google/link/begin"
COOKIE_SECRET = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8"

ENDPOINTS = [
    pytest.param(REFRESH, None, id="refresh"),
    pytest.param(LOGOUT, None, id="logout"),
    pytest.param(LINK_BEGIN, {"password": PASSWORD}, id="link-begin"),
]


def raw(name: str, value: str) -> tuple[bytes, bytes]:
    """A header exactly as given (latin-1 on the wire), bypassing the client's own checks."""
    return name.encode("ascii"), value.encode("latin-1")


def settings_without_database(**overrides) -> Settings:
    values = {
        "auth_trusted_origins": ORIGIN,
        "oauth_cookie_secret": SecretStr(COOKIE_SECRET),
        "jwt_private_key_pem": SecretStr(PEM),
        **overrides,
    }
    return Settings(_env_file=None, **values)


@pytest.fixture(scope="module")
def gate():
    """An app whose database is off: it shows whether a request got past the origin gate."""
    with TestClient(create_app(settings_without_database(), clock=lambda: NOW)) as client:
        yield client


def post(client, path, body, headers):
    client.cookies.clear()
    return client.post(path, json=body, headers=headers, follow_redirects=False)


def assert_refused(response):
    assert response.status_code == 403, response.text
    assert response.json()["code"] == "FORBIDDEN"
    assert set(response.json()) == {"code", "message", "requestId"}
    assert "set-cookie" not in response.headers


def assert_passed_the_gate(response):
    # The database is off in the ``gate`` app, so anything after the gate is a 503.
    assert response.status_code == 503, response.text
    assert response.json()["code"] == "DATABASE_UNAVAILABLE"


# --- Origin header: values that must be refused ---------------------------------------------

HOSTILE_ORIGINS = [
    "null",
    "",
    " ",
    "*",
    ORIGIN + "/",
    ORIGIN + "/path",
    ORIGIN + "?x=1",
    ORIGIN + "#x",
    ORIGIN + ":3100",
    ORIGIN + ".evil.com",
    "http://localhost:3100.evil.com",
    "http://localhost.evil.com:3100",
    "http://evil.com#@localhost:3100",
    "http://evil.com?@localhost:3100",
    "http://localhost:3100@evil.com",
    "http://evil.com@localhost:3100",
    "http://:@localhost:3100",
    "http://localhost:3100\\@evil.com",
    "http://evil.com\\@localhost:3100",
    "http://localhost%3a3100",
    "http://localhost%2e",
    "https://localhost:3100",
    "HTTPS://LOCALHOST:3100",
    "ftp://localhost:3100",
    "file://localhost:3100",
    "javascript://localhost:3100",
    "//localhost:3100",
    "localhost:3100",
    "localhost",
    "http://localhost",
    "http://localhost:80",
    "http://localhost:3101",
    "http://localhost:31000",
    "http://localhost:310",
    "http://localhost:-3100",
    "http://localhost:+3100",
    "http://localhost:0x0C1C",
    "http://localhost:99999",
    "http://127.0.0.1:3100",
    "http://[::1]:3100",
    "http://localhost.:3100",
    "http://.localhost:3100",
    "http://local host:3100",
    "http://localhost:3100 http://evil.example",
    "http://localhost:3100,http://evil.example",
    "http://evil.example, http://localhost:3100",
    "http://evil.example",
    # whitespace and control characters, around and inside the value
    " " + ORIGIN,
    ORIGIN + " ",
    "\t" + ORIGIN,
    ORIGIN + "\t",
    ORIGIN + "\r",
    ORIGIN + "\n",
    ORIGIN + "\r\nX-Injected: 1",
    ORIGIN + "\x00",
    "\x00" + ORIGIN,
    "http://local\x00host:3100",
    ORIGIN + "\x7f",
    ORIGIN + "\x0b",
    # latin-1 characters that look like nothing or like ASCII
    "http://local\xadhost:3100",
    "http://localhost\xa0:3100",
    "\xa0" + ORIGIN,
    "http://loc\xe0lhost:3100",
    "http://localhost:3100\x85",
]


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize("origin", HOSTILE_ORIGINS, ids=repr)
def test_a_hostile_origin_is_refused(gate, path, body, origin):
    assert_refused(post(gate, path, body, [raw("Origin", origin)]))


@pytest.mark.parametrize("path,body", ENDPOINTS)
def test_no_origin_and_no_referer_is_refused(gate, path, body):
    assert_refused(post(gate, path, body, {}))


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize(
    "origins",
    [
        [ORIGIN, ORIGIN],
        [ORIGIN, "http://evil.example"],
        ["http://evil.example", ORIGIN],
        [ORIGIN, ""],
        ["", ORIGIN],
        ["null", ORIGIN],
    ],
    ids=repr,
)
def test_two_origin_headers_are_refused_even_when_one_is_good(gate, path, body, origins):
    assert_refused(post(gate, path, body, [raw("Origin", value) for value in origins]))


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize("origin", ["http://evil.example", "null", "", ORIGIN + "/", "x"])
def test_a_bad_origin_is_never_rescued_by_a_good_referer(gate, path, body, origin):
    headers = [raw("Origin", origin), raw("Referer", ORIGIN + "/account")]
    assert_refused(post(gate, path, body, headers))


# --- Referer: only used when there is no Origin ---------------------------------------------

HOSTILE_REFERERS = [
    "",
    " ",
    "/account",
    "account",
    "//localhost:3100/account",
    "localhost:3100/account",
    "http://evil.example/account",
    "http://evil.example/?http://localhost:3100",
    "http://evil.example/http://localhost:3100/",
    "http://evil.example/#http://localhost:3100/",
    "http://evil.example/?next=http://localhost:3100/account",
    "http://localhost:3100@evil.example/account",
    "http://localhost:3100:pw@evil.example/account",
    "http://evil.example@localhost:3100/account",
    "http://user:pw@localhost:3100/account",
    "http://@localhost:3100/account",
    "http://evil.example\\@localhost:3100/account",
    "http://localhost:3100\\@evil.example/",
    "http://localhost:3100.evil.example/account",
    "http://localhost.evil.example:3100/account",
    "https://localhost:3100/account",
    "ftp://localhost:3100/account",
    "http://localhost:3101/account",
    "http://localhost/account",
    "http://localhost:3100\t/account",
    "http://localhost:3100\n/account",
    "http://localhost:3100/account\r\nX-Injected: 1",
    "http://localhost:3100/\x00",
    "\x00http://localhost:3100/account",
    "http://localhost\xa0:3100/account",
    "http://local\xadhost:3100/account",
]


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize("referer", HOSTILE_REFERERS, ids=repr)
def test_a_hostile_referer_is_refused(gate, path, body, referer):
    assert_refused(post(gate, path, body, [raw("Referer", referer)]))


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize(
    "referers",
    [
        [ORIGIN + "/a", ORIGIN + "/b"],
        [ORIGIN + "/a", "http://evil.example/"],
        ["http://evil.example/", ORIGIN + "/a"],
    ],
    ids=repr,
)
def test_two_referer_headers_are_refused(gate, path, body, referers):
    assert_refused(post(gate, path, body, [raw("Referer", value) for value in referers]))


# --- the same values must still be accepted when they are what a browser sends ---------------


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize(
    "headers",
    [
        [raw("Origin", ORIGIN)],
        [raw("Origin", "HTTP://LOCALHOST:3100")],
        [raw("Referer", ORIGIN)],
        [raw("Referer", ORIGIN + "/")],
        [raw("Referer", ORIGIN + "/account?next=%2Fcart#top")],
        [raw("Referer", "HTTP://LocalHost:3100/Account")],
    ],
    ids=repr,
)
def test_what_a_browser_sends_passes_the_gate(gate, path, body, headers):
    assert_passed_the_gate(post(gate, path, body, headers))


@pytest.mark.parametrize("path,body", ENDPOINTS)
def test_the_gate_cannot_be_reached_by_other_methods_or_credentials_in_the_url(gate, path, body):
    gate.cookies.clear()
    assert gate.get(path, headers={"Origin": ORIGIN}).status_code == 405
    assert gate.put(path, headers={"Origin": ORIGIN}).status_code == 405
    # The path is exact: a different path never inherits the gate or the cookie route.
    assert gate.post(
        path + "/", headers={"Origin": ORIGIN}, follow_redirects=False
    ).status_code in {
        307,
        404,
    }


# --- configuration: what is trusted -----------------------------------------------------------


@pytest.mark.parametrize("path,body", ENDPOINTS)
@pytest.mark.parametrize("configured", ["", " ", ",", " , "])
def test_an_empty_trusted_list_refuses_every_request(path, body, configured):
    settings = settings_without_database(auth_trusted_origins=configured)
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        for headers in (
            [raw("Origin", ORIGIN)],
            [raw("Referer", ORIGIN + "/")],
            [raw("Origin", "null")],
            [],
        ):
            assert_refused(post(client, path, body, headers))


@pytest.mark.parametrize("path,body", ENDPOINTS)
def test_only_the_configured_origins_pass_and_default_ports_are_equal(path, body):
    trusted = "https://shop.example, http://[::1]:3100,http://localhost:3100"
    with TestClient(create_app(settings_without_database(auth_trusted_origins=trusted))) as client:
        for good in ("https://shop.example", "https://SHOP.example:443", "http://[::1]:3100"):
            assert_passed_the_gate(post(client, path, body, [raw("Origin", good)]))
        for bad in (
            "http://shop.example",
            "https://shop.example:8443",
            "https://shop.example.evil.com",
            "https://evilshop.example",
            "https://shop.example@evil.com",
            "http://[::1]",
            "http://[::2]:3100",
            "http://[::1]:3100.evil.com",
            "http://[::1:3100",
        ):
            assert_refused(post(client, path, body, [raw("Origin", bad)]))


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "http://localhost:3100/",
        "http://localhost:3100/app",
        "localhost:3100",
        "//localhost:3100",
        "http://user@localhost:3100",
        "ftp://localhost",
        "null",
        "http://localhost:3100;http://evil.example",
    ],
)
def test_a_trusted_list_that_is_not_plain_origins_stops_the_service(value):
    with pytest.raises(ValueError):
        settings_without_database(auth_trusted_origins=value)


# --- the parsing functions on their own, for values HTTP cannot carry --------------------------


@pytest.mark.parametrize(
    "value",
    [
        "http://localhost\u0131:3100",  # dotless i
        "http://l\u043ecalhost:3100",  # Cyrillic o
        "http://localhost:\uff13\uff11\uff10\uff10",  # fullwidth digits
        "http://localhost:3100\u2028",
        "http://localhost\u3002:3100",  # ideographic full stop
        "http://\uff4cocalhost:3100",  # fullwidth l
        "http://localhost\u200b:3100",  # zero-width space
        "http://xn--localhost-:3100",
        "http://localhost:\u0663\u0661\u0660\u0660",  # Arabic-Indic digits
    ],
    ids=ascii,
)
def test_look_alike_unicode_never_parses_to_the_trusted_origin(value):
    for parse in (parse_origin, origin_of_url):
        assert parse(value) != ORIGIN


@pytest.mark.parametrize("parse", [parse_origin, origin_of_url])
@pytest.mark.parametrize("value", ["", "a" * 5000, "http://" + "a" * 5000, "http://[" + "1" * 3000])
def test_parsing_never_raises_on_garbage(parse, value):
    assert parse(value) is None or isinstance(parse(value), str)


# --- CORS never grants another site the credentialed response ---------------------------------


@pytest.mark.parametrize("path,body", ENDPOINTS)
def test_a_foreign_origin_gets_no_cors_permission_even_for_a_refused_request(gate, path, body):
    response = post(gate, path, body, {"Origin": "http://evil.example"})
    assert response.status_code == 403
    # ``allow-credentials`` alone is harmless: a browser needs ``allow-origin`` to read the reply.
    assert "access-control-allow-origin" not in response.headers
    gate.cookies.clear()
    preflight = gate.options(
        path,
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers


# --- with a real database: a refused request changes nothing --------------------------------


@pytest.fixture
def live(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(
        identity_database,
        auth_trusted_origins=ORIGIN,
        oauth_cookie_secret=SecretStr(COOKIE_SECRET),
    )
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        yield client, identity_database


def sessions(database):
    return sql(database, "SELECT * FROM commerce_identity.refresh_sessions ORDER BY created_at, id")


@pytest.mark.integration
@pytest.mark.parametrize(
    "headers",
    [
        [raw("Origin", "http://evil.example")],
        [raw("Origin", "null"), raw("Referer", ORIGIN + "/")],
        [raw("Origin", ORIGIN), raw("Origin", ORIGIN)],
        [raw("Referer", "http://localhost:3100@evil.example/")],
        [raw("Referer", "http://evil.example/?http://localhost:3100")],
        [],
    ],
    ids=repr,
)
@pytest.mark.parametrize("path", [REFRESH, LOGOUT])
def test_a_refused_cookie_request_leaves_the_session_untouched(live, path, headers):
    client, database = live
    insert_user(database)
    login = client.post(
        "/api/v1/auth/login", json={"email": "user@example.com", "password": PASSWORD}
    )
    token = client.cookies.get("refreshToken")
    assert login.status_code == 200 and token
    before = sessions(database)

    client.cookies.clear()
    response = client.post(path, headers=[*headers, raw("Cookie", f"refreshToken={token}")])

    assert_refused(response)
    assert sessions(database) == before
    # The token still belongs to its owner and works from the real origin.
    client.cookies.clear()
    ok = client.post(REFRESH, headers={"Origin": ORIGIN, "Cookie": f"refreshToken={token}"})
    assert ok.status_code == 200


@pytest.mark.integration
@pytest.mark.parametrize("origin", ["http://evil.example", "null"])
def test_a_refused_link_begin_neither_checks_the_password_nor_sets_a_ticket(live, origin):
    client, database = live
    insert_user(database)
    login = client.post(
        "/api/v1/auth/login", json={"email": "user@example.com", "password": PASSWORD}
    )
    access = login.json()["accessToken"]
    client.cookies.clear()
    # A wrong password and a good one get the same answer from a foreign origin: 403 FORBIDDEN,
    # never REAUTH_FAILED, so the gate cannot be used to test passwords.
    for password in (PASSWORD, "not the password"):
        response = client.post(
            LINK_BEGIN,
            json={"password": password},
            headers={"Authorization": f"Bearer {access}", "Origin": origin},
        )
        assert_refused(response)
        assert response.json()["message"] == "Request origin is not allowed"
