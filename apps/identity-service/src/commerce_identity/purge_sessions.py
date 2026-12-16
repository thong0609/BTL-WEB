"""One-off command line tool: delete long-dead refresh sessions.

    python -m commerce_identity purge-sessions [--older-than-days 7] [--batch-size 1000] [--dry-run]

A row is deleted only when its ``family_expires_at`` is earlier than ``now - N days``. After
``family_expires_at`` no token of the family can be used any more (``expires_at`` is never
later), so reuse detection has nothing left to protect. A family revoked early (logout, reuse,
disabled user) is kept until the same moment, so there is a single rule and no early branch.

Every row of a family carries the same ``family_expires_at``, and ``replaced_by_id`` points at
another row of the same family with no ``ON DELETE`` action. Batches are therefore cut by the
*value* of ``family_expires_at``, never by ``LIMIT`` or by ``family_id``: each batch deletes
every row up to and including the boundary value, so a family is never cut in two. One
transaction per batch, committed before the next. A foreign key violation stops the command
with an error; it is never skipped.

Emailed links (password reset and email verification) whose ``expires_at`` is earlier than the
same cutoff are deleted too, after the sessions. Nothing points at those rows, so they go in
batches chosen by ``LIMIT``. Their count is printed on a second line, only when there is one
to report.

The tool uses the service's own runtime database URL (``identity_runtime`` already has DELETE),
so it grants nothing new.
"""

import argparse
import asyncio
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import TextIO

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from commerce_backend_common.database import Database, DatabaseConfigurationError
from commerce_identity.db import SPEC
from commerce_identity.models import EmailVerificationToken, PasswordResetToken, RefreshSession
from commerce_identity.settings import Settings

COMMAND = "purge-sessions"
_LINKS = (PasswordResetToken, EmailVerificationToken)
EXIT_OK = 0
EXIT_FAILED = 1
DEFAULT_OLDER_THAN_DAYS = 7
DEFAULT_BATCH_SIZE = 1000
# Upper bounds, so a typo exits with argparse's message (code 2) instead of overflowing
# ``timedelta`` / ``datetime`` arithmetic or asking for one giant batch.
MAX_OLDER_THAN_DAYS = 3650
MAX_BATCH_SIZE = 100_000


def _positive(maximum: int) -> Callable[[str], int]:
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError("must be a whole number") from None
        if value < 1:
            raise argparse.ArgumentTypeError("must be at least 1")
        if value > maximum:
            raise argparse.ArgumentTypeError(f"must be at most {maximum}")
        return value

    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"python -m commerce_identity {COMMAND}")
    parser.add_argument("command", choices=[COMMAND])
    parser.add_argument(
        "--older-than-days", type=_positive(MAX_OLDER_THAN_DAYS), default=DEFAULT_OLDER_THAN_DAYS
    )
    parser.add_argument("--batch-size", type=_positive(MAX_BATCH_SIZE), default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--dry-run", action="store_true")
    return parser


def _utc_now() -> datetime:
    return datetime.now(UTC)


class _Stopped(Exception):
    """A batch failed; ``deleted`` rows in ``batches`` batches were committed before it.

    ``timed_out`` is true when the batch ran past the database query timeout.
    """

    def __init__(self, deleted: int, batches: int, *, timed_out: bool = False) -> None:
        super().__init__()
        self.deleted = deleted
        self.batches = batches
        self.timed_out = timed_out


async def count_expired(database: Database, cutoff: datetime) -> int:
    async with database.session() as session:
        result = await session.execute(
            select(func.count())
            .select_from(RefreshSession)
            .where(RefreshSession.family_expires_at < cutoff)
        )
        return int(result.scalar_one())


async def purge(database: Database, cutoff: datetime, batch_size: int) -> tuple[int, int]:
    """Delete every row with ``family_expires_at < cutoff``. Returns (rows, batches)."""
    deleted = batches = 0
    while True:
        # The K-th oldest value below the cutoff (the largest one when fewer than K remain).
        # LIMIT is used here only to find the value, never to choose the rows to delete.
        boundary = (
            select(RefreshSession.family_expires_at)
            .where(RefreshSession.family_expires_at < cutoff)
            .order_by(RefreshSession.family_expires_at)
            .offset(batch_size - 1)
            .limit(1)
            .scalar_subquery()
        )
        statement = delete(RefreshSession).where(
            RefreshSession.family_expires_at < cutoff,
            RefreshSession.family_expires_at <= func.coalesce(boundary, cutoff),
        )
        try:
            async with database.session() as session:
                result = await session.execute(statement)
                await session.commit()
        except IntegrityError as error:
            raise _Stopped(deleted, batches) from error
        except TimeoutError as error:
            raise _Stopped(deleted, batches, timed_out=True) from error
        removed = result.rowcount  # type: ignore[attr-defined]
        if not removed:
            return deleted, batches
        deleted += removed
        batches += 1


async def count_expired_links(database: Database, cutoff: datetime) -> int:
    total = 0
    async with database.session() as session:
        for model in _LINKS:
            result = await session.execute(
                select(func.count()).select_from(model).where(model.expires_at < cutoff)
            )
            total += int(result.scalar_one())
    return total


async def purge_links(database: Database, cutoff: datetime, batch_size: int) -> int:
    """Delete every emailed link with ``expires_at < cutoff``. Returns the number deleted."""
    deleted = 0
    for model in _LINKS:
        while True:
            batch = (
                select(model.id)
                .where(model.expires_at < cutoff)
                .limit(batch_size)
                .scalar_subquery()
            )
            async with database.session() as session:
                result = await session.execute(delete(model).where(model.id.in_(batch)))
                await session.commit()
            removed = result.rowcount  # type: ignore[attr-defined]
            if not removed:
                break
            deleted += removed
    return deleted


async def _run(
    settings: Settings, cutoff: datetime, batch_size: int, dry_run: bool
) -> tuple[int, int, int]:
    """Returns (session rows, batches, emailed links)."""
    database = Database(settings, SPEC)
    try:
        if dry_run:
            return (
                await count_expired(database, cutoff),
                0,
                await count_expired_links(database, cutoff),
            )
        rows, batches = await purge(database, cutoff, batch_size)
        return rows, batches, await purge_links(database, cutoff, batch_size)
    finally:
        await database.close()


def run(
    argv: Sequence[str],
    *,
    settings: Settings | None = None,
    clock: Callable[[], datetime] = _utc_now,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    """Parse ``argv`` (the arguments after the program name) and run the command."""
    arguments = build_parser().parse_args(list(argv))
    out_stream, err_stream = out or sys.stdout, err or sys.stderr
    if settings is None:
        try:
            settings = Settings()
        except ValidationError as error:
            fields = sorted(
                {".".join(str(part) for part in item["loc"]) for item in error.errors()}
            )
            print(f"The service configuration is not valid: {', '.join(fields)}.", file=err_stream)
            return EXIT_FAILED
    if not (settings.database_enabled and settings.database_url):
        print(
            "The database is not enabled: set DATABASE_ENABLED and DATABASE_URL.", file=err_stream
        )
        return EXIT_FAILED
    cutoff = clock() - timedelta(days=arguments.older_than_days)
    try:
        rows, batches, links = asyncio.run(
            _run(settings, cutoff, arguments.batch_size, arguments.dry_run)
        )
    except _Stopped as stopped:
        reason = (
            "A batch ran past the database query timeout, so the purge stopped "
            "(see DB_QUERY_TIMEOUT_SECONDS). "
            if stopped.timed_out
            else "A row is still referenced by another row, so the purge stopped. "
        )
        print(
            f"{reason}Deleted {stopped.deleted} rows in {stopped.batches} batches before that.",
            file=err_stream,
        )
        return EXIT_FAILED
    except (DatabaseConfigurationError, SQLAlchemyError, OSError, TimeoutError):
        print("The database could not be used. Nothing more was deleted.", file=err_stream)
        return EXIT_FAILED
    if arguments.dry_run:
        print(
            f"Dry run: {rows} rows would be deleted (family expired before {cutoff.isoformat()}). "
            "Nothing was deleted.",
            file=out_stream,
        )
        if links:
            print(f"Dry run: {links} expired email links would be deleted.", file=out_stream)
    else:
        print(f"Deleted {rows} rows in {batches} batches", file=out_stream)
        if links:
            print(f"Deleted {links} expired email links", file=out_stream)
    return EXIT_OK
