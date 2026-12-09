"""One-off command line tool: create the first ADMIN (DEC-19).

    python -m commerce_identity create-admin --email EMAIL --full-name NAME

The password is typed at a hidden prompt, twice. It is never accepted as an argument or from
the environment, never read from a pipe and never printed. The tool uses the service's own
runtime database URL: whoever can run it already holds that credential, so it grants nothing
new. It creates ADMINs only. An email that already has an account is refused, never promoted.
Nothing stops a second ADMIN: the person at the keyboard already has database access.
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Callable, Sequence
from typing import TextIO

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from commerce_backend_common.database import Database, DatabaseConfigurationError
from commerce_backend_common.errors import ServiceError
from commerce_identity.auth_service import UserView, create_admin_user
from commerce_identity.db import SPEC
from commerce_identity.schemas import Email, FullName, NewPassword
from commerce_identity.settings import Settings

COMMAND = "create-admin"
EXIT_OK = 0
EXIT_FAILED = 1

_EMAIL = TypeAdapter(Email)
_FULL_NAME = TypeAdapter(FullName)
_PASSWORD = TypeAdapter(NewPassword)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m commerce_identity")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser(COMMAND, help="create an ADMIN account (the password is prompted)")
    admin.add_argument("--email", required=True)
    admin.add_argument("--full-name", required=True)
    return parser


def _complaint(label: str, error: ValidationError) -> str:
    # Field and rule only: a validation message must never echo what was typed.
    rules = sorted({str(item["type"]) for item in error.errors()})
    return f"{label} is not valid ({', '.join(rules)})."


def _run_command(
    email: str,
    full_name: str,
    *,
    settings: Settings,
    prompt: Callable[[str], str],
    stdin_is_tty: Callable[[], bool],
    out: TextIO,
    err: TextIO,
) -> int:
    if not stdin_is_tty():
        # getpass would quietly read from a pipe, and the password would end up in a script
        # or a CI log.
        print("The password must be typed at a terminal; it is never read from a pipe.", file=err)
        return EXIT_FAILED
    if not (settings.database_enabled and settings.database_url):
        print("The database is not enabled: set DATABASE_ENABLED and DATABASE_URL.", file=err)
        return EXIT_FAILED
    try:
        normalized = _EMAIL.validate_python(email)
    except ValidationError as error:
        print(_complaint("The email", error), file=err)
        return EXIT_FAILED
    try:
        name = _FULL_NAME.validate_python(full_name)
    except ValidationError as error:
        print(_complaint("The full name", error), file=err)
        return EXIT_FAILED
    password = prompt("Password: ")
    if prompt("Repeat password: ") != password:
        print("The two passwords are different. Nothing was created.", file=err)
        return EXIT_FAILED
    try:
        _PASSWORD.validate_python(password)
    except ValidationError as error:
        print(_complaint("The password", error), file=err)
        return EXIT_FAILED
    try:
        created = asyncio.run(_create(settings, normalized, name, password))
    except ServiceError as error:
        print(f"{error.public_message}. Nothing was created.", file=err)
        return EXIT_FAILED
    except (DatabaseConfigurationError, SQLAlchemyError, OSError, TimeoutError):
        print("The database could not be used. Nothing was created.", file=err)
        return EXIT_FAILED
    print(f"Created ADMIN {created.id} {created.email}", file=out)
    return EXIT_OK


async def _create(settings: Settings, email: str, full_name: str, password: str) -> UserView:
    database = Database(settings, SPEC)
    try:
        async with database.session() as session:
            return await create_admin_user(
                session, email=email, full_name=full_name, password=password
            )
    finally:
        await database.close()


def run(
    argv: Sequence[str],
    *,
    settings: Settings | None = None,
    prompt: Callable[[str], str] = getpass.getpass,
    stdin_is_tty: Callable[[], bool] = lambda: sys.stdin.isatty(),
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
    return _run_command(
        arguments.email,
        arguments.full_name,
        settings=settings,
        prompt=prompt,
        stdin_is_tty=stdin_is_tty,
        out=out_stream,
        err=err_stream,
    )
