"""The one-off ``purge-sessions`` command.

Most tests need the isolated database (``--run-postgres``): they seed ``refresh_sessions`` with
SQL, run ``purge_sessions.run`` with an injected clock and look at what is left.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_identity_admin_cli).
# ruff: noqa: F811

import asyncio
import io
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_identity_auth_api import (  # noqa: F401
    NOW,
    PASSWORD,
    identity_database,
    insert_user,
    make_settings,
    register_body,
    sql,
)

from commerce_identity import __main__ as entry
from commerce_identity import admin_cli, purge_sessions
from commerce_identity.main import create_app
from commerce_identity.settings import Settings

ORIGIN = "http://localhost:3100"
CUTOFF = NOW - timedelta(days=7)
SECOND = timedelta(seconds=1)


def purge(settings, *arguments, now: datetime = NOW):
    """Run the command. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    code = purge_sessions.run(
        ["purge-sessions", *arguments], settings=settings, clock=lambda: now, out=out, err=err
    )
    return code, out.getvalue(), err.getvalue()


def seed_family(
    database, user_id: UUID, family_expires_at: datetime, *, rows: int = 3, revoked: bool = True
) -> list[UUID]:
    """A family of ``rows`` sessions: each replaced by the next, the last one revoked or not."""
    family_id = uuid4()
    ids = [uuid4() for _ in range(rows)]
    for index, session_id in enumerate(ids):
        is_revoked = revoked or index < rows - 1
        sql(
            database,
            "INSERT INTO commerce_identity.refresh_sessions (id, user_id, family_id, token_hash,"
            " expires_at, family_expires_at, revoked_at)"
            " VALUES (:id, :user_id, :family_id, :token_hash, :expires, :family_expires, :revoked)",
            {
                "id": session_id,
                "user_id": user_id,
                "family_id": family_id,
                "token_hash": uuid4().hex + uuid4().hex,
                "expires": family_expires_at,
                "family_expires": family_expires_at,
                "revoked": family_expires_at - timedelta(days=1) if is_revoked else None,
            },
        )
    for older, newer in zip(ids, ids[1:], strict=False):
        sql(
            database,
            "UPDATE commerce_identity.refresh_sessions SET replaced_by_id = :newer WHERE id = :id",
            {"newer": newer, "id": older},
        )
    return ids


def remaining(database) -> set[UUID]:
    return {row["id"] for row in sql(database, "SELECT id FROM commerce_identity.refresh_sessions")}


@pytest.fixture
def db(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    return identity_database


@pytest.fixture
def user(db):
    return insert_user(db)


# --- the safety invariant -------------------------------------------------------------------


@pytest.mark.integration
def test_a_family_at_or_after_the_cutoff_is_never_deleted_even_when_fully_revoked(db, user):
    keep = [
        *seed_family(db, user, CUTOFF, revoked=True),  # exactly the cutoff
        *seed_family(db, user, CUTOFF + SECOND, revoked=True),
        *seed_family(db, user, NOW - timedelta(days=1), revoked=True),
        *seed_family(db, user, NOW + timedelta(days=29), revoked=False),
    ]
    code, out, err = purge(make_settings(db))
    assert (code, out, err) == (0, "Deleted 0 rows in 0 batches\n", "")
    assert remaining(db) == set(keep)


@pytest.mark.integration
def test_the_boundary_is_exact_one_second_older_goes_and_equal_stays(db, user):
    old = seed_family(db, user, CUTOFF - SECOND, rows=2)
    equal = seed_family(db, user, CUTOFF, rows=2)
    code, out, _ = purge(make_settings(db))
    assert code == 0
    assert out == "Deleted 2 rows in 1 batches\n"
    assert remaining(db) == set(equal)
    assert not remaining(db) & set(old)


@pytest.mark.integration
def test_a_whole_family_past_the_cutoff_is_deleted_revoked_or_not(db, user):
    seed_family(db, user, CUTOFF - timedelta(days=30), rows=1, revoked=False)
    seed_family(db, user, CUTOFF - timedelta(days=2), rows=4, revoked=True)
    keep = seed_family(db, user, NOW + timedelta(days=5), rows=2, revoked=False)
    code, out, _ = purge(make_settings(db))
    assert (code, out) == (0, "Deleted 5 rows in 1 batches\n")
    assert remaining(db) == set(keep)


@pytest.mark.integration
def test_a_long_rotation_chain_is_deleted_without_a_foreign_key_error(db, user):
    seed_family(db, user, CUTOFF - timedelta(days=3), rows=12)
    code, out, err = purge(make_settings(db))
    assert (code, err) == (0, "")
    assert out == "Deleted 12 rows in 1 batches\n"
    assert remaining(db) == set()


# --- batches --------------------------------------------------------------------------------


@pytest.mark.integration
def test_a_batch_that_ends_inside_a_family_still_takes_the_whole_family(db, user):
    first = CUTOFF - timedelta(days=30)
    second = CUTOFF - timedelta(days=20)
    third = CUTOFF - timedelta(days=10)
    seed_family(db, user, first, rows=5)
    seed_family(db, user, second, rows=3)
    seed_family(db, user, third, rows=2)
    keep = seed_family(db, user, NOW, rows=2)
    code, out, err = purge(make_settings(db), "--batch-size", "2")
    # 2nd oldest value is `first`: the batch takes all 5 rows of that family, never 2 of 5.
    assert (code, err) == (0, "")
    assert out == "Deleted 10 rows in 3 batches\n"
    assert remaining(db) == set(keep)


@pytest.mark.integration
def test_the_batches_are_committed_one_by_one_and_a_batch_of_one_works(db, user):
    for days in (30, 20, 10):
        seed_family(db, user, CUTOFF - timedelta(days=days), rows=2)
    code, out, _ = purge(make_settings(db), "--batch-size", "1")
    assert (code, out) == (0, "Deleted 6 rows in 3 batches\n")
    assert remaining(db) == set()


@pytest.mark.integration
def test_a_batch_larger_than_the_work_is_a_single_batch(db, user):
    for days in (30, 20, 10):
        seed_family(db, user, CUTOFF - timedelta(days=days), rows=2)
    code, out, _ = purge(make_settings(db), "--batch-size", "100000")
    assert (code, out) == (0, "Deleted 6 rows in 1 batches\n")


@pytest.mark.integration
def test_the_batch_size_is_honoured_even_when_rows_were_inserted_newest_first(db, user):
    # Ten single-row families inserted newest first, batches of two. With a sequential scan the
    # rows come back in insertion order, so only an ORDER BY in the boundary query makes "the
    # 2nd oldest value" mean the 2nd oldest. The planner would pick the date index on its own
    # for a table this small, so the command's role is told not to.
    for days in range(10, 20):
        seed_family(db, user, CUTOFF - timedelta(days=days), rows=1)
    seed_family(db, user, NOW, rows=1)
    settings_off = ("enable_indexscan", "enable_indexonlyscan", "enable_bitmapscan")
    for name in settings_off:
        sql(db, f"ALTER ROLE identity_runtime SET {name} = off")
    try:
        code, out, err = purge(make_settings(db), "--batch-size", "2")
    finally:
        for name in settings_off:
            sql(db, f"ALTER ROLE identity_runtime RESET {name}")
    assert (code, err) == (0, "")
    assert out == "Deleted 10 rows in 5 batches\n"
    assert len(remaining(db)) == 1


# --- dry run, idempotence, clock, other rows ------------------------------------------------


@pytest.mark.integration
def test_dry_run_counts_and_deletes_nothing(db, user):
    old = seed_family(db, user, CUTOFF - timedelta(days=9), rows=3)
    keep = seed_family(db, user, NOW, rows=2)
    code, out, err = purge(make_settings(db), "--dry-run")
    assert (code, err) == (0, "")
    assert "3 rows would be deleted" in out
    assert "Nothing was deleted" in out
    assert "Deleted" not in out
    assert remaining(db) == set(old) | set(keep)


@pytest.mark.integration
def test_dry_run_uses_the_same_boundary_as_the_real_run(db, user):
    seed_family(db, user, CUTOFF - SECOND, rows=2)
    seed_family(db, user, CUTOFF, rows=5)
    code, out, _ = purge(make_settings(db), "--dry-run")
    assert code == 0
    assert "2 rows would be deleted" in out
    assert purge(make_settings(db))[1] == "Deleted 2 rows in 1 batches\n"


@pytest.mark.integration
def test_running_twice_is_idempotent(db, user):
    seed_family(db, user, CUTOFF - timedelta(days=9), rows=3)
    keep = seed_family(db, user, NOW + timedelta(days=1), rows=2)
    assert purge(make_settings(db))[1] == "Deleted 3 rows in 1 batches\n"
    assert purge(make_settings(db)) == (0, "Deleted 0 rows in 0 batches\n", "")
    assert remaining(db) == set(keep)


@pytest.mark.integration
def test_the_cutoff_comes_from_the_injected_clock_and_the_days_option(db, user):
    family = seed_family(db, user, NOW - timedelta(days=8), rows=2)
    settings = make_settings(db)
    # An earlier clock: the same family is only 6 days past, inside the 7 days kept.
    assert purge(settings, now=NOW - timedelta(days=2))[1] == "Deleted 0 rows in 0 batches\n"
    assert remaining(db) == set(family)
    # A shorter keep period brings the cutoff to 3 days ago.
    assert purge(settings, "--older-than-days", "9")[1] == "Deleted 0 rows in 0 batches\n"
    assert purge(settings, "--older-than-days", "3")[1] == "Deleted 2 rows in 1 batches\n"
    assert remaining(db) == set()


@pytest.mark.integration
def test_only_dead_sessions_go_other_users_live_sessions_and_all_other_tables_stay(db, user):
    other = insert_user(db, email="other@example.com")
    sql(
        db,
        "INSERT INTO commerce_identity.user_identities (id, user_id, provider, provider_subject)"
        " VALUES (:id, :user_id, 'GOOGLE', 'subject-1')",
        {"id": uuid4(), "user_id": user},
    )
    seed_family(db, user, CUTOFF - timedelta(days=5), rows=2)
    live = seed_family(db, other, NOW + timedelta(days=20), rows=3, revoked=False)
    recent = seed_family(db, other, NOW - timedelta(days=2), rows=2)
    code, out, _ = purge(make_settings(db))
    assert (code, out) == (0, "Deleted 2 rows in 1 batches\n")
    assert remaining(db) == set(live) | set(recent)
    assert len(sql(db, "SELECT id FROM commerce_identity.users")) == 2
    assert len(sql(db, "SELECT id FROM commerce_identity.user_identities")) == 1


# --- what a client sees after the purge -----------------------------------------------------


@pytest.mark.integration
def test_an_old_token_of_a_purged_family_is_refused_as_auth_invalid(db):
    settings = make_settings(db, auth_trusted_origins=ORIGIN)
    with TestClient(create_app(settings, clock=lambda: NOW)) as client:
        assert client.post("/api/v1/auth/register", json=register_body()).status_code == 201
        login = client.post(
            "/api/v1/auth/login", json={"email": "user@example.com", "password": PASSWORD}
        )
        assert login.status_code == 200
        long_ago = CUTOFF - timedelta(days=20)
        sql(
            db,
            "UPDATE commerce_identity.refresh_sessions SET expires_at = :t, family_expires_at = :t",
            {"t": long_ago},
        )
        before = client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
        assert (before.status_code, before.json()["code"]) == (401, "SESSION_EXPIRED")
        assert purge(settings)[1] == "Deleted 1 rows in 1 batches\n"
        after = client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
        assert (after.status_code, after.json()["code"]) == (401, "AUTH_INVALID")
    assert remaining(db) == set()


# --- a foreign key problem stops the command ------------------------------------------------


@pytest.mark.integration
def test_a_foreign_key_violation_stops_loudly_and_keeps_what_earlier_batches_did(db, user):
    seed_family(db, user, CUTOFF - timedelta(days=30), rows=1)
    # Not something the service writes: a newer-dated row pointing at an older-dated one, so
    # deleting the older one alone would orphan it. The command must stop, not skip.
    old = seed_family(db, user, CUTOFF - timedelta(days=20), rows=1)[0]
    newer = seed_family(db, user, NOW, rows=1)[0]
    sql(
        db,
        "UPDATE commerce_identity.refresh_sessions SET replaced_by_id = :old WHERE id = :newer",
        {"old": old, "newer": newer},
    )
    code, out, err = purge(make_settings(db), "--batch-size", "1")
    assert code == 1
    assert out == ""
    assert "still referenced" in err
    assert "Deleted 1 rows in 1 batches before that." in err
    assert remaining(db) == {old, newer}


def _hold_row_lock(database, session_id: UUID, work):
    """Lock one row in a separate transaction while ``work()`` runs in a worker thread."""

    async def run():
        engine = create_async_engine(database["admin_url"], poolclass=NullPool)
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    text(
                        "SELECT 1 FROM commerce_identity.refresh_sessions WHERE id = :id FOR UPDATE"
                    ),
                    {"id": session_id},
                )
                return await asyncio.to_thread(work)
        finally:
            await engine.dispose()

    return asyncio.run(run())


@pytest.mark.integration
def test_a_batch_past_the_query_timeout_exits_one_and_says_what_was_already_deleted(
    db, user, capfd
):
    seed_family(db, user, CUTOFF - timedelta(days=30), rows=2)
    seed_family(db, user, CUTOFF - timedelta(days=20), rows=2)
    blocked = seed_family(db, user, CUTOFF - timedelta(days=10), rows=2)
    settings = make_settings(db, db_query_timeout_seconds=0.5)
    code, out, err = _hold_row_lock(db, blocked[0], lambda: purge(settings, "--batch-size", "1"))
    assert code == 1
    assert out == ""
    assert "query timeout" in err
    assert "DB_QUERY_TIMEOUT_SECONDS" in err
    assert "Deleted 4 rows in 2 batches before that." in err
    assert "Traceback" not in err
    assert db["runtime_url"] not in err
    assert "postgresql" not in err
    assert "Traceback" not in capfd.readouterr().err
    assert len(remaining(db)) == 2


def test_a_dry_run_that_times_out_exits_one_without_a_traceback(monkeypatch, capsys):
    async def slow(database, cutoff):
        raise TimeoutError

    monkeypatch.setattr(purge_sessions, "count_expired", slow)
    settings = Settings(
        _env_file=None,
        database_enabled=True,
        database_url="postgresql+asyncpg://identity_runtime:secret-pw@127.0.0.1:1/postgres",
        db_ssl_mode="disable",
    )
    code, out, err = purge(settings, "--dry-run")
    assert (code, out) == (1, "")
    assert "could not be used" in err
    assert "Traceback" not in err
    assert "secret-pw" not in err


# --- no database / bad input ----------------------------------------------------------------


def test_it_refuses_without_a_database_and_never_touches_one():
    out, err = io.StringIO(), io.StringIO()
    settings = Settings(_env_file=None, database_enabled=False)
    code = purge_sessions.run(["purge-sessions"], settings=settings, out=out, err=err)
    assert code == 1
    assert out.getvalue() == ""
    assert "database is not enabled" in err.getvalue()


@pytest.mark.parametrize(
    "arguments",
    [
        ["--older-than-days", "0"],
        ["--older-than-days", "-3"],
        ["--older-than-days", "abc"],
        ["--batch-size", "0"],
        ["--batch-size", "1.5"],
        ["--surprise"],
        ["--dry-run", "extra"],
    ],
)
def test_bad_arguments_exit_with_two_before_any_database_work(arguments):
    with pytest.raises(SystemExit) as stop:
        purge_sessions.run(["purge-sessions", *arguments], settings=Settings(_env_file=None))
    assert stop.value.code == 2


@pytest.mark.parametrize(
    "arguments",
    [
        ["--older-than-days", "3651"],
        ["--older-than-days", str(10**30)],
        ["--batch-size", "100001"],
        ["--batch-size", str(10**30)],
    ],
)
def test_values_above_the_upper_bounds_exit_with_two_and_no_traceback(arguments, capsys):
    with pytest.raises(SystemExit) as stop:
        purge_sessions.run(["purge-sessions", *arguments], settings=Settings(_env_file=None))
    assert stop.value.code == 2
    err = capsys.readouterr().err
    assert "must be at most" in err
    assert "Traceback" not in err


@pytest.mark.integration
def test_an_oversized_value_deletes_nothing_and_the_bounds_themselves_run(db, user, capsys):
    dead = seed_family(db, user, CUTOFF - timedelta(days=30), rows=2)
    with pytest.raises(SystemExit) as stop:
        purge(make_settings(db), "--older-than-days", "3651")
    assert stop.value.code == 2
    assert remaining(db) == set(dead)
    code, out, err = purge(make_settings(db), "--older-than-days", "3650", "--dry-run")
    assert (code, err) == (0, "")
    assert out.startswith("Dry run: 0 rows would be deleted")
    code, out, err = purge(make_settings(db), "--batch-size", "100000")
    assert (code, out, err) == (0, "Deleted 2 rows in 1 batches\n", "")
    assert capsys.readouterr().err.count("Traceback") == 0


def test_the_defaults_are_seven_days_and_one_thousand_rows():
    parsed = purge_sessions.build_parser().parse_args(["purge-sessions"])
    assert (parsed.older_than_days, parsed.batch_size, parsed.dry_run) == (7, 1000, False)


# --- the entry point ------------------------------------------------------------------------


def test_purge_sessions_is_dispatched_by_name_and_never_starts_the_service(monkeypatch):
    seen = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: seen.append("served"))
    monkeypatch.setattr(purge_sessions, "run", lambda argv: seen.append(list(argv)) or 5)
    monkeypatch.setattr(admin_cli, "run", lambda argv: pytest.fail("wrong command"))
    with pytest.raises(SystemExit) as stop:
        entry.main(["purge-sessions", "--dry-run"])
    assert stop.value.code == 5
    assert seen == [["purge-sessions", "--dry-run"]]


def test_create_admin_is_still_dispatched_to_its_own_command(monkeypatch):
    seen = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: seen.append("served"))
    monkeypatch.setattr(admin_cli, "run", lambda argv: seen.append(list(argv)) or 7)
    monkeypatch.setattr(purge_sessions, "run", lambda argv: pytest.fail("wrong command"))
    argv = ["create-admin", "--email", "a@example.com", "--full-name", "A"]
    with pytest.raises(SystemExit) as stop:
        entry.main(argv)
    assert stop.value.code == 7
    assert seen == [argv]


def test_create_admin_really_runs_through_the_entry_point(monkeypatch, capsys):
    """Not stubbed: the real command answers (here with its pipe refusal, no database needed)."""
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: pytest.fail("served"))
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    with pytest.raises(SystemExit) as stop:
        entry.main(["create-admin", "--email", "a@example.com", "--full-name", "A"])
    assert stop.value.code == 1
    assert "typed at a terminal" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["serve"], ["purge"], ["PURGE-SESSIONS"], ["--dry-run"], [""]])
def test_an_unknown_command_exits_with_two_and_names_the_commands(monkeypatch, capsys, argv):
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: pytest.fail("served"))
    with pytest.raises(SystemExit) as stop:
        entry.main(argv)
    assert stop.value.code == 2
    message = capsys.readouterr().err
    assert "create-admin" in message
    assert "purge-sessions" in message


def test_no_arguments_still_start_the_service_without_proxy_headers(monkeypatch):
    calls = []
    monkeypatch.setattr(entry, "Settings", lambda: Settings(_env_file=None))
    monkeypatch.setattr(entry.uvicorn, "run", lambda *args, **kwargs: calls.append(kwargs))
    entry.main([])
    assert len(calls) == 1
    assert calls[0]["proxy_headers"] is False


def seed_link(database, user_id: UUID, expires_at: datetime) -> UUID:
    link_id = uuid4()
    sql(
        database,
        "INSERT INTO commerce_identity.password_reset_tokens (id, user_id, token_hash, expires_at)"
        " VALUES (:id, :user_id, :hash, :expires_at)",
        {"id": link_id, "user_id": user_id, "hash": uuid4().hex * 2, "expires_at": expires_at},
    )
    return link_id


def remaining_links(database) -> set[UUID]:
    rows = sql(database, "SELECT id FROM commerce_identity.password_reset_tokens")
    return {row["id"] for row in rows}


@pytest.mark.integration
def test_reset_links_expired_before_the_cutoff_go_too_in_batches(db, user):
    old = [seed_link(db, user, CUTOFF - SECOND * (n + 1)) for n in range(5)]
    keep = {seed_link(db, user, CUTOFF), seed_link(db, user, NOW + timedelta(minutes=30))}
    settings = make_settings(db)

    code, out, _ = purge(settings, "--dry-run")
    assert code == 0 and "Dry run: 5 expired password reset links would be deleted." in out
    assert remaining_links(db) == set(old) | keep

    code, out, _ = purge(settings, "--batch-size", "2")
    assert (code, out) == (
        0,
        "Deleted 0 rows in 0 batches\nDeleted 5 expired password reset links\n",
    )
    assert remaining_links(db) == keep
    assert purge(settings)[1] == "Deleted 0 rows in 0 batches\n"
