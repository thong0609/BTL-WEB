"""Rate limiting for the credential-guessing endpoints (BE-4, phase 1).

Scope: ``POST /auth/login``, ``POST /auth/register``, ``POST /auth/password/forgot`` and
``POST /auth/google/link/begin``.
Never applied to ``GET /users/me``: four other services call it on every request.

Design choices (docs: TaskD, decisions D.1-D.10):

* The counter is a fixed window per key. A request first *reserves* a slot (``acquire``), which
  is atomic with the check, so N+K concurrent requests let exactly N through even though each
  one then spends time hashing a password. Once the outcome is known, an attempt that must not
  count is given back (``release``), and a success clears the key (``reset``).
* Keys are never an IP address. Login and register use the SHA-256 of the normalized email, so
  the counter is shared by every spelling of one address and holds no readable email. Link-begin
  uses the user id from the access token. A login from a browser that signed in to the account
  before is counted under its device id instead (``login_devices``), so wrong passwords sent by
  someone else cannot keep the owner out.
* The counter lives in this process. ``RateLimitStore`` is the seam for a shared store later;
  its methods are ``async`` so a database implementation fits without changing callers.
* Memory is bounded per rule by ``max_keys``. A full rule bucket first drops expired entries,
  then the entry updated longest ago, without touching any other rule. Making room is O(1):
  expired entries are found through lists kept in expiry order, never by scanning the store.
  Limit of this choice: an attacker who sends more than ``max_keys`` different keys for the
  same rule inside one window can still push another key's counter out of that rule.
"""

import hashlib
import math
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from fastapi import FastAPI, Request
from starlette.responses import JSONResponse

from commerce_backend_common.errors import ServiceError, error_response
from commerce_identity.emails import normalize_email
from commerce_identity.login_devices import LoginDevices, build_login_devices
from commerce_identity.settings import Settings

RATE_LIMITED_CODE = "RATE_LIMITED"
RATE_LIMITED_MESSAGE = "Too many requests"


class RateLimitedError(ServiceError):
    """429. A subclass so its handler (which adds ``Retry-After``) applies to nothing else."""

    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = max(1, retry_after_seconds)
        super().__init__(
            429,
            RATE_LIMITED_CODE,
            RATE_LIMITED_MESSAGE,
            details={"retryAfterSeconds": self.retry_after_seconds},
        )


@dataclass(frozen=True)
class RateRule:
    name: str
    limit: int
    window_seconds: int


@dataclass(frozen=True)
class Reservation:
    bucket: str
    window_started_at: datetime
    rule_name: str = ""


class RateLimitStore(Protocol):
    async def acquire(self, rule: RateRule, key: str) -> Reservation:
        """Count one attempt, or raise ``RateLimitedError`` when the key is at its limit."""
        ...

    async def release(self, reservation: Reservation) -> None:
        """Give back an attempt that must not count."""
        ...

    async def reset(self, rule: RateRule, key: str) -> None:
        """Forget the key (a successful sign-in)."""
        ...


@dataclass
class _Entry:
    count: int
    started_at: datetime
    expires_at: datetime
    window_seconds: int


@dataclass
class _RuleEntries:
    max_keys: int
    entries: OrderedDict[str, _Entry] = field(default_factory=OrderedDict)
    by_window: dict[int, OrderedDict[str, None]] = field(default_factory=dict)


class InMemoryRateLimitStore:
    """Per-process store. No ``await`` inside any method, so each call is atomic.

    Each ``rule.name`` keeps its own ``_RuleEntries`` with an independent ``max_keys`` cap,
    so filling one rule (e.g. ``forgot-password``) can never evict keys from another rule
    (e.g. ``login``).

    Every operation is O(1), including making room when a rule's bucket is full:

    * ``entries`` is ordered by last update; its first item is the one to evict last-resort.
    * ``by_window`` keeps, for each window length, the buckets in the order their windows
      were opened. Within one window length that is also the order they expire, so the
      front of each list is the next one to expire. There is one list per distinct window
      length (usually one per rule), so looking for an expired entry never scans.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], datetime],
        max_keys: int,
        max_keys_by_rule: Mapping[str, int] | None = None,
    ) -> None:
        if max_keys < 1:
            raise ValueError("max_keys must be at least 1")
        custom_caps = dict(max_keys_by_rule) if max_keys_by_rule else {}
        for cap in custom_caps.values():
            if cap < 1:
                raise ValueError("max_keys must be at least 1")
        self._clock = clock
        self._max_keys = max_keys
        self._max_keys_by_rule = custom_caps
        self._rules: dict[str, _RuleEntries] = {}
        # Number of entries looked at while making room. Tests assert it stays proportional
        # to the number of new keys, which a scan of the whole store would break.
        self.visited = 0

    def __len__(self) -> int:
        return sum(len(rule_store.entries) for rule_store in self._rules.values())

    def _rule_store(self, rule_name: str) -> _RuleEntries:
        rule_store = self._rules.get(rule_name)
        if rule_store is None:
            cap = self._max_keys_by_rule.get(rule_name, self._max_keys)
            rule_store = _RuleEntries(max_keys=cap)
            self._rules[rule_name] = rule_store
        return rule_store

    async def acquire(self, rule: RateRule, key: str) -> Reservation:
        now = self._clock()
        bucket = f"{rule.name}:{key}"
        rule_store = self._rule_store(rule.name)
        entry = rule_store.entries.get(bucket)
        if entry is not None and now >= entry.expires_at:
            self._remove(rule_store, bucket)
            entry = None
        if entry is None:
            if len(rule_store.entries) >= rule_store.max_keys:
                self._make_room(rule_store, now)
            entry = _Entry(
                count=0,
                started_at=now,
                expires_at=now + timedelta(seconds=rule.window_seconds),
                window_seconds=rule.window_seconds,
            )
            rule_store.entries[bucket] = entry
            rule_store.by_window.setdefault(rule.window_seconds, OrderedDict())[bucket] = None
        elif entry.count >= rule.limit:
            # A refused request does not extend the window, so the wait is exact.
            remaining = (entry.expires_at - now).total_seconds()
            raise RateLimitedError(math.ceil(remaining))
        entry.count += 1
        rule_store.entries.move_to_end(bucket)
        return Reservation(bucket=bucket, window_started_at=entry.started_at, rule_name=rule.name)

    async def release(self, reservation: Reservation) -> None:
        rule_name = reservation.rule_name or reservation.bucket.split(":", 1)[0]
        rule_store = self._rules.get(rule_name)
        if rule_store is None:
            return
        entry = rule_store.entries.get(reservation.bucket)
        # Only the window the attempt was counted in: a newer window is not touched.
        if entry is None or entry.started_at != reservation.window_started_at:
            return
        entry.count -= 1
        if entry.count <= 0:
            self._remove(rule_store, reservation.bucket)

    async def reset(self, rule: RateRule, key: str) -> None:
        rule_store = self._rules.get(rule.name)
        if rule_store is None:
            return
        bucket = f"{rule.name}:{key}"
        if bucket in rule_store.entries:
            self._remove(rule_store, bucket)

    def _remove(self, rule_store: _RuleEntries, bucket: str) -> None:
        entry = rule_store.entries.pop(bucket)
        del rule_store.by_window[entry.window_seconds][bucket]

    def _make_room(self, rule_store: _RuleEntries, now: datetime) -> None:
        """Drop expired entries first, then the entry updated longest ago, for one rule only."""
        while len(rule_store.entries) >= rule_store.max_keys:
            expired = None
            for order in rule_store.by_window.values():
                self.visited += 1
                if order:
                    front = next(iter(order))
                    if rule_store.entries[front].expires_at <= now:
                        expired = front
                        break
            if expired is None:
                self.visited += 1
                expired = next(iter(rule_store.entries))
            self._remove(rule_store, expired)


@dataclass(frozen=True)
class RateLimits:
    store: RateLimitStore
    login: RateRule
    # Same limit as ``login``, counted per known browser rather than per email.
    login_device: RateRule
    devices: LoginDevices
    register: RateRule
    link_begin: RateRule
    # Per email, every request counts: caps the emails one address can be sent.
    forgot_password: RateRule


def build_rate_limits(settings: Settings, clock: Callable[[], datetime]) -> RateLimits:
    return RateLimits(
        store=InMemoryRateLimitStore(clock=clock, max_keys=settings.rate_limit_max_keys),
        login=RateRule(
            "login", settings.rate_limit_login_attempts, settings.rate_limit_login_window_seconds
        ),
        login_device=RateRule(
            "login-device",
            settings.rate_limit_login_attempts,
            settings.rate_limit_login_window_seconds,
        ),
        devices=build_login_devices(settings, clock),
        register=RateRule(
            "register",
            settings.rate_limit_register_attempts,
            settings.rate_limit_register_window_seconds,
        ),
        link_begin=RateRule(
            "link-begin",
            settings.rate_limit_link_begin_attempts,
            settings.rate_limit_link_begin_window_seconds,
        ),
        forgot_password=RateRule(
            "forgot-password",
            settings.rate_limit_forgot_attempts,
            settings.rate_limit_forgot_window_seconds,
        ),
    )


def email_key(email: str) -> str:
    """SHA-256 of the normalized email: one counter per address, nothing readable stored."""
    return hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()


def user_key(user_id: UUID | str) -> str:
    return str(user_id)


@asynccontextmanager
async def rate_limited(
    store: RateLimitStore,
    rule: RateRule,
    key: str,
    *,
    counts: Callable[[ServiceError], bool],
    reset_on_success: bool,
) -> AsyncIterator[None]:
    """Reserve an attempt before the guarded work runs and settle it afterwards.

    Raises ``RateLimitedError`` before the body runs (so before any password is hashed).
    A ``ServiceError`` for which ``counts`` is false gives the attempt back. Any other
    exception, including a cancelled request, leaves it counted: the work may already have
    been done, and not counting would let a caller dodge the limit by dropping the connection.
    """
    reservation = await store.acquire(rule, key)
    try:
        yield
    except ServiceError as exc:
        if not counts(exc):
            await store.release(reservation)
        raise
    else:
        if reset_on_success:
            await store.reset(rule, key)


def counts_always(_exc: ServiceError) -> bool:
    return True


def counts_invalid_credentials(exc: ServiceError) -> bool:
    """Login: only a wrong email or password counts. A disabled account (403) does not."""
    return exc.status == 401 and exc.code == "AUTH_INVALID"


def counts_reauth_failed(exc: ServiceError) -> bool:
    """Link-begin: only a wrong password counts. A bad token or disabled account does not."""
    return exc.status == 403 and exc.code == "REAUTH_FAILED"


def register_rate_limit_handler(app: FastAPI) -> None:
    """Handler for ``RateLimitedError`` only, added after ``build_app``.

    Starlette picks the handler by walking the exception's MRO, so the subclass handler wins
    for 429 and every other ``ServiceError`` keeps the shared handler unchanged.
    """

    async def rate_limited_error(request: Request, exc: RateLimitedError) -> JSONResponse:
        return error_response(
            request.state.request_id,
            429,
            exc.code,
            exc.public_message,
            details=exc.details,
            headers={"Retry-After": str(exc.retry_after_seconds), "Cache-Control": "no-store"},
        )

    app.add_exception_handler(RateLimitedError, rate_limited_error)  # type: ignore[arg-type]
