"""Migration 0003: the index on ``refresh_sessions.replaced_by_id``.

The Postgres tests need the isolated database (``--run-postgres``). Alembic is driven directly
for the downgrade because ``scripts/database.py`` only upgrades.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as the other identity tests).
# ruff: noqa: F811

import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

import pytest
from sqlalchemy import Index
from test_identity_auth_api import identity_database, sql  # noqa: F401

from commerce_identity.models import RefreshSession

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ROOT / "apps" / "identity-service" / "migrations" / "versions"
SCHEMA = "commerce_identity"
INDEX = "ix_refresh_sessions_replaced_by_id"
OLD_INDEXES = {
    "uq_refresh_sessions_one_unrevoked_per_family",
    "ix_refresh_sessions_user_id_revoked_at",
    "ix_refresh_sessions_family_expires_at",
}
CONFIG = "apps/identity-service/alembic.ini"


def load_migration(name: str):
    spec = importlib.util.spec_from_file_location(name, VERSIONS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def alembic(database, *arguments):
    password = quote(database["password"], safe="")
    env = {
        **database["env"],
        "DB_SSL_MODE": "disable",
        "SERVICE_NAME": "identity-service",
        "DB_SCHEMA": SCHEMA,
        "MIGRATION_DATABASE_URL": (
            f"postgresql://identity_migrator:{password}@127.0.0.1:{database['port']}/commerce_test"
        ),
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", CONFIG, *arguments],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def version(database) -> str:
    return sql(database, f"SELECT version_num FROM {SCHEMA}.alembic_version")[0]["version_num"]


def schema_snapshot(database) -> dict[str, list]:
    """Everything the schema consists of, as text, so two states can be compared exactly."""
    queries = {
        "columns": (
            "SELECT table_name, column_name, data_type, is_nullable, column_default "
            f"FROM information_schema.columns WHERE table_schema = '{SCHEMA}' "
            "ORDER BY table_name, column_name"
        ),
        "constraints": (
            "SELECT c.conrelid::regclass::text AS table_name, c.conname, "
            "pg_get_constraintdef(c.oid) AS definition FROM pg_constraint c "
            f"JOIN pg_namespace n ON n.oid = c.connamespace WHERE n.nspname = '{SCHEMA}' "
            "ORDER BY 1, 2"
        ),
        "indexes": (
            f"SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = '{SCHEMA}' "
            "ORDER BY 1, 2"
        ),
    }
    return {key: [dict(row) for row in sql(database, query)] for key, query in queries.items()}


def index_names(snapshot) -> set[str]:
    """Stand-alone indexes: the ones that back a primary key or unique constraint are left out."""
    backing = {row["conname"] for row in snapshot["constraints"]} | {"alembic_version_pkc"}
    return {row["indexname"] for row in snapshot["indexes"]} - backing


def without_index(snapshot) -> dict[str, list]:
    return {
        **snapshot,
        "indexes": [row for row in snapshot["indexes"] if row["indexname"] != INDEX],
    }


def seed_chains(database, families: int, per_family: int = 4) -> None:
    """``families`` revoked families, each a chain of ``per_family`` rows (all expired)."""
    # The database fixture is shared by the tests of the module: start from an empty table.
    sql(database, f"DELETE FROM {SCHEMA}.refresh_sessions")
    sql(
        database,
        f"INSERT INTO {SCHEMA}.users (id, email, full_name, role, status) VALUES "
        "('00000000-0000-0000-0000-000000000001', 'seed@example.com', 'Seed', 'CUSTOMER', "
        "'ACTIVE') ON CONFLICT DO NOTHING",
    )
    sql(
        database,
        f"""
        INSERT INTO {SCHEMA}.refresh_sessions
            (id, user_id, family_id, token_hash, expires_at, family_expires_at, revoked_at,
             replaced_by_id)
        SELECT md5('r' || f || '-' || k)::uuid,
               '00000000-0000-0000-0000-000000000001',
               md5('f' || f)::uuid,
               md5('t' || f || '-' || k) || md5('u' || f || '-' || k),
               now() - interval '50 days' - f * interval '1 second',
               now() - interval '40 days' - f * interval '1 second',
               now() - interval '45 days',
               CASE WHEN k < {per_family} THEN md5('r' || f || '-' || (k + 1))::uuid END
        FROM generate_series(1, {families}) AS f, generate_series(1, {per_family}) AS k
        """,
    )
    sql(database, f"ANALYZE {SCHEMA}.refresh_sessions")


# --- no database needed -----------------------------------------------------------------------


def test_migration_chain_and_names():
    first = load_migration("0002_identity_auth_schema")
    third = load_migration("0003_identity_replaced_by_index")
    assert third.revision == "0003_identity_replaced_by_index"
    assert third.down_revision == first.revision == "0002_identity_auth_schema"


def test_model_declares_the_same_index_as_the_migration():
    indexes = {
        item.name: item for item in RefreshSession.__table__.indexes if isinstance(item, Index)
    }
    index = indexes[INDEX]
    assert [column.name for column in index.columns] == ["replaced_by_id"]
    assert index.unique is False
    assert index.dialect_options["postgresql"]["where"] is None


def test_migration_source_creates_and_drops_only_that_index(monkeypatch):
    third = load_migration("0003_identity_replaced_by_index")
    calls = []
    monkeypatch.setattr(
        third.op, "create_index", lambda *a, **k: calls.append(("create_index", a, k))
    )
    monkeypatch.setattr(third.op, "drop_index", lambda *a, **k: calls.append(("drop_index", a, k)))
    third.upgrade()
    third.downgrade()
    assert calls == [
        ("create_index", (INDEX, "refresh_sessions", ["replaced_by_id"]), {"schema": SCHEMA}),
        ("drop_index", (INDEX,), {"table_name": "refresh_sessions", "schema": SCHEMA}),
    ]


def test_offline_sql_for_0003_is_a_plain_index():
    env = {
        "PATH": "/usr/bin:/bin",
        "MIGRATION_DATABASE_URL": "postgresql://identity_migrator:secret@127.0.0.1/commerce_test",
    }
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            CONFIG,
            "upgrade",
            "0002_identity_auth_schema:0003_identity_replaced_by_index",
            "--sql",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    statements = re.findall(r"CREATE[^;]*;", result.stdout)
    assert statements == [f"CREATE INDEX {INDEX} ON {SCHEMA}.refresh_sessions (replaced_by_id);"]
    assert "secret" not in result.stdout + result.stderr


# --- Postgres ---------------------------------------------------------------------------------


@pytest.mark.integration
def test_upgrade_puts_a_plain_index_on_replaced_by_id(identity_database):
    # Later migrations may follow; this one only needs to have run.
    assert version(identity_database) not in {"0001_base", "0002_identity_auth_schema"}
    rows = sql(
        identity_database,
        "SELECT i.indisunique, i.indpred IS NULL AS plain, a.attname "
        "FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY (i.indkey) "
        f"WHERE n.nspname = '{SCHEMA}' AND c.relname = '{INDEX}'",
    )
    assert [(row["attname"], row["indisunique"], row["plain"]) for row in rows] == [
        ("replaced_by_id", False, True)
    ]
    snapshot = schema_snapshot(identity_database)
    session_indexes = {
        row["indexname"] for row in snapshot["indexes"] if row["tablename"] == "refresh_sessions"
    }
    assert session_indexes & index_names(snapshot) == OLD_INDEXES | {INDEX}


@pytest.mark.integration
def test_downgrade_restores_0002_exactly_and_upgrade_again_works(identity_database):
    # Later migrations are not under test here: start from exactly 0003.
    alembic(identity_database, "downgrade", "0003_identity_replaced_by_index")
    at_0003 = schema_snapshot(identity_database)
    try:
        alembic(identity_database, "downgrade", "0002_identity_auth_schema")
        assert version(identity_database) == "0002_identity_auth_schema"
        at_0002 = schema_snapshot(identity_database)
        assert index_names(at_0002) == OLD_INDEXES
        assert at_0002 == without_index(at_0003)

        alembic(identity_database, "upgrade", "0003_identity_replaced_by_index")
        assert version(identity_database) == "0003_identity_replaced_by_index"
        assert schema_snapshot(identity_database) == at_0003

        alembic(identity_database, "downgrade", "0002_identity_auth_schema")
        assert schema_snapshot(identity_database) == at_0002
    finally:
        alembic(identity_database, "upgrade", "head")


@pytest.mark.integration
def test_planner_uses_the_index_to_find_rows_by_replaced_by_id(identity_database):
    seed_chains(identity_database, families=1500)
    plan = sql(
        identity_database,
        f"EXPLAIN SELECT id FROM {SCHEMA}.refresh_sessions "
        f"WHERE replaced_by_id = md5('r7-2')::uuid",
    )
    text = "\n".join(next(iter(row.values())) for row in plan)
    assert INDEX in text, text
    assert "Seq Scan" not in text, text


def index_scans(database) -> int:
    return sql(
        database,
        "SELECT idx_scan FROM pg_stat_user_indexes "
        f"WHERE schemaname = '{SCHEMA}' AND indexrelname = '{INDEX}'",
    )[0]["idx_scan"]


def seq_scans(database) -> int:
    return sql(
        database,
        "SELECT seq_scan FROM pg_stat_user_tables "
        f"WHERE schemaname = '{SCHEMA}' AND relname = 'refresh_sessions'",
    )[0]["seq_scan"]


def delete_families(database, families: int) -> None:
    """Delete whole families in one statement and flush this backend's statistics."""
    sql(
        database,
        f"WITH gone AS (DELETE FROM {SCHEMA}.refresh_sessions "
        f"WHERE family_id IN (SELECT md5('f' || f)::uuid FROM generate_series(1, {families}) f) "
        "RETURNING 1) SELECT count(*) FROM gone",
    )


def wait_for(read, predicate, seconds=10.0):
    deadline = time.monotonic() + seconds
    value = read()
    while not predicate(value) and time.monotonic() < deadline:
        time.sleep(0.3)
        value = read()
    return value


@pytest.mark.integration
def test_foreign_key_check_of_a_delete_goes_through_the_index(identity_database):
    """The FK trigger runs ``SELECT ... WHERE replaced_by_id = $1`` once per deleted row.

    Its inner plan is not visible in EXPLAIN, so this is measured indirectly: the statistics
    counters of the index (and of the table's sequential scans) before and after a DELETE.
    """
    seed_chains(identity_database, families=1500)
    before_index, before_seq = index_scans(identity_database), seq_scans(identity_database)
    delete_families(identity_database, families=50)  # 200 rows, 200 FK checks
    after_index = wait_for(lambda: index_scans(identity_database), lambda v: v > before_index)
    after_seq = seq_scans(identity_database)
    assert after_index - before_index >= 200
    # Only the DELETE's own filter may scan the table sequentially, not one scan per row.
    assert after_seq - before_seq < 20


@pytest.mark.integration
def test_without_the_index_the_same_delete_scans_the_table_per_row(identity_database):
    """The control for the test above: at revision 0002 each deleted row is a table scan."""
    alembic(identity_database, "downgrade", "0002_identity_auth_schema")
    try:
        seed_chains(identity_database, families=1500)
        before = seq_scans(identity_database)
        delete_families(identity_database, families=50)
        after = wait_for(lambda: seq_scans(identity_database), lambda v: v - before >= 200)
        assert after - before >= 200
    finally:
        alembic(identity_database, "upgrade", "head")
