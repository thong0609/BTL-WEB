import random

import pytest
from pydantic import ValidationError

from commerce_identity.emails import MAX_EMAIL_LENGTH, normalize_email
from commerce_identity.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MarkVerifiedRequest,
    RegisterRequest,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("user@example.com", "user@example.com"),
        ("User@Example.COM", "user@example.com"),
        ("  user@example.com", "user@example.com"),
        ("user@example.com  ", "user@example.com"),
        ("\tuser@example.com\n", "user@example.com"),
        ("  MiXeD@Example.Com \n", "mixed@example.com"),
    ],
)
def test_trims_and_lowercases(raw: str, expected: str) -> None:
    assert normalize_email(raw) == expected


def test_is_idempotent() -> None:
    once = normalize_email("  User@Example.COM ")
    assert normalize_email(once) == once


def test_inner_whitespace_is_kept() -> None:
    assert normalize_email("a b@example.com") == "a b@example.com"


def test_non_ascii_is_lowercased() -> None:
    assert normalize_email("ÀNH@Example.com") == "ành@example.com"


def test_uses_lowercase_not_casefold() -> None:
    # casefold would turn "ß" into "ss" and make different addresses collide.
    assert normalize_email("Straße@Example.com") == "straße@example.com"


@pytest.mark.parametrize("raw", ["", " ", "\t\n  "])
def test_rejects_empty(raw: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        normalize_email(raw)


def _email_of_length(length: int) -> str:
    domain = "@example.com"
    return "a" * (length - len(domain)) + domain


def test_accepts_exactly_max_length() -> None:
    value = _email_of_length(MAX_EMAIL_LENGTH)
    assert len(value) == 254
    assert normalize_email(value) == value


def test_rejects_one_over_max_length() -> None:
    with pytest.raises(ValueError, match="too long"):
        normalize_email(_email_of_length(MAX_EMAIL_LENGTH + 1))


def test_padding_does_not_count_toward_length() -> None:
    value = _email_of_length(MAX_EMAIL_LENGTH)
    assert normalize_email("  " + value + "  ") == value


def test_length_is_checked_after_lowercasing() -> None:
    # "İ" lowercases to two characters, so the length grows past the limit.
    value = "İ" * 127 + "@example.com"
    assert len(value) < MAX_EMAIL_LENGTH
    with pytest.raises(ValueError, match="too long"):
        normalize_email(value)


INVALID_EMAILS = [
    "x,victim@mailbox.io",
    "<victim@example.com>",
    "x<v@e.com>",
    "a(b)@example.com",
    "a;b@example.com",
    '"a"@example.com',
    "a@b@c.com",
    "a:b@example.com",
    "a\\b@example.com",
    "a[b]@example.com",
    "a]b@example.com",
    "Alice <alice@example.com>",
    "a b@example.com",
    "a\tb@example.com",
    "a\nb@example.com",
    "a\x0bb@example.com",
    ".a@example.com",
    "a..b@example.com",
    "user@example..com",
    "user@.example.com",
    "user@example.com.",
    "user@localhost",
    '"\u00fcn\u00ef"@example.com',
    "\u00fcn\u00ef\\b@example.com",
    "\u00fcn\u00ef\u200b@example.com",
    "\u00fcn\u00ef@example..com",
]

VALID_EMAILS = [
    ("user+tag@example.com", "user+tag@example.com"),
    ("first.last@sub.domain.co", "first.last@sub.domain.co"),
    ("u_1-2@example.io", "u_1-2@example.io"),
    ("  User+Tag@Example.COM ", "user+tag@example.com"),
    ("\u00fcn\u00ef@example.com", "\u00fcn\u00ef@example.com"),
]


@pytest.mark.parametrize("bad_email", INVALID_EMAILS)
def test_schemas_reject_header_injection_and_malformed_emails(bad_email: str) -> None:
    payloads = [
        lambda: RegisterRequest(
            email=bad_email,
            fullName="An",
            password="correct horse battery",
            acceptedPolicyVersion="2026-12-16",
        ),
        lambda: LoginRequest(email=bad_email, password="correct horse battery"),
        lambda: ForgotPasswordRequest(email=bad_email),
        lambda: MarkVerifiedRequest(email=bad_email),
    ]
    for build in payloads:
        with pytest.raises(ValidationError) as exc_info:
            build()
        text = str(exc_info.value)
        assert "HeaderParseError" not in text
        assert "HeaderDefect" not in text
        assert "addr_spec" not in text


@pytest.mark.parametrize(("raw", "expected"), VALID_EMAILS)
def test_schemas_accept_common_valid_emails(raw: str, expected: str) -> None:
    req = RegisterRequest(
        email=raw,
        fullName="An",
        password="correct horse battery",
        acceptedPolicyVersion="2026-12-16",
    )
    assert req.email == expected
    assert LoginRequest(email=raw, password="x").email == expected
    assert ForgotPasswordRequest(email=raw).email == expected
    assert MarkVerifiedRequest(email=raw).email == expected


def test_seeded_random_forbidden_char_mutations_are_rejected() -> None:
    rng = random.Random(20261217)
    forbidden = list(',;:<>()"\\[] \t\n\x0b\x7f')
    for _ in range(20):
        local = "".join(rng.choices("abcdefghijklmnopqrstuvwxyz0123456789._+-", k=8))
        # Ensure valid dot placement for baseline.
        local = f"u{local.strip('.').replace('..', 'a')}1"
        base = f"{local}@sub.example.com"
        assert LoginRequest(email=base, password="x").email == base
        ch = rng.choice(forbidden)
        pos = rng.randrange(1, len(base) - 1)
        mutated = base[:pos] + ch + base[pos:]
        with pytest.raises(ValidationError):
            LoginRequest(email=mutated, password="x")
