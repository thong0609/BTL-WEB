"""Security tests for Google sign-in, linking and the cookies behind them (AT-27, AT-28).

The fake Google, the helpers and the fixtures come from ``test_identity_google_api``. These tests
attack what that file only samples: every byte of the sealed cookies, flows mixed with each other,
hostile callback parameters, the popup page's CSP, the configured redirect path, and the attributes
of every cookie on every branch. They need ``--run-postgres``.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import base64
import hashlib
import itertools
import json
import re
from datetime import timedelta
from urllib.parse import quote, urljoin, urlsplit

import pytest
from fastapi.testclient import TestClient
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    identity_database,
    insert_user,
    sql,
)
from test_identity_google_api import (  # noqa: F401
    CALLBACK,
    CLIENT_SECRET,
    LINK_BEGIN,
    ORIGIN,
    REDIRECT_URI,
    START,
    Clock,
    Env,
    FakeGoogle,
    assert_nothing_created,
    begin,
    callback,
    error_code,
    google,
    google_settings,
    identities_rows,
    link_begin,
    password_login,
    popup_message,
    query_of,
    run_flow,
    sessions,
    users,
)

from commerce_identity.google_oauth import (
    ACCOUNT_LINK_REQUIRED,
    GOOGLE_ALREADY_LINKED,
    GOOGLE_AUTH_FAILED,
    GOOGLE_EMAIL_MISMATCH,
    GOOGLE_EMAIL_UNVERIFIED,
    GOOGLE_IDENTITY_TAKEN,
    parse_result_path,
    popup_page,
    popup_script,
    redirect_location,
)
from commerce_identity.main import create_app
from commerce_identity.settings import Settings

ALL_CODES = [
    ACCOUNT_LINK_REQUIRED,
    GOOGLE_ALREADY_LINKED,
    GOOGLE_AUTH_FAILED,
    GOOGLE_EMAIL_MISMATCH,
    GOOGLE_EMAIL_UNVERIFIED,
    GOOGLE_IDENTITY_TAKEN,
]
ACCOUNT_EMAIL = "user@example.com"
SEVEN_DAYS = 7 * 24 * 3600

# --- helpers --------------------------------------------------------------------------------


def cookie_headers(response) -> dict[str, list[str]]:
    """name -> [value, attribute, ...] (attributes lowercased) for every Set-Cookie."""
    result: dict[str, list[str]] = {}
    for header in response.headers.get_list("set-cookie"):
        first, *attributes = [part.strip() for part in header.split(";")]
        name, _, value = first.partition("=")
        assert name not in result, f"{name} is set twice"
        result[name] = [value, *[a.lower() for a in attributes]]
    return result


def cookie_value(response, name: str) -> str:
    return cookie_headers(response)[name][0]


def hit(env, *, cookie=None, ticket=None, **query):
    """The callback with exactly these cookies and this query, ignoring the cookie jar."""
    parts = []
    if cookie is not None:
        parts.append(f"googleOAuth={cookie}")
    if ticket is not None:
        parts.append(f"googleLinkTicket={ticket}")
    env.client.cookies.clear()
    headers = {"Cookie": "; ".join(parts)} if parts else {}
    return env.client.get(CALLBACK, params=query, headers=headers, follow_redirects=False)


def login_flow(env, *, display="popup"):
    """Start a login flow; return its authorization parameters and sealed cookie."""
    env.client.cookies.clear()
    response, params = begin(env, display=display)
    assert response.status_code == 302
    cookie = cookie_value(response, "googleOAuth")
    env.client.cookies.clear()
    return params, cookie


def link_flow(env, access, *, display="popup"):
    """Re-enter the password, then start a link flow. Returns (params, oauth cookie, ticket)."""
    response = link_begin(env, access)
    assert response.status_code == 204, response.text
    ticket = cookie_value(response, "googleLinkTicket")
    env.client.cookies.clear()
    started = env.client.get(
        START,
        params={"intent": "link", "display": display},
        headers={"Cookie": f"googleLinkTicket={ticket}"},
        follow_redirects=False,
    )
    assert started.status_code == 302, started.text
    cookie = cookie_value(started, "googleOAuth")
    env.client.cookies.clear()
    return query_of(started), cookie, ticket


def assert_failed_quietly(env, response, *, users_count=0):
    assert error_code(response) == GOOGLE_AUTH_FAILED
    assert env.fake.requests == [], "a forged cookie must not cause any call to Google"
    assert_nothing_created(env, users_count=users_count)


# --- one flow never completes with the pieces of another ---------------------------------------


@pytest.mark.integration
def test_cookie_state_and_code_of_different_flows_never_combine(google):
    flows = {name: login_flow(google) for name in "AB"}
    failures = []
    for cookie_of, state_of, code_of in itertools.product("AB", repeat=3):
        if cookie_of == state_of == code_of:
            continue
        code = google.fake.issue(flows[code_of][0])
        response = hit(
            google, cookie=flows[cookie_of][1], state=flows[state_of][0]["state"], code=code
        )
        failures.append(((cookie_of, state_of, code_of), error_code(response)))
    assert [code for _, code in failures] == [GOOGLE_AUTH_FAILED] * 6, failures
    assert_nothing_created(google)
    # The matching trio is the only one that works.
    code = google.fake.issue(flows["A"][0])
    ok = hit(google, cookie=flows["A"][1], state=flows["A"][0]["state"], code=code)
    assert popup_message(ok)["status"] == "success"
    assert len(users(google)) == 1


@pytest.mark.integration
def test_an_id_token_for_another_flows_nonce_is_refused(google):
    (params_a, cookie_a), (params_b, _) = login_flow(google), login_flow(google)
    # The code is bound to flow A's PKCE challenge, but the ID Token inside carries B's nonce.
    code = google.fake.issue({**params_a, "nonce": params_b["nonce"]})
    response = hit(google, cookie=cookie_a, state=params_a["state"], code=code)
    assert error_code(response) == GOOGLE_AUTH_FAILED
    assert_nothing_created(google)
    # With its own nonce the very same flow succeeds, so the refusal was about the nonce.
    code = google.fake.issue(params_a)
    assert (
        popup_message(hit(google, cookie=cookie_a, state=params_a["state"], code=code))["status"]
        == "success"
    )


@pytest.mark.integration
def test_an_id_token_without_a_nonce_or_with_an_empty_one_is_refused(google):
    params, cookie = login_flow(google)
    for value in ("", None, 5, ["x"]):
        code = google.fake.issue({**params, "nonce": "placeholder"}, nonce=value)
        response = hit(google, cookie=cookie, state=params["state"], code=code)
        assert error_code(response) == GOOGLE_AUTH_FAILED, value
    assert_nothing_created(google)


@pytest.mark.integration
def test_a_login_started_by_an_attacker_cannot_be_finished_in_a_victims_browser(google):
    attacker_params, attacker_cookie = login_flow(google)
    attacker_code = google.fake.issue(attacker_params, sub="attacker-sub", email="evil@example.com")
    victim_params, victim_cookie = login_flow(google)
    for victim_cookies in (None, victim_cookie, "garbage"):
        # The attacker gets the victim's browser to open the callback link with the attacker's
        # own state and code. The victim's browser holds no matching cookie.
        response = hit(
            google, cookie=victim_cookies, state=attacker_params["state"], code=attacker_code
        )
        assert error_code(response) == GOOGLE_AUTH_FAILED
    assert_nothing_created(google)
    assert "refreshToken" not in cookie_headers(response)


@pytest.mark.integration
def test_replaying_a_completed_callback_opens_no_second_session(google):
    params, cookie = login_flow(google)
    code = google.fake.issue(params)
    first = hit(google, cookie=cookie, state=params["state"], code=code)
    assert popup_message(first)["status"] == "success"
    opened = len(sessions(google))
    for _ in range(3):
        replay = hit(google, cookie=cookie, state=params["state"], code=code)
        assert error_code(replay) == GOOGLE_AUTH_FAILED
        assert "refreshtoken" not in cookie_headers(replay)
    assert len(sessions(google)) == opened == 1
    assert len(users(google)) == 1


@pytest.mark.integration
def test_a_cookie_cannot_outlive_its_ten_minutes(google):
    params, cookie = login_flow(google)
    code = google.fake.issue(params)
    google.clock.now = NOW + timedelta(minutes=10)
    assert (
        error_code(hit(google, cookie=cookie, state=params["state"], code=code))
        == GOOGLE_AUTH_FAILED
    )
    assert_nothing_created(google)


# --- every byte of the sealed cookies ---------------------------------------------------------


def encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def flipped_values(value: str):
    """Yield (label, mutated value): single-bit flips over the nonce, ciphertext and tag."""
    raw = decode(value)
    nonce_end, tag_start = 12, len(raw) - 16
    for index in range(len(raw)):
        bits = range(8) if index < nonce_end or index >= tag_start else [index % 8]
        for bit in bits:
            changed = bytearray(raw)
            changed[index] ^= 1 << bit
            region = "nonce" if index < nonce_end else "tag" if index >= tag_start else "body"
            yield f"{region}[{index}]^{bit}", encode(bytes(changed))


def mangled_values(value: str):
    """Yield (label, mutated value), skipping a mutation that happens to change nothing.

    The value is random: one without "-" or "_" (about 2% of runs) is left as it is by
    "standard-alphabet", and the unchanged cookie would rightly be accepted.
    """
    for label, changed in _mangled_candidates(value):
        if changed != value:
            yield label, changed


def _mangled_candidates(value: str):
    last = value[-1]
    other = "A" if last != "A" else "B"
    yield "empty", ""
    yield "one-char", value[:1]
    yield "dropped-first", value[1:]
    yield "dropped-last", value[:-1]
    yield "doubled", value + value
    yield "padded", value + "="
    yield "extra-char", value + "A"
    yield "last-char-changed", value[:-1] + other
    yield "reversed", value[::-1]
    yield "upper", value.upper()
    yield "lower", value.lower()
    yield "standard-alphabet", value.replace("-", "+").replace("_", "/")
    yield "swapped-halves", value[len(value) // 2 :] + value[: len(value) // 2]
    yield "spaced", value[:20] + " " + value[20:]
    yield "huge", value * 200


@pytest.mark.integration
def test_flipping_any_bit_of_the_oauth_cookie_makes_it_useless(google):
    params, cookie = login_flow(google)
    code = google.fake.issue(params)
    checked = 0
    for label, changed in itertools.chain(flipped_values(cookie), mangled_values(cookie)):
        response = hit(google, cookie=changed, state=params["state"], code=code)
        assert error_code(response) == GOOGLE_AUTH_FAILED, label
        checked += 1
    assert checked > 300
    assert_failed_quietly(google, hit(google, cookie="x", state="y", code="z"))
    # The untouched cookie still completes the flow with the same code.
    assert (
        popup_message(hit(google, cookie=cookie, state=params["state"], code=code))["status"]
        == "success"
    )
    assert len(users(google)) == 1


@pytest.mark.integration
def test_flipping_any_bit_of_the_link_ticket_makes_it_useless(google):
    user_id, access = password_login(google, email=ACCOUNT_EMAIL)
    params, cookie, ticket = link_flow(google, access)
    code = google.fake.issue(params, email=ACCOUNT_EMAIL)
    for label, changed in itertools.chain(flipped_values(ticket), mangled_values(ticket)):
        response = hit(google, cookie=cookie, ticket=changed, state=params["state"], code=code)
        assert error_code(response) == GOOGLE_AUTH_FAILED, label
        # And the same value is no good to start a link flow either.
        started = google.client.get(
            START,
            params={"intent": "link"},
            headers={"Cookie": f"googleLinkTicket={changed}"},
            follow_redirects=False,
        )
        assert started.status_code == 400, label
    assert identities_rows(google) == []
    ok = hit(google, cookie=cookie, ticket=ticket, state=params["state"], code=code)
    assert popup_message(ok)["status"] == "success"
    assert len(identities_rows(google)) == 1


@pytest.mark.integration
def test_a_cookie_sealed_under_one_name_is_worthless_under_the_other(google):
    _, access = password_login(google, email=ACCOUNT_EMAIL)
    params, oauth_cookie, ticket = link_flow(google, access)
    code = google.fake.issue(params, email=ACCOUNT_EMAIL)
    # The OAuth cookie presented as the ticket, and the ticket as the OAuth cookie.
    swapped = hit(google, cookie=ticket, ticket=oauth_cookie, state=params["state"], code=code)
    assert error_code(swapped) == GOOGLE_AUTH_FAILED
    only_oauth_as_ticket = hit(
        google, cookie=oauth_cookie, ticket=oauth_cookie, state=params["state"], code=code
    )
    assert error_code(only_oauth_as_ticket) == GOOGLE_AUTH_FAILED
    only_ticket_as_oauth = hit(google, cookie=ticket, state=params["state"], code=code)
    assert error_code(only_ticket_as_oauth) == GOOGLE_AUTH_FAILED
    started = google.client.get(
        START,
        params={"intent": "link"},
        headers={"Cookie": f"googleLinkTicket={oauth_cookie}"},
        follow_redirects=False,
    )
    assert started.status_code == 400
    assert identities_rows(google) == []


@pytest.mark.integration
def test_a_ticket_of_another_user_cannot_complete_a_link(google):
    alice, alice_access = password_login(google, email="alice@example.com")
    bob, bob_access = password_login(google, email="bob@example.com")
    alice_params, alice_cookie, alice_ticket = link_flow(google, alice_access)
    bob_params, bob_cookie, bob_ticket = link_flow(google, bob_access)
    for params, cookie, ticket, email in (
        (alice_params, alice_cookie, bob_ticket, "alice@example.com"),
        (bob_params, bob_cookie, alice_ticket, "bob@example.com"),
    ):
        code = google.fake.issue(params, email=email, sub=f"sub-{email}")
        assert (
            error_code(hit(google, cookie=cookie, ticket=ticket, state=params["state"], code=code))
            == GOOGLE_AUTH_FAILED
        )
    assert identities_rows(google) == []
    # A ticket with nobody's flow behind it links nothing either.
    login_params, login_cookie = login_flow(google)
    code = google.fake.issue(login_params, email="alice@example.com", sub="s")
    response = hit(
        google, cookie=login_cookie, ticket=alice_ticket, state=login_params["state"], code=code
    )
    assert error_code(response) == ACCOUNT_LINK_REQUIRED
    assert identities_rows(google) == []
    assert len(sessions(google)) == 2  # only the two password logins


@pytest.mark.integration
def test_a_disabled_account_gets_no_session_from_google(google):
    first = run_flow(google)
    assert popup_message(first)["status"] == "success"
    opened = len(sessions(google))
    sql(google.database, "UPDATE commerce_identity.users SET status='DISABLED'")
    for display in ("popup", "redirect"):
        response = run_flow(google, display=display)
        if display == "popup":
            assert error_code(response) == GOOGLE_AUTH_FAILED
        else:
            assert response.headers["location"] == "/login?google=error&code=GOOGLE_AUTH_FAILED"
        assert "refreshToken" not in cookie_headers(response)
    assert len(sessions(google)) == opened


@pytest.mark.integration
def test_an_access_token_alone_never_starts_a_link(google):
    _, access = password_login(google, email=ACCOUNT_EMAIL)
    google.client.cookies.clear()
    started = google.client.get(
        START,
        params={"intent": "link"},
        headers={"Authorization": f"Bearer {access}"},
        follow_redirects=False,
    )
    assert started.status_code == 400
    assert "set-cookie" not in started.headers
    # Nor does a wrong password issue a ticket.
    refused = google.client.post(
        LINK_BEGIN,
        json={"password": "not the password"},
        headers={"Authorization": f"Bearer {access}", "Origin": ORIGIN},
    )
    assert refused.status_code == 403 and refused.json()["code"] == "REAUTH_FAILED"
    assert "set-cookie" not in refused.headers


@pytest.mark.integration
def test_a_ticket_does_not_survive_the_user_being_disabled_or_the_ticket_expiring(google):
    user_id, access = password_login(google, email=ACCOUNT_EMAIL)
    params, cookie, ticket = link_flow(google, access)
    code = google.fake.issue(params, email=ACCOUNT_EMAIL)
    sql(google.database, "UPDATE commerce_identity.users SET status='DISABLED'")
    assert (
        error_code(hit(google, cookie=cookie, ticket=ticket, state=params["state"], code=code))
        == GOOGLE_AUTH_FAILED
    )
    assert identities_rows(google) == []
    sql(google.database, "UPDATE commerce_identity.users SET status='ACTIVE'")
    google.clock.now = NOW + timedelta(minutes=5)
    code = google.fake.issue(params, email=ACCOUNT_EMAIL)
    assert (
        error_code(hit(google, cookie=cookie, ticket=ticket, state=params["state"], code=code))
        == GOOGLE_AUTH_FAILED
    )
    assert identities_rows(google) == []


# --- what the callback may repeat ---------------------------------------------------------------

PAYLOADS = [
    "<script>alert(1)</script>",
    '"><img src=x onerror=alert(1)>',
    "';alert(1);//",
    "</script><script>alert(1)</script>",
    "javascript:alert(1)",
    "//evil.example/steal",
    "http://evil.example/",
    "%0d%0aSet-Cookie:%20pwn=1",
    "\r\nSet-Cookie: pwn=1",
    "{{7*7}}${7*7}",
    "../../etc/passwd",
    "\u2028\u2029",
    "ünïcödé-Ω",
    "A" * 5000,
]


def _header_texts(response):
    """Header values, with each Set-Cookie value left out (name and attributes stay).

    Cookie values are sealed or random base64, so they can contain any short string by chance
    (such as "pwn"): checking them made these tests fail at random. An injected cookie or
    header still shows up as a cookie name, an attribute or another header's value.
    """
    for name, value in response.headers.multi_items():
        if name.lower() == "set-cookie":
            cookie_name, _, rest = value.partition("=")
            _, _, attributes = rest.partition(";")
            yield f"{cookie_name};{attributes}"
        else:
            yield value


def assert_nothing_echoed(response, payload):
    headers = list(_header_texts(response))
    haystacks = [response.text, *headers]
    for form in {payload, quote(payload), quote(payload, safe=""), payload.lower()}:
        if len(form) < 4:
            continue
        for haystack in haystacks:
            assert form not in haystack, (form[:40], haystack[:120])
    assert not any("pwn" in value.lower() for value in headers)
    assert all(name.lower() != "pwn" for name in response.headers)


@pytest.mark.integration
@pytest.mark.parametrize("display", ["popup", "redirect"])
@pytest.mark.parametrize(
    "field", ["error", "code", "state", "intent", "display", "next", "redirect_uri"]
)
def test_callback_input_never_appears_in_the_page_or_the_headers(google, display, field):
    for payload in PAYLOADS:
        params, cookie = login_flow(google, display=display)
        base = {"state": params["state"], "code": google.fake.issue(params)}
        for cookies in (cookie, None):
            query = {**base, field: payload}
            response = hit(google, cookie=cookies, **query)
            expected = 302 if display == "redirect" and cookies else 200
            assert response.status_code == expected, (field, payload[:20], response.status_code)
            assert_nothing_echoed(response, payload)
            if response.status_code == 200:
                message = popup_message(response)
                assert set(message) <= {"type", "status", "code"}
                assert message.get("code") in {None, *ALL_CODES}
            else:
                assert re.fullmatch(
                    r"/login\?google=(success|error&code=[A-Z_]+)", response.headers["location"]
                )
        google.fake.codes.clear()


@pytest.mark.integration
def test_non_ascii_or_malformed_parameters_never_crash_the_callback(google):
    params, cookie = login_flow(google)
    for query in (
        {"state": "ünï", "code": "x"},
        {"state": params["state"], "code": "\x00"},
        {"state": "\x00", "code": "x"},
        {"state": "", "code": ""},
        {"state": params["state"][:-1], "code": "x"},
        {"state": params["state"] + "x", "code": "x"},
        {"state": params["state"].upper(), "code": "x"},
    ):
        response = hit(google, cookie=cookie, **query)
        assert response.status_code == 200, query
        assert error_code(response) == GOOGLE_AUTH_FAILED
    for raw_query in (
        "state=%ff%fe&code=x",
        "state=%E0%A4%A&code=x",
        "code=x&code=y&state=z",
        "error[]=1&state=a",
    ):
        google.client.cookies.clear()
        response = google.client.get(
            f"{CALLBACK}?{raw_query}",
            headers={"Cookie": f"googleOAuth={cookie}"},
            follow_redirects=False,
        )
        assert response.status_code in {200, 400}, raw_query
    assert_nothing_created(google)


@pytest.mark.integration
def test_the_start_endpoint_ignores_every_parameter_that_could_steer_the_redirect(google):
    for extra in (
        {"redirect_uri": "http://evil.example/cb"},
        {"client_id": "other"},
        {"state": "mine", "nonce": "mine", "code_challenge": "mine", "scope": "admin"},
        {"response_type": "token"},
        {"next": "http://evil.example"},
        {"authorization_endpoint": "http://evil.example/auth"},
    ):
        google.client.cookies.clear()
        response = google.client.get(
            START,
            params=extra,
            headers={
                "X-Forwarded-Host": "evil.example",
                "X-Forwarded-Proto": "https",
                "Host": "evil.example",
            },
            follow_redirects=False,
        )
        assert response.status_code == 302
        location = urlsplit(response.headers["location"])
        assert (location.scheme, location.netloc, location.path) == (
            "https",
            "accounts.google.com",
            "/o/oauth2/v2/auth",
        )
        query = query_of(response)
        assert query["redirect_uri"] == REDIRECT_URI
        assert query["response_type"] == "code" and query["scope"] == "openid email profile"
        assert query["state"] != "mine" and query["nonce"] != "mine"
        assert query["code_challenge_method"] == "S256"
        assert CLIENT_SECRET not in response.headers["location"]
        assert "code_verifier" not in query


# --- the popup page ----------------------------------------------------------------------------


def script_of(html: str) -> str:
    scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
    assert len(scripts) == 1
    assert html.count("<script") == 1
    return scripts[0]


def policy_directives(policy: str) -> dict[str, str]:
    return {
        directive.split(" ", 1)[0]: directive.split(" ", 1)[1] if " " in directive else ""
        for directive in (part.strip() for part in policy.split(";"))
        if directive
    }


def assert_safe_page(html: str, policy: str, code: str | None):
    script = script_of(html)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    directives = policy_directives(policy)
    assert directives == {
        "default-src": "'none'",
        "script-src": f"'sha256-{digest}'",
        "base-uri": "'none'",
        "form-action": "'none'",
        "frame-ancestors": "'none'",
    }
    for forbidden in ("unsafe-inline", "unsafe-eval", "data:", "http:", "https:", "*", "nonce-"):
        assert forbidden not in policy
    assert not re.search(r"\son\w+\s*=", html, flags=re.I), "inline event handler"
    for fragment in (
        "src=",
        "href=",
        "<iframe",
        "<object",
        "<embed",
        "<link",
        "<base",
        "javascript:",
        "<form",
        "<img",
        "<style",
    ):
        assert fragment not in html.lower()
    for fragment in (
        "eval(",
        "innerHTML",
        "document.write",
        "location.href",
        "location=",
        "fetch(",
        "XMLHttpRequest",
        "localStorage",
        "document.cookie",
        "'*'",
        '"*"',
    ):
        assert fragment not in script
    assert "window.opener.postMessage(m,location.origin)" in script
    assert 'new BroadcastChannel("commerce-google-auth")' in script
    assert script.count("</") == 0
    expected = {"type": "google-auth", "status": "success" if code is None else "error"}
    if code is not None:
        expected["code"] = code
    assert json.loads(re.search(r"var m=(\{.*?\});", script).group(1)) == expected


@pytest.mark.parametrize("code", [None, *ALL_CODES])
def test_the_popup_page_allows_exactly_its_own_script_and_nothing_else(code):
    html, policy = popup_page(code=code)
    assert_safe_page(html, policy, code)


@pytest.mark.integration
@pytest.mark.parametrize("secure", [False, True])
def test_the_popup_page_over_http_has_the_headers_that_stop_sniffing_caching_and_leaks(
    identity_database, secure
):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock, fake = Clock(), FakeGoogle()
    app = create_app(google_settings(identity_database, refresh_cookie_secure=secure), clock=clock)
    with TestClient(app) as client:
        fake.attach(app.state.auth)
        env = Env(client, identity_database, clock, fake, app)
        params, cookie = login_flow(env)
        success = hit(env, cookie=cookie, state=params["state"], code=fake.issue(params))
        failure = hit(env, cookie=cookie, state="wrong", code="x")
    for response, code in ((success, None), (failure, GOOGLE_AUTH_FAILED)):
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/html; charset=utf-8"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert_safe_page(response.text, response.headers["content-security-policy"], code)


def test_every_script_is_different_per_result_so_a_hash_never_covers_two_outcomes():
    scripts = {code: popup_script(code=code) for code in [None, *ALL_CODES]}
    assert len(set(scripts.values())) == len(scripts)


# --- the configured redirect path ---------------------------------------------------------------

BASE = "https://shop.example/api/v1/auth/google/callback"


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "login",
        "evil.com",
        "//evil.com",
        "///evil.com",
        "/\\evil.com",
        "\\\\evil.com",
        "/\\/evil.com",
        "http://evil.com",
        "https://evil.com/login",
        "javascript:alert(1)",
        "data:text/html,x",
        "/login?x=1",
        "/login#x",
        "/login?",
        "/login#",
        "/%2fevil.com",
        "/%5cevil.com",
        "/@evil.com",
        "/login@evil.com",
        "/login\n",
        "/login\r\nX: 1",
        "/login\t",
        "/lo gin",
        "/\u2215evil.com",
        "/\uff0fevil.com",
        "/\u202eevil",
        "/login\x00",
        "/\x7f",
        "/" + "a" * 200,
        "/:",
        "/a:b",
        "/a;b",
        "/a,b",
        "/a b",
        "/a'b",
        '/a"b',
        "/a<b",
        "/a|b",
    ],
    ids=ascii,
)
def test_a_result_path_that_could_leave_the_site_is_refused_at_startup(value):
    with pytest.raises(ValueError):
        parse_result_path(value)
    with pytest.raises(ValueError):
        Settings(_env_file=None, google_result_redirect_path=value)


def test_every_accepted_result_path_stays_on_the_same_site_whatever_follows():
    """Exhaustive over a hostile alphabet: nothing accepted resolves to another host."""
    accepted = 0
    for length in range(1, 6):
        for chars in itertools.product("/\\.:@%?#a-", repeat=length):
            candidate = "".join(chars)
            try:
                path = parse_result_path(candidate)
            except ValueError:
                continue
            accepted += 1
            assert path.startswith("/") and not path.startswith("//")
            assert "\\" not in path and "?" not in path and "#" not in path and "@" not in path
            for outcome in (None, "GOOGLE_AUTH_FAILED"):
                location = redirect_location(path, code=outcome)
                resolved = urlsplit(urljoin(BASE, location))
                assert (resolved.scheme, resolved.netloc) == ("https", "shop.example"), location
                assert not location.startswith("//")
    assert accepted > 100


@pytest.mark.integration
@pytest.mark.parametrize("path", ["/login", "/account/link", "/a/b/c-d_e.f~g", "/"])
def test_the_redirect_location_is_the_configured_path_and_nothing_from_the_request(
    identity_database, path
):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock, fake = Clock(), FakeGoogle()
    app = create_app(
        google_settings(identity_database, google_result_redirect_path=path), clock=clock
    )
    with TestClient(app) as client:
        fake.attach(app.state.auth)
        env = Env(client, identity_database, clock, fake, app)
        params, cookie = login_flow(env, display="redirect")
        hostile = {
            "redirect_uri": "http://evil.example",
            "next": "//evil.example",
            "path": "//evil.example",
        }
        spoofed = {
            "X-Forwarded-Host": "evil.example",
            "Host": "evil.example",
            "Origin": "http://evil.example",
            "Referer": "http://evil.example/",
        }
        env.client.cookies.clear()
        ok = client.get(
            CALLBACK,
            params={"state": params["state"], "code": fake.issue(params), **hostile},
            headers={"Cookie": f"googleOAuth={cookie}", **spoofed},
            follow_redirects=False,
        )
        failed = client.get(
            CALLBACK,
            params={"state": "x", "code": "y", **hostile},
            headers={"Cookie": f"googleOAuth={cookie}", **spoofed},
            follow_redirects=False,
        )
    assert ok.status_code == failed.status_code == 302
    assert ok.headers["location"] == f"{path}?google=success"
    assert failed.headers["location"] == f"{path}?google=error&code=GOOGLE_AUTH_FAILED"


# --- cookie attributes on every branch ----------------------------------------------------------


@pytest.fixture(params=[False, True], ids=["plain", "secure"])
def any_google(request, identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    clock, fake = Clock(), FakeGoogle()
    app = create_app(
        google_settings(identity_database, refresh_cookie_secure=request.param), clock=clock
    )
    with TestClient(app) as client:
        fake.attach(app.state.auth)
        env = Env(client, identity_database, clock, fake, app)
        env.secure = request.param
        yield env


def assert_cookie(headers, name, *, path, max_age, secure, value_empty=False):
    assert name in headers, (name, sorted(headers))
    value, *attributes = headers[name]
    assert (value in {"", '""'}) is value_empty
    assert f"path={path}" in attributes
    assert f"max-age={max_age}" in attributes
    assert "httponly" in attributes
    assert "samesite=lax" in attributes
    assert ("secure" in attributes) is secure
    assert not [a for a in attributes if a.startswith("domain")], "cookies must be host-only"
    known = {f"path={path}", f"max-age={max_age}", "httponly", "samesite=lax", "secure"}
    extras = [a for a in attributes if a not in known and not a.startswith("expires=")]
    assert extras == [], extras


def assert_both_google_cookies_deleted(headers, secure):
    for name in ("googleOAuth", "googleLinkTicket"):
        assert_cookie(
            headers, name, path="/api/v1/auth/google", max_age=0, secure=secure, value_empty=True
        )


@pytest.mark.integration
def test_cookie_attributes_on_start_link_begin_and_every_callback_branch(any_google):
    env, secure = any_google, any_google.secure
    google_path = "/api/v1/auth/google"

    # start
    started = env.client.get(START, follow_redirects=False)
    headers = cookie_headers(started)
    assert set(headers) == {"googleOAuth"}
    assert_cookie(headers, "googleOAuth", path=google_path, max_age=600, secure=secure)
    assert started.headers["cache-control"] == "no-store"
    cookie = headers["googleOAuth"][0]
    params = query_of(started)

    # link/begin
    _, access = password_login(env, email=ACCOUNT_EMAIL)
    begun = link_begin(env, access)
    headers = cookie_headers(begun)
    assert set(headers) == {"googleLinkTicket"}
    assert_cookie(headers, "googleLinkTicket", path=google_path, max_age=300, secure=secure)
    assert begun.headers["cache-control"] == "no-store"
    env.client.cookies.clear()

    branches = {}
    # failure branches
    branches["no cookie"] = hit(env, state="x", code="y")
    branches["garbage cookie"] = hit(env, cookie="garbage", state="x", code="y")
    branches["wrong state"] = hit(env, cookie=cookie, state="x", code="y")
    branches["google error"] = hit(env, cookie=cookie, state=params["state"], error="access_denied")
    branches["code rejected"] = hit(env, cookie=cookie, state=params["state"], code="unknown")
    env.fake.token_mode = "network"
    branches["google down"] = hit(env, cookie=cookie, state=params["state"], code="x")
    env.fake.token_mode = "ok"
    unverified = env.fake.issue(params, email_verified=False)
    branches["email unverified"] = hit(env, cookie=cookie, state=params["state"], code=unverified)
    taken = env.fake.issue(params, email=ACCOUNT_EMAIL)
    branches["account link required"] = hit(env, cookie=cookie, state=params["state"], code=taken)
    for name, response in branches.items():
        headers = cookie_headers(response)
        assert set(headers) == {"googleOAuth", "googleLinkTicket"}, name
        assert_both_google_cookies_deleted(headers, secure)
        assert response.headers["cache-control"] == "no-store", name

    # a redirect-display failure
    redirect_cookie = cookie_value(
        env.client.get(START, params={"display": "redirect"}, follow_redirects=False), "googleOAuth"
    )
    env.client.cookies.clear()
    redirected = hit(env, cookie=redirect_cookie, state="x", code="y")
    assert redirected.status_code == 302
    assert_both_google_cookies_deleted(cookie_headers(redirected), secure)

    # login success, popup and redirect: the refresh cookie appears, both Google cookies go
    for display in ("popup", "redirect"):
        env.client.cookies.clear()
        flow_params, flow_cookie = login_flow(env, display=display)
        code = env.fake.issue(flow_params, sub=f"sub-{display}", email=f"{display}@example.com")
        success = hit(env, cookie=flow_cookie, state=flow_params["state"], code=code)
        headers = cookie_headers(success)
        assert set(headers) == {"googleOAuth", "googleLinkTicket", "refreshToken"}, display
        assert_both_google_cookies_deleted(headers, secure)
        assert_cookie(
            headers, "refreshToken", path="/api/v1/auth", max_age=SEVEN_DAYS, secure=secure
        )
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", headers["refreshToken"][0])

    # link success: no new session, so no refresh cookie
    link_params, link_cookie, link_ticket = link_flow(env, access)
    code = env.fake.issue(link_params, email=ACCOUNT_EMAIL, sub="sub-link")
    linked = hit(env, cookie=link_cookie, ticket=link_ticket, state=link_params["state"], code=code)
    assert popup_message(linked)["status"] == "success"
    headers = cookie_headers(linked)
    assert set(headers) == {"googleOAuth", "googleLinkTicket"}
    assert_both_google_cookies_deleted(headers, secure)


@pytest.mark.integration
def test_refused_requests_set_no_cookie_at_all(google):
    cases = [
        google.client.get(START, params={"intent": "link"}, follow_redirects=False),
        google.client.get(START, params={"intent": "other"}, follow_redirects=False),
        google.client.get(START, params={"display": "iframe"}, follow_redirects=False),
        google.client.post(LINK_BEGIN, json={"password": PASSWORD}, headers={"Origin": ORIGIN}),
        google.client.post(
            LINK_BEGIN,
            json={"password": PASSWORD},
            headers={"Origin": "http://evil.example", "Authorization": "Bearer x"},
        ),
        google.client.post(
            LINK_BEGIN,
            json={"password": PASSWORD, "extra": 1},
            headers={"Origin": ORIGIN, "Authorization": "Bearer x"},
        ),
    ]
    for response in cases:
        assert response.status_code in {400, 401, 403}, response.text
        assert "set-cookie" not in response.headers
