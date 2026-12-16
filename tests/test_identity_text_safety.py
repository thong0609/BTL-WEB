"""Text the database cannot store: U+0000 and lone surrogates (U+D800-U+DFFF).

Unit tests for ``text_safety``; the request schemas; registration, login and ``create-admin``
with such text in every field; and Google sign-in and linking, where the ``name`` claim is
cleaned and an unstorable ``email`` or ``sub`` is a plain GOOGLE_AUTH_FAILED. Whatever the
input, the answer is never a 500 and nothing is written. The API tests need ``--run-postgres``.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import itertools
import random

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError
from test_identity_admin_cli import invoke
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    identity_database,
    insert_user,
    make_settings,
    register_body,
    sql,
)
from test_identity_google_api import (  # noqa: F401
    GOOGLE_EMAIL,
    LINK_BEGIN,
    ORIGIN,
    google,
    identities_rows,
    link_begin,
    password_login,
    popup_message,
    run_flow,
    sessions,
    users,
)
from test_identity_google_api import error_code as popup_error
from test_identity_security_google import cookie_headers, hit, link_flow

from commerce_identity import auth_service
from commerce_identity.main import create_app
from commerce_identity.schemas import (
    FULL_NAME_MAX_LENGTH,
    Email,
    FullName,
    LoginRequest,
    RegisterRequest,
)
from commerce_identity.text_safety import has_unstorable_text, strip_unstorable_text

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
JSON = {"Content-Type": "application/json"}

VALID_TEXT = [
    "",
    "a",
    "plain ASCII text",
    "Nguy\u1ec5n V\u0103n An",  # precomposed Vietnamese
    "Nguye\u0302\u0303n Va\u0306n An",  # the same with combining marks
    "e\u0301",
    "\U0001f600",  # emoji: one code point above the BMP, not a surrogate
    "\U0001f468\u200d\U0001f469\u200d\U0001f467",  # a ZWJ sequence
    "\u05e9\u05dc\u05d5\u05dd",  # Hebrew (right to left)
    "\u0645\u0631\u062d\u0628\u0627",  # Arabic
    "\u200f\u202e text \u202c",  # direction marks
    "\ud7ff",  # the last code point before the surrogates
    "\ue000",  # the first one after them
    "\ufffd\uffff",
    "tab\tnewline\nreturn\r",
    "\x01\x1f\x7f",  # other control characters are storable
    "\u3042\u30a2\u4e2d\u6587",
]
UNSTORABLE_TEXT = [
    "\x00",
    "\x00\x00",
    "\x00abc",
    "ab\x00cd",
    "abc\x00",
    "\ud800",
    "\udbff",
    "\udc00",
    "\udfff",
    "ab\ud800cd",
    "\ud800\udc00",  # two lone surrogates in a Python str, not an emoji
    "\U0001f600\x00\U0001f600",
    "Nguy\u1ec5n\x00",
]


# --- text_safety -------------------------------------------------------------------------------


@pytest.mark.parametrize("value", VALID_TEXT, ids=ascii)
def test_valid_text_is_never_refused_or_changed(value):
    assert has_unstorable_text(value) is False
    assert strip_unstorable_text(value) == value


@pytest.mark.parametrize("value", UNSTORABLE_TEXT, ids=ascii)
def test_unstorable_text_is_detected_wherever_it_sits(value):
    assert has_unstorable_text(value) is True
    cleaned = strip_unstorable_text(value)
    assert has_unstorable_text(cleaned) is False
    cleaned.encode("utf-8")  # a database driver can encode it
    assert "\x00" not in cleaned


@pytest.mark.parametrize(
    "value,expected",
    [
        ("a\x00b", "ab"),
        ("\x00", ""),
        ("\x00\x00x\x00", "x"),
        ("\U0001f600\x00\U0001f600", "\U0001f600\U0001f600"),
        ("\ud800x\udfff", "x"),
        ("Nguy\u1ec5n\x00 An", "Nguy\u1ec5n An"),
        ("e\x00\u0301", "e\u0301"),
    ],
    ids=ascii,
)
def test_stripping_removes_only_the_unstorable_characters(value, expected):
    assert strip_unstorable_text(value) == expected


def test_the_edges_of_the_surrogate_range_are_exact():
    assert has_unstorable_text("\ud7ff") is False
    assert has_unstorable_text("\ud800") is True
    assert has_unstorable_text("\udfff") is True
    assert has_unstorable_text("\ue000") is False
    assert has_unstorable_text("\U00010000") is False
    assert has_unstorable_text("\U0010ffff") is False
    assert has_unstorable_text("\x01") is False


def test_random_text_agrees_with_a_character_by_character_reference():
    rng = random.Random(7)
    alphabet = [
        "a",
        "\x00",
        "\ud800",
        "\udfff",
        "\u1ec5",
        "e\u0301",
        "\U0001f600",
        "\u05e9",
        " ",
        "\n",
    ]
    for _ in range(500):
        value = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12)))
        reference = "".join(c for c in value if c != "\x00" and not 0xD800 <= ord(c) <= 0xDFFF)
        assert strip_unstorable_text(value) == reference
        assert has_unstorable_text(value) is (reference != value)
        assert strip_unstorable_text(strip_unstorable_text(value)) == reference


# --- the request schemas -----------------------------------------------------------------------


@pytest.mark.parametrize("value", UNSTORABLE_TEXT, ids=ascii)
def test_the_name_and_email_types_refuse_unstorable_text(value):
    with pytest.raises(ValidationError):
        TypeAdapter(FullName).validate_python("A" + value + "B")
    with pytest.raises(ValidationError):
        TypeAdapter(Email).validate_python("a" + value + "b@example.com")
    with pytest.raises(ValidationError):
        TypeAdapter(Email).validate_python("ab@example.com" + value)


@pytest.mark.parametrize(
    "value", [v for v in VALID_TEXT if v.strip() and "\n" not in v and "\r" not in v], ids=ascii
)
def test_the_name_type_still_accepts_every_kind_of_valid_text(value):
    assert TypeAdapter(FullName).validate_python(value) == value.strip()


def test_the_name_limits_and_strictness_are_unchanged():
    adapter = TypeAdapter(FullName)
    assert adapter.validate_python("\U0001f600" * FULL_NAME_MAX_LENGTH)
    for bad in ("\U0001f600" * (FULL_NAME_MAX_LENGTH + 1), "", "   ", 5, None, b"x"):
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)
    assert adapter.validate_python("  padded  ") == "padded"


def test_the_email_limits_and_normalisation_are_unchanged():
    adapter = TypeAdapter(Email)
    assert adapter.validate_python("  Mixed.Case@Example.COM ") == "mixed.case@example.com"
    assert adapter.validate_python("\u00fcn\u00ef@example.com") == "\u00fcn\u00ef@example.com"
    for bad in ("no-at", "a@b", "a b@c.d", "", 5, None):
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)


@pytest.mark.parametrize("model", [RegisterRequest, LoginRequest])
def test_unknown_fields_are_still_refused_and_aliases_still_work(model):
    base = {"email": "a@example.com", "password": "correct horse battery"}
    if model is RegisterRequest:
        base["fullName"] = "A"
        base["acceptedPolicyVersion"] = "2026-12-16"
    assert model.model_validate(base).email == "a@example.com"
    with pytest.raises(ValidationError):
        model.model_validate({**base, "role": "ADMIN"})
    for field in ("email", "fullName"):
        if field in base:
            with pytest.raises(ValidationError) as error:
                model.model_validate({**base, field: base[field][:1] + "\x00" + base[field][1:]})
            assert [e["loc"] for e in error.value.errors()] == [(field,)]


# --- registration, login and create-admin ----------------------------------------------------


@pytest.fixture
def api(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    settings = make_settings(identity_database, auth_trusted_origins=ORIGIN)
    with TestClient(
        create_app(settings, clock=lambda: NOW), raise_server_exceptions=False
    ) as client:
        yield client, identity_database


def counts(database):
    return {
        table: sql(database, f"SELECT count(*) AS n FROM commerce_identity.{table}")[0]["n"]
        for table in ("users", "refresh_sessions", "user_identities")
    }


def assert_validation_error(response, field):
    assert response.status_code == 400, response.text
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert set(body) == {"code", "message", "requestId", "details"}
    assert [f["field"] for f in body["details"]["fields"]] == [f"body.{field}"]
    assert "\x00" not in response.text and "ud800" not in response.text.lower()


def raw_json(email="user@example.com", full_name="An", password="correct horse battery"):
    """A request body with the given JSON-escaped values, so lone surrogates can be written."""
    return (
        f'{{"email":"{email}","fullName":"{full_name}","password":"{password}",'
        '"acceptedPolicyVersion":"2026-12-16"}'
    )


ESCAPED_BAD = ["a\\u0000b", "\\u0000", "ab\\u0000", "a\\ud800b", "\\udfff", "x\\udc00"]


@pytest.mark.integration
@pytest.mark.parametrize("bad", ESCAPED_BAD)
def test_registration_refuses_unstorable_text_in_each_field_and_writes_nothing(api, bad):
    client, database = api
    for body, field in (
        (raw_json(email=f"{bad}@example.com"), "email"),
        (raw_json(email=f"user@example.com{bad}"), "email"),
        (raw_json(full_name=f"Nguy\u1ec5n {bad}"), "fullName"),
        (raw_json(full_name=bad), "fullName"),
    ):
        assert_validation_error(client.post(REGISTER, content=body, headers=JSON), field)
    assert counts(database) == {"users": 0, "refresh_sessions": 0, "user_identities": 0}


@pytest.mark.integration
def test_registration_stores_valid_unicode_exactly(api):
    client, database = api
    name = "Nguy\u1ec5n V\u0103n An \U0001f600 e\u0301 \u05e9\u05dc\u05d5\u05dd"
    response = client.post(
        REGISTER, json=register_body(email="\u00fcn\u00ef@example.com", fullName=name)
    )
    assert response.status_code == 201, response.text
    assert response.json()["fullName"] == name
    row = sql(database, "SELECT email, full_name FROM commerce_identity.users")[0]
    assert (row["email"], row["full_name"]) == ("\u00fcn\u00ef@example.com", name)


@pytest.mark.integration
@pytest.mark.parametrize("bad", ESCAPED_BAD)
def test_login_with_unstorable_text_is_refused_before_any_work(api, monkeypatch, bad):
    client, database = api
    insert_user(database)
    calls = []
    for name in ("verify_password", "verify_against_dummy", "hash_password"):
        original = getattr(auth_service, name)

        async def counted(*args, _o=original, _n=name, **kwargs):
            calls.append(_n)
            return await _o(*args, **kwargs)

        monkeypatch.setattr(auth_service, name, counted)
    for email in (f"{bad}@example.com", f"user@example.com{bad}"):
        body = f'{{"email":"{email}","password":"{PASSWORD}"}}'
        response = client.post(LOGIN, content=body, headers=JSON)
        assert_validation_error(response, "email")
    assert calls == []
    assert counts(database)["refresh_sessions"] == 0


@pytest.mark.integration
def test_a_password_with_a_null_byte_is_still_accepted_as_before(api):
    client, _ = api
    secret = "correct\x00horse-battery"
    assert client.post(REGISTER, json=register_body(password=secret)).status_code == 201
    login = client.post(LOGIN, json={"email": "user@example.com", "password": secret})
    assert login.status_code == 200


@pytest.mark.integration
@pytest.mark.parametrize(
    "email,name",
    [
        ("a\x00b@example.com", "Admin"),
        ("admin@example.com\x00", "Admin"),
        ("admin@example.com", "Ad\x00min"),
        ("admin@example.com", "\x00"),
        ("admin@example.com", "Ad\ud800min"),
        ("ad\ud800min@example.com", "Admin"),
    ],
    ids=ascii,
)
def test_create_admin_refuses_unstorable_text_without_a_stack_trace(api, email, name):
    _, database = api
    settings = make_settings(database)
    code, out, err = invoke(settings, email=email, name=name)
    assert code == 1
    assert out == ""
    assert err.startswith("The ") and "Traceback" not in err and "\x00" not in err
    assert counts(database) == {"users": 0, "refresh_sessions": 0, "user_identities": 0}
    ok, out, err = invoke(settings, email="admin@example.com", name="Qu\u1ea3n Tr\u1ecb \U0001f600")
    assert ok == 0, err


# --- Google ---------------------------------------------------------------------------------------


def stored_names(env):
    return [row["full_name"] for row in users(env)]


@pytest.mark.integration
@pytest.mark.parametrize(
    "claim,expected",
    [
        ("a\x00b", "ab"),
        ("\x00Nguy\u1ec5n\x00", "Nguy\u1ec5n"),
        ("\x00", "new.person"),  # nothing left: the part of the email before "@"
        ("\ud800", "new.person"),
        ("\x00\ud800\x00", "new.person"),
        ("   \x00   ", "new.person"),
        ("a\x00" * 100, "a" * 100),  # cleaned first, then cut to 150
        ("a\x00" * 200, "a" * 150),
        ("\U0001f600\x00" * 151, "\U0001f600" * 150),
        ("Nguy\u1ec5n \U0001f600 e\u0301", "Nguy\u1ec5n \U0001f600 e\u0301"),
        ("  padded\x00  ", "padded"),
    ],
    ids=ascii,
)
def test_an_unstorable_google_name_is_cleaned_and_the_sign_in_goes_on(google, claim, expected):
    response = run_flow(google, name=claim)
    assert popup_message(response)["status"] == "success"
    assert stored_names(google) == [expected]
    assert "refreshToken" in cookie_headers(response)
    assert len(identities_rows(google)) == 1


@pytest.mark.integration
def test_the_email_fallback_for_the_name_keeps_the_capitals_of_the_google_email(google):
    response = run_flow(google, name="\x00", email="Mixed.CASE@example.com")
    assert popup_message(response)["status"] == "success"
    assert stored_names(google) == ["Mixed.CASE"]


BAD_VALUES = ["a\x00b", "\x00", "ab\x00", "\ud800", "a\udfffb"]


@pytest.mark.integration
@pytest.mark.parametrize("bad", BAD_VALUES, ids=ascii)
@pytest.mark.parametrize("claim", ["email", "sub"])
@pytest.mark.parametrize("display", ["popup", "redirect"])
def test_an_unstorable_google_email_or_sub_is_a_plain_failure_and_writes_nothing(
    google, claim, bad, display
):
    value = f"{bad}@example.com" if claim == "email" else f"google-{bad}"
    response = run_flow(google, display=display, **{claim: value})
    if display == "popup":
        assert popup_error(response) == "GOOGLE_AUTH_FAILED"
        assert "\x00" not in response.text
    else:
        assert response.status_code == 302
        assert response.headers["location"] == "/login?google=error&code=GOOGLE_AUTH_FAILED"
    assert "refreshToken" not in cookie_headers(response)
    assert set(cookie_headers(response)) == {"googleOAuth", "googleLinkTicket"}
    assert users(google) == [] and identities_rows(google) == [] and sessions(google) == []


@pytest.mark.integration
@pytest.mark.parametrize("claim", ["email", "sub"])
def test_an_unstorable_value_cannot_reach_an_existing_account_either(google, claim):
    _, access = password_login(google, email="user@example.com")
    before = (users(google), identities_rows(google), len(sessions(google)))
    value = "user@example.com\x00" if claim == "email" else "sub\x00"
    # sign-in with an existing account's address, then a link, both with the bad value
    assert popup_error(run_flow(google, **{claim: value})) == "GOOGLE_AUTH_FAILED"
    params, cookie, ticket = link_flow(google, access)
    code = google.fake.issue(params, **{"email": "user@example.com", "sub": "s1", claim: value})
    response = hit(google, cookie=cookie, ticket=ticket, state=params["state"], code=code)
    assert popup_error(response) == "GOOGLE_AUTH_FAILED"
    after = (users(google), identities_rows(google), len(sessions(google)))
    assert after[0] == before[0] and after[1] == before[1]
    assert after[2] == before[2]


@pytest.mark.integration
def test_a_clean_google_account_still_signs_in_and_links_as_before(google):
    assert popup_message(run_flow(google))["status"] == "success"
    assert stored_names(google) == ["Google Person"]
    _, access = password_login(google, email="user@example.com")
    params, cookie, ticket = link_flow(google, access)
    code = google.fake.issue(params, sub="other-sub", email="user@example.com")
    response = hit(google, cookie=cookie, ticket=ticket, state=params["state"], code=code)
    assert popup_message(response)["status"] == "success"
    assert len(identities_rows(google)) == 2


def test_every_pairing_of_valid_and_unstorable_text_is_classified_consistently():
    for good, bad in itertools.product(VALID_TEXT[:6], UNSTORABLE_TEXT[:6]):
        assert has_unstorable_text(good + bad) and has_unstorable_text(bad + good)
        assert strip_unstorable_text(good + bad) == good + strip_unstorable_text(bad)
        assert strip_unstorable_text(bad + good) == strip_unstorable_text(bad) + good
