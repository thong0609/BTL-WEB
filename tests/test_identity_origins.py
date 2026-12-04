"""Trusted-origin parsing and the origin check, without a database."""

import pytest
from pydantic import ValidationError
from starlette.requests import Request

from commerce_backend_common.errors import ServiceError
from commerce_identity.origins import (
    origin_of_url,
    parse_origin,
    parse_trusted_origins,
    require_trusted_origin,
)
from commerce_identity.settings import Settings

TRUSTED = frozenset({"http://localhost:3100", "https://shop.example.com"})


def request_with(*headers: tuple[str, str]) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [(name.lower().encode(), value.encode()) for name, value in headers],
        }
    )


def allowed(*headers: tuple[str, str], trusted=TRUSTED) -> bool:
    try:
        require_trusted_origin(request_with(*headers), trusted)
    except ServiceError as error:
        assert (error.status, error.code) == (403, "FORBIDDEN")
        return False
    return True


# --- parsing ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("http://localhost:3100", "http://localhost:3100"),
        ("HTTP://LocalHost:3100", "http://localhost:3100"),
        ("https://shop.example.com", "https://shop.example.com"),
        ("https://shop.example.com:443", "https://shop.example.com"),
        ("http://shop.example.com:80", "http://shop.example.com"),
        ("http://shop.example.com:8080", "http://shop.example.com:8080"),
        ("https://shop.example.com:80", "https://shop.example.com:80"),
        ("http://[::1]:3100", "http://[::1]:3100"),
        ("http://127.0.0.1:3100", "http://127.0.0.1:3100"),
    ],
)
def test_parse_origin_returns_the_canonical_form(value, expected):
    assert parse_origin(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "null",
        "*",
        "localhost:3100",
        "//localhost:3100",
        "ftp://localhost",
        "javascript://localhost",
        "http://",
        "http://*",
        "http://exa mple.com",
        "http://localhost:3100/",
        "http://localhost:3100/path",
        "http://localhost:3100?x=1",
        "http://localhost:3100#frag",
        "http://user@localhost:3100",
        "http://user:pw@localhost:3100",
        "http://localhost:notaport",
        "http://localhost:99999",
        "http://[::1",
        "http://[not-ip]",
        "http://-bad.example.com",
        "http://bad_host.example.com",
        " http://localhost:3100",
        "http://localhost:3100\n",
        "http://local\thost",
    ],
)
def test_parse_origin_rejects_anything_that_is_not_a_plain_origin(value):
    assert parse_origin(value) is None


def test_origin_of_url_keeps_only_the_origin_of_a_referer():
    assert origin_of_url("http://localhost:3100/account?tab=1#x") == "http://localhost:3100"
    assert origin_of_url("https://shop.example.com:443/a/b") == "https://shop.example.com"
    assert origin_of_url("http://user@localhost:3100/a") is None
    assert origin_of_url("http://user:pw@localhost:3100/a") is None
    assert origin_of_url("http://local host/") is None
    assert origin_of_url("not a url") is None
    assert origin_of_url("") is None
    assert origin_of_url("http://localhost:3100/a\x7fb") is None
    assert origin_of_url("http://localhost:3100/a\x00b") is None
    assert origin_of_url("http://localhost:3100/a b") is None
    assert origin_of_url("mailto:a@b.c") is None


def test_parse_trusted_origins_splits_trims_normalizes_and_deduplicates():
    assert parse_trusted_origins(" http://A.com , https://b.com:443,,http://a.com:80 ") == (
        "http://a.com",
        "https://b.com",
    )
    assert parse_trusted_origins("") == ()
    assert parse_trusted_origins("  , ") == ()
    assert parse_trusted_origins(["http://a.com", "http://b.com"]) == (
        "http://a.com",
        "http://b.com",
    )


@pytest.mark.parametrize("bad", ["*", "http://a.com,*", "a.com", "http://a.com/path", "null"])
def test_parse_trusted_origins_rejects_a_bad_entry(bad):
    with pytest.raises(ValueError, match="scheme://host"):
        parse_trusted_origins(bad)


# --- settings -----------------------------------------------------------------------------


def test_trusted_origins_default_to_none():
    assert Settings(_env_file=None).auth_trusted_origins == ()


def test_trusted_origins_are_read_as_a_comma_separated_variable(monkeypatch):
    monkeypatch.setenv("AUTH_TRUSTED_ORIGINS", "http://localhost:3100, https://Shop.example.com")
    assert Settings(_env_file=None).auth_trusted_origins == (
        "http://localhost:3100",
        "https://shop.example.com",
    )


def test_trusted_origins_accept_a_sequence_in_code():
    config = Settings(_env_file=None, auth_trusted_origins=["http://localhost:3100"])
    assert config.auth_trusted_origins == ("http://localhost:3100",)


def test_a_bad_trusted_origin_stops_the_service_from_starting(monkeypatch):
    monkeypatch.setenv("AUTH_TRUSTED_ORIGINS", "http://localhost:3100,*")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


# --- the check ----------------------------------------------------------------------------


def test_a_trusted_origin_header_is_accepted():
    assert allowed(("Origin", "http://localhost:3100"))
    assert allowed(("Origin", "https://shop.example.com"))
    assert allowed(("Origin", "HTTPS://SHOP.EXAMPLE.COM:443"))


@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.example",
        "http://localhost:3101",
        "https://localhost:3100",
        "http://localhost",
        "http://localhost:3100.evil.example",
        "http://evil.example/http://localhost:3100",
        "null",
        "",
        "*",
        "http://localhost:3100/",
    ],
)
def test_other_origins_are_refused(origin):
    assert not allowed(("Origin", origin))


def test_a_referer_is_used_only_when_there_is_no_origin():
    assert allowed(("Referer", "http://localhost:3100/account?x=1"))
    assert not allowed(("Referer", "http://evil.example/http://localhost:3100/"))
    assert not allowed(("Referer", "http://localhost:3101/account"))
    assert not allowed(("Referer", "garbage"))


def test_a_bad_origin_is_not_rescued_by_a_good_referer():
    assert not allowed(("Origin", "http://evil.example"), ("Referer", "http://localhost:3100/"))
    assert not allowed(("Origin", "null"), ("Referer", "http://localhost:3100/"))
    assert not allowed(("Origin", ""), ("Referer", "http://localhost:3100/"))


def test_a_good_origin_wins_over_a_bad_referer():
    assert allowed(("Origin", "http://localhost:3100"), ("Referer", "http://evil.example/"))


def test_a_request_with_neither_header_is_refused():
    assert not allowed()
    assert not allowed(("Cookie", "refreshToken=x"))


def test_repeated_headers_are_refused():
    good = ("Origin", "http://localhost:3100")
    assert not allowed(good, good)
    assert not allowed(good, ("Origin", "http://evil.example"))
    referer = ("Referer", "http://localhost:3100/")
    assert not allowed(referer, referer)


def test_nothing_is_accepted_when_no_origin_is_trusted():
    assert not allowed(("Origin", "http://localhost:3100"), trusted=frozenset())
    assert not allowed(("Referer", "http://localhost:3100/"), trusted=frozenset())
