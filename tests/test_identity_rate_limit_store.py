"""Rate limit store, keys and settings (BE-4). No database, no randomness, fake clock only."""

import asyncio
import hashlib
import random
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from commerce_identity.rate_limit import (
    InMemoryRateLimitStore,
    RateLimitedError,
    RateRule,
    email_key,
    user_key,
)
from commerce_identity.settings import Settings

START = datetime(2026, 12, 11, 9, 0, 0, tzinfo=UTC)
RULE = RateRule("login", limit=3, window_seconds=60)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


def make_store(max_keys: int = 100) -> tuple[InMemoryRateLimitStore, Clock]:
    clock = Clock()
    return InMemoryRateLimitStore(clock=clock, max_keys=max_keys), clock


def run(coroutine):
    return asyncio.run(coroutine)


def acquire_error(store, rule, key) -> RateLimitedError:
    with pytest.raises(RateLimitedError) as caught:
        run(store.acquire(rule, key))
    return caught.value


def test_limit_n_passes_and_n_plus_one_is_refused() -> None:
    store, _clock = make_store()
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "k"))
    error = acquire_error(store, RULE, "k")
    assert error.status == 429
    assert error.code == "RATE_LIMITED"
    assert error.public_message == "Too many requests"
    assert error.details == {"retryAfterSeconds": 60}


def test_retry_after_counts_down_and_rounds_up() -> None:
    store, clock = make_store()
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "k"))
    clock.advance(seconds=10)
    assert acquire_error(store, RULE, "k").retry_after_seconds == 50
    clock.advance(seconds=39, milliseconds=1)  # 10.999 s left
    assert acquire_error(store, RULE, "k").retry_after_seconds == 11
    clock.advance(seconds=10, milliseconds=900)  # 0.099 s left: never 0
    assert acquire_error(store, RULE, "k").retry_after_seconds == 1


def test_allowed_again_exactly_when_the_window_ends() -> None:
    store, clock = make_store()
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "k"))
    clock.advance(seconds=59, milliseconds=999)
    acquire_error(store, RULE, "k")
    clock.advance(milliseconds=1)
    run(store.acquire(RULE, "k"))


def test_refused_requests_do_not_extend_the_window() -> None:
    store, clock = make_store()
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "k"))
    for _ in range(5):
        clock.advance(seconds=10)
        with pytest.raises(RateLimitedError):
            run(store.acquire(RULE, "k"))
        if clock.now >= START + timedelta(seconds=60):
            break
    clock.now = START + timedelta(seconds=60)
    run(store.acquire(RULE, "k"))


def test_release_gives_an_attempt_back() -> None:
    store, _clock = make_store()
    reservations = [run(store.acquire(RULE, "k")) for _ in range(RULE.limit)]
    run(store.release(reservations[0]))
    run(store.acquire(RULE, "k"))
    acquire_error(store, RULE, "k")


def test_release_of_an_old_window_does_not_touch_the_new_one() -> None:
    store, clock = make_store()
    old = run(store.acquire(RULE, "k"))
    clock.advance(seconds=61)
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "k"))
    run(store.release(old))
    acquire_error(store, RULE, "k")


def test_release_after_reset_is_harmless() -> None:
    store, _clock = make_store()
    reservation = run(store.acquire(RULE, "k"))
    run(store.reset(RULE, "k"))
    run(store.release(reservation))
    assert len(store) == 0


def test_reset_clears_one_key_only() -> None:
    store, _clock = make_store()
    for key in ("a", "b"):
        for _ in range(RULE.limit):
            run(store.acquire(RULE, key))
    run(store.reset(RULE, "a"))
    run(store.acquire(RULE, "a"))
    acquire_error(store, RULE, "b")


def test_rules_and_keys_have_separate_counters() -> None:
    store, _clock = make_store()
    other = RateRule("register", limit=3, window_seconds=60)
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "k"))
    run(store.acquire(other, "k"))
    run(store.acquire(RULE, "someone-else"))
    acquire_error(store, RULE, "k")


def test_memory_is_bounded_by_max_keys() -> None:
    store, _clock = make_store(max_keys=50)
    for index in range(500):
        run(store.acquire(RULE, f"key-{index}"))
        assert len(store) <= 50
    assert len(store) == 50


def test_full_store_drops_expired_entries_before_live_ones() -> None:
    store, clock = make_store(max_keys=3)
    run(store.acquire(RULE, "old-1"))
    run(store.acquire(RULE, "old-2"))
    clock.advance(seconds=61)
    run(store.acquire(RULE, "live"))
    for _ in range(RULE.limit - 1):
        run(store.acquire(RULE, "live"))
    run(store.acquire(RULE, "new"))  # store is full: only the two expired entries may go
    acquire_error(store, RULE, "live")


def test_full_store_prefers_an_expired_entry_even_if_a_live_one_is_older() -> None:
    store, clock = make_store(max_keys=2)
    long_rule = RateRule("long", limit=3, window_seconds=1000)
    short_rule = RateRule("short", limit=3, window_seconds=10)
    for _ in range(long_rule.limit):
        run(store.acquire(long_rule, "live"))  # updated first, still inside its window
    run(store.acquire(short_rule, "stale"))  # updated later, but expires first
    clock.advance(seconds=11)
    run(store.acquire(short_rule, "new"))  # full: the expired entry must go, not "live"
    acquire_error(store, long_rule, "live")


def test_full_rule_prefers_an_expired_entry_even_if_a_live_one_is_older() -> None:
    store, clock = make_store(max_keys=2)
    long_window = RateRule("login", limit=3, window_seconds=1000)
    short_window = RateRule("login", limit=3, window_seconds=10)
    for _ in range(long_window.limit):
        run(store.acquire(long_window, "live"))  # updated first, still inside its window
    run(store.acquire(short_window, "stale"))  # updated later, but expires first
    clock.advance(seconds=11)
    run(store.acquire(short_window, "new"))  # rule full: expired "stale" must go, not "live"
    acquire_error(store, long_window, "live")


def test_full_store_then_drops_the_entry_updated_longest_ago() -> None:
    store, _clock = make_store(max_keys=3)
    for key in ("first", "second", "third"):
        for _ in range(RULE.limit):
            run(store.acquire(RULE, key))
    # "first" is touched again (refused requests do not touch it, a release does not either),
    # so it is made the most recently updated one with a reset-free fresh window below.
    run(store.reset(RULE, "first"))
    run(store.acquire(RULE, "first"))
    run(store.acquire(RULE, "fourth"))  # evicts "second", the oldest update
    acquire_error(store, RULE, "third")  # still counted
    for _ in range(RULE.limit):
        run(store.acquire(RULE, "second"))  # forgotten: a fresh window


def test_making_room_visits_a_constant_number_of_entries_per_new_key() -> None:
    """Deterministic cost check: counts entries looked at, never measures time."""
    max_keys, new_keys = 2000, 1000
    store, clock = make_store(max_keys=max_keys)
    for index in range(max_keys):
        run(store.acquire(RULE, f"fill-{index}"))
    assert store.visited == 0  # filling a store that is not full looks at nothing
    # Every entry is alive, so each new key evicts the entry updated longest ago.
    for index in range(new_keys):
        run(store.acquire(RULE, f"live-{index}"))
    assert store.visited <= 4 * new_keys
    # Every entry is now expired: each new key drops one expired entry.
    clock.advance(seconds=RULE.window_seconds + 1)
    before = store.visited
    for index in range(new_keys):
        run(store.acquire(RULE, f"fresh-{index}"))
    assert store.visited - before <= 4 * new_keys
    assert len(store) == max_keys


def test_internal_lists_stay_consistent_with_the_entries() -> None:
    """Seeded random operations across 20 runs: no leaked bookkeeping, expiry order kept."""
    rules = [
        RateRule("a", limit=2, window_seconds=30),
        RateRule("b", limit=3, window_seconds=60),
        RateRule("c", limit=1, window_seconds=30),
    ]

    async def exercise_seed(run_index: int) -> None:
        generator = random.Random(20261211 + run_index)
        store, clock = make_store(max_keys=20)
        reservations = []
        for _ in range(1000):
            action = generator.choice(["acquire", "acquire", "acquire", "release", "reset", "tick"])
            rule = generator.choice(rules)
            key = f"key-{generator.randrange(40)}"
            if action == "acquire":
                try:
                    reservations.append(await store.acquire(rule, key))
                except RateLimitedError:
                    pass
            elif action == "release" and reservations:
                await store.release(reservations.pop(generator.randrange(len(reservations))))
            elif action == "reset":
                await store.reset(rule, key)
            else:
                clock.advance(seconds=generator.choice([1, 5, 20, 45]))
            assert len(store) <= 20 * len(rules)
            for rule_store in store._rules.values():
                assert len(rule_store.entries) <= 20
                listed = [bucket for order in rule_store.by_window.values() for bucket in order]
                assert sorted(listed) == sorted(rule_store.entries)
                for window, order in rule_store.by_window.items():
                    expiries = [rule_store.entries[bucket].expires_at for bucket in order]
                    assert expiries == sorted(expiries)
                    assert all(
                        rule_store.entries[bucket].window_seconds == window for bucket in order
                    )

    for run_index in range(20):
        run(exercise_seed(run_index))


def test_max_keys_must_be_positive() -> None:
    with pytest.raises(ValueError, match="max_keys"):
        InMemoryRateLimitStore(clock=Clock(), max_keys=0)
    with pytest.raises(ValueError, match="max_keys"):
        InMemoryRateLimitStore(clock=Clock(), max_keys=10, max_keys_by_rule={"login": 0})


def test_flooding_forgot_password_does_not_evict_other_rules() -> None:
    """SEC-2: filling forgot-password never evicts login, login-device, register, or link-begin."""
    max_keys = 500
    store, _clock = make_store(max_keys=max_keys)
    login = RateRule("login", limit=10, window_seconds=900)
    login_device = RateRule("login-device", limit=10, window_seconds=900)
    register = RateRule("register", limit=5, window_seconds=3600)
    link_begin = RateRule("link-begin", limit=5, window_seconds=900)
    forgot = RateRule("forgot-password", limit=3, window_seconds=900)

    victim_rules = [login, login_device, register, link_begin]
    for victim_rule in victim_rules:
        for _ in range(victim_rule.limit):
            run(store.acquire(victim_rule, "victim"))

    # Flood forgot-password past max_keys (750 >= 500) with distinct emails.
    for index in range(750):
        run(store.acquire(forgot, f"flood-{index}@example.com"))

    assert len(store._rules["forgot-password"].entries) == max_keys
    assert len(store) == max_keys + len(victim_rules)
    # Every victim rule counter is still intact and rejects with 429.
    for victim_rule in victim_rules:
        assert acquire_error(store, victim_rule, "victim").status == 429


def test_flooding_login_does_not_evict_forgot_password_or_register() -> None:
    """Per-rule isolation works symmetrically in the reverse direction too."""
    store, _clock = make_store(max_keys=50)
    login = RateRule("login", limit=3, window_seconds=900)
    forgot = RateRule("forgot-password", limit=2, window_seconds=900)
    register = RateRule("register", limit=2, window_seconds=3600)

    for _ in range(forgot.limit):
        run(store.acquire(forgot, "victim-forgot"))
    for _ in range(register.limit):
        run(store.acquire(register, "victim-register"))

    for index in range(150):
        run(store.acquire(login, f"attacker-{index}"))

    assert len(store._rules["login"].entries) == 50
    assert acquire_error(store, forgot, "victim-forgot").status == 429
    assert acquire_error(store, register, "victim-register").status == 429


def test_per_rule_making_room_stays_o1_under_flood() -> None:
    """O(1) eviction cost: visited stays proportional to new keys even with multiple full rules."""
    max_keys = 500
    flood_keys = 750
    store, _clock = make_store(max_keys=max_keys)
    login = RateRule("login", limit=5, window_seconds=900)
    forgot = RateRule("forgot-password", limit=3, window_seconds=900)

    for _ in range(login.limit):
        run(store.acquire(login, "victim"))

    for index in range(max_keys):
        run(store.acquire(forgot, f"init-{index}"))
    assert store.visited == 0

    for index in range(flood_keys):
        run(store.acquire(forgot, f"flood-{index}"))

    # 1 by_window check + 1 LRU pop per eviction = 2 * flood_keys.
    assert store.visited <= 2 * flood_keys
    assert len(store._rules["forgot-password"].entries) == max_keys
    assert acquire_error(store, login, "victim").status == 429


def test_email_key_is_shared_by_every_spelling_and_hides_the_email() -> None:
    key = email_key("User@Example.COM")
    assert key == email_key("  user@example.com ")
    assert key == hashlib.sha256(b"user@example.com").hexdigest()
    assert len(key) == 64
    assert "user" not in key
    assert key != email_key("other@example.com")


def test_user_key_is_the_user_id_text() -> None:
    assert (
        user_key("0b9f5a9c-4a3e-4e5e-8d2e-2d6b1e1b0001") == "0b9f5a9c-4a3e-4e5e-8d2e-2d6b1e1b0001"
    )


def test_rate_limited_error_never_reports_less_than_one_second() -> None:
    assert RateLimitedError(0).retry_after_seconds == 1
    assert RateLimitedError(-5).details == {"retryAfterSeconds": 1}
    assert RateLimitedError(7).details == {"retryAfterSeconds": 7}


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert (settings.rate_limit_login_attempts, settings.rate_limit_login_window_seconds) == (
        10,
        900,
    )
    assert (settings.rate_limit_register_attempts, settings.rate_limit_register_window_seconds) == (
        5,
        3600,
    )
    assert (
        settings.rate_limit_link_begin_attempts,
        settings.rate_limit_link_begin_window_seconds,
    ) == (5, 900)
    assert settings.rate_limit_max_keys == 100_000


FIELDS = [
    "rate_limit_login_attempts",
    "rate_limit_login_window_seconds",
    "rate_limit_register_attempts",
    "rate_limit_register_window_seconds",
    "rate_limit_link_begin_attempts",
    "rate_limit_link_begin_window_seconds",
    "rate_limit_max_keys",
]


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", [0, -1])
def test_settings_reject_zero_and_negative(field: str, value: int) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})  # type: ignore[call-arg]


def test_settings_read_the_documented_environment_names(monkeypatch: pytest.MonkeyPatch) -> None:
    for field, value in zip(FIELDS, range(2, 2 + len(FIELDS)), strict=True):
        monkeypatch.setenv(field.upper(), str(value))
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert [getattr(settings, field) for field in FIELDS] == list(range(2, 2 + len(FIELDS)))


def test_environment_zero_stops_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_LOGIN_ATTEMPTS", "0")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]
