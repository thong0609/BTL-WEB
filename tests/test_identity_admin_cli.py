"""The one-off ``create-admin`` command (DEC-19).

Most tests drive ``admin_cli.run`` directly with a scripted prompt. The ones that need a
database run with ``--run-postgres``.
"""

# The shared database fixture is imported from test_identity_auth_api, so tests that name it
# as a parameter look like a redefinition to ruff (same convention as test_inventory_commands).
# ruff: noqa: F811

import getpass
import inspect
import io
import logging
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import make_url
from test_identity_auth_api import (  # noqa: F401
    NOW,
    identity_database,
    make_settings,
    register_body,
    sql,
)

from commerce_identity import __main__ as entry
from commerce_identity import admin_cli
from commerce_identity.main import create_app
from commerce_identity.settings import Settings

EMAIL = "admin@example.com"
SECRET = "correct-horse-battery-staple"


def invoke(settings, *, email=EMAIL, name="Quản Trị", password=SECRET, confirm=None, tty=True):
    """Run the command with a scripted terminal. Returns (exit code, stdout, stderr)."""
    answers = iter([password, password if confirm is None else confirm])
    asked: list[str] = []

    def prompt(text: str) -> str:
        asked.append(text)
        return next(answers)

    out, err = io.StringIO(), io.StringIO()
    code = admin_cli.run(
        ["create-admin", "--email", email, "--full-name", name],
        settings=settings,
        prompt=prompt,
        stdin_is_tty=lambda: tty,
        out=out,
        err=err,
    )
    invoke.asked = asked  # type: ignore[attr-defined]
    return code, out.getvalue(), err.getvalue()


def users(database):
    return sql(database, "SELECT * FROM commerce_identity.users ORDER BY created_at")


@pytest.fixture
def db(identity_database):
    sql(identity_database, "TRUNCATE commerce_identity.users CASCADE")
    return identity_database


def never_prompted(text):
    raise AssertionError(f"must not ask for a password: {text}")


# --- entry point ----------------------------------------------------------------------------


def hermetic_settings():
    return Settings(_env_file=None)


def test_no_arguments_still_starts_the_service(monkeypatch):
    calls = []
    monkeypatch.setattr(entry, "Settings", hermetic_settings)
    monkeypatch.setattr(entry.uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    entry.main([])
    ((args, kwargs),) = calls
    assert args == ("commerce_identity.main:create_app",)
    assert kwargs["factory"] is True
    assert kwargs["port"] == 3001


def test_the_module_runs_the_service_when_given_no_arguments(monkeypatch):
    calls = []
    monkeypatch.setattr(entry, "Settings", hermetic_settings)
    monkeypatch.setattr(entry.uvicorn, "run", lambda *args, **kwargs: calls.append(args))
    monkeypatch.setattr(sys, "argv", ["python -m commerce_identity"])
    entry.main()
    assert len(calls) == 1


def test_create_admin_is_dispatched_to_the_command_and_never_starts_the_service(monkeypatch):
    seen = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: seen.append("served"))
    monkeypatch.setattr(admin_cli, "run", lambda argv: seen.append(list(argv)) or 7)
    with pytest.raises(SystemExit) as stop:
        entry.main(["create-admin", "--email", EMAIL, "--full-name", "A"])
    assert stop.value.code == 7
    assert seen == [["create-admin", "--email", EMAIL, "--full-name", "A"]]


@pytest.mark.parametrize(
    "argv",
    [
        ["serve"],
        ["create-admin"],
        ["create-admin", "--email", EMAIL],
        ["create-admin", "--full-name", "A"],
        ["create-admin", "--email", EMAIL, "--full-name", "A", "--password", SECRET],
        ["create-admin", "--email", EMAIL, "--full-name", "A", "--role", "ADMIN"],
    ],
)
def test_bad_arguments_exit_without_serving_and_a_password_argument_does_not_exist(
    monkeypatch, argv
):
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: pytest.fail("served"))
    with pytest.raises(SystemExit) as stop:
        entry.main(argv)
    assert stop.value.code == 2


def test_the_password_prompt_is_getpass():
    assert inspect.signature(admin_cli.run).parameters["prompt"].default is getpass.getpass


# --- refusals that need no database ---------------------------------------------------------


def test_it_refuses_to_read_a_password_from_a_pipe():
    out, err = io.StringIO(), io.StringIO()
    code = admin_cli.run(
        ["create-admin", "--email", EMAIL, "--full-name", "A"],
        settings=Settings(_env_file=None, database_enabled=True),
        prompt=never_prompted,
        stdin_is_tty=lambda: False,
        out=out,
        err=err,
    )
    assert code == 1
    assert "terminal" in err.getvalue()
    assert out.getvalue() == ""


def test_a_real_pipe_is_refused_and_the_password_never_appears():
    result = subprocess.run(
        [sys.executable, "-m", "commerce_identity", "create-admin"]
        + ["--email", EMAIL, "--full-name", "A"],
        input=f"{SECRET}\n{SECRET}\n",
        capture_output=True,
        text=True,
        env={**os.environ, "APP_ENV": "test"},
        timeout=60,
    )
    assert result.returncode == 1
    assert "terminal" in result.stderr
    assert SECRET not in result.stdout + result.stderr
    assert "Traceback" not in result.stderr


def test_it_says_so_when_the_database_is_not_enabled():
    code, out, err = invoke(Settings(_env_file=None))
    assert code == 1
    assert "not enabled" in err
    assert "Traceback" not in err
    assert invoke.asked == []
    assert out == ""


def test_a_misconfigured_service_is_reported_by_field_name_only(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("JWT_ISSUER", "")
    monkeypatch.setenv("DB_SSL_MODE", "leaky-garbage-value")
    out, err = io.StringIO(), io.StringIO()
    code = admin_cli.run(
        ["create-admin", "--email", EMAIL, "--full-name", "A"],
        prompt=never_prompted,
        stdin_is_tty=lambda: True,
        out=out,
        err=err,
    )
    assert code == 1
    assert "jwt_issuer" in err.getvalue()
    assert "db_ssl_mode" in err.getvalue()
    assert "leaky-garbage-value" not in err.getvalue()


def enabled_settings():
    # Validation fails before any connection is made, so the URL is never used.
    return Settings(
        _env_file=None,
        database_enabled=True,
        database_url=SecretStr("postgresql://identity_runtime:pw@127.0.0.1:1/commerce_test"),
    )


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"email": "not-an-email"}, "email"),
        ({"email": "a@b"}, "email"),
        ({"email": ""}, "email"),
        ({"name": ""}, "full name"),
        ({"name": "   "}, "full name"),
        ({"name": "x" * 151}, "full name"),
        ({"password": "x" * 9}, "password"),
        ({"password": "x" * 129}, "password"),
        ({"password": ""}, "password"),
    ],
)
def test_invalid_input_is_refused_before_anything_is_written(kwargs, words):
    code, out, err = invoke(enabled_settings(), **kwargs)
    assert code == 1
    assert words in err
    assert out == ""
    for typed in kwargs.values():
        if len(str(typed)) >= 9:
            assert str(typed) not in err


def test_a_database_url_is_needed_before_the_password_is_asked():
    code, _, err = invoke(Settings(_env_file=None, database_enabled=True))
    assert code == 1
    assert "DATABASE_URL" in err
    assert invoke.asked == []


@pytest.mark.integration
@pytest.mark.parametrize("second_run", [False, True])
def test_the_database_connection_is_always_closed(db, monkeypatch, second_run):
    closed = []

    class Spy(admin_cli.Database):
        async def close(self):
            closed.append(True)
            await super().close()

    monkeypatch.setattr(admin_cli, "Database", Spy)
    invoke(make_settings(db))
    if second_run:  # the refused run (email taken) must close it too
        invoke(make_settings(db))
    assert len(closed) == (2 if second_run else 1)


def test_a_bad_email_is_refused_before_the_password_is_asked():
    invoke(enabled_settings(), email="nope")
    assert invoke.asked == []


def test_the_prompts_ask_for_the_password_twice():
    invoke(enabled_settings(), password="x" * 9)
    assert invoke.asked == ["Password: ", "Repeat password: "]


# --- with a database -------------------------------------------------------------------------


@pytest.mark.integration
def test_creates_an_active_admin_who_can_sign_in(db):
    code, out, err = invoke(make_settings(db))
    assert (code, err) == (0, "")
    (user,) = users(db)
    assert (user["email"], user["role"], user["status"]) == (EMAIL, "ADMIN", "ACTIVE")
    assert user["full_name"] == "Quản Trị"
    assert user["password_hash"].startswith("$argon2id$")
    assert SECRET not in user["password_hash"]
    assert out == f"Created ADMIN {user['id']} {EMAIL}\n"

    with TestClient(create_app(make_settings(db), clock=lambda: NOW)) as client:
        login = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": SECRET})
        assert login.status_code == 200
        assert login.json()["user"]["role"] == "ADMIN"
        me = client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {login.json()['accessToken']}"},
        )
        assert me.json()["role"] == "ADMIN"
        assert me.json()["status"] == "ACTIVE"


@pytest.mark.integration
def test_the_email_is_normalized(db):
    code, out, err = invoke(make_settings(db), email="  Admin@Example.COM ")
    assert code == 0, err
    assert users(db)[0]["email"] == EMAIL
    assert EMAIL in out


@pytest.mark.integration
@pytest.mark.parametrize("again", [EMAIL, "ADMIN@EXAMPLE.COM"])
def test_an_existing_admin_email_is_refused_and_untouched(db, again):
    invoke(make_settings(db))
    before = users(db)
    code, out, err = invoke(make_settings(db), email=again, name="Other", password="y" * 12)
    assert code == 1
    assert "already registered" in err
    assert out == ""
    assert users(db) == before


@pytest.mark.integration
def test_a_customers_email_is_refused_and_the_customer_is_not_promoted(db):
    with TestClient(create_app(make_settings(db), clock=lambda: NOW)) as client:
        created = client.post("/api/v1/auth/register", json=register_body(email=EMAIL))
        assert created.status_code == 201
    before = users(db)
    code, out, err = invoke(make_settings(db), password="y" * 12)
    assert code == 1
    assert "already registered" in err
    (after,) = users(db)
    assert after == before[0]
    assert (after["role"], after["password_hash"]) == ("CUSTOMER", before[0]["password_hash"])


@pytest.mark.integration
@pytest.mark.parametrize(
    "kwargs",
    [
        {"confirm": "something else entirely"},
        {"password": "x" * 9},
        {"password": "x" * 129},
        {"email": "not-an-email"},
        {"name": ""},
    ],
)
def test_nothing_is_written_when_the_input_is_wrong(db, kwargs):
    code, _, _ = invoke(make_settings(db), **kwargs)
    assert code == 1
    assert users(db) == []


@pytest.mark.integration
def test_a_second_admin_is_allowed(db):
    assert invoke(make_settings(db), email="first@example.com")[0] == 0
    assert invoke(make_settings(db), email="second@example.com")[0] == 0
    assert [row["role"] for row in users(db)] == ["ADMIN", "ADMIN"]


@pytest.mark.integration
def test_two_simultaneous_runs_for_one_email_create_one_admin(db):
    def one(password):
        return invoke(make_settings(db), password=password)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(one, [SECRET, "another-secret-12"]))
    assert sorted(code for code, _, _ in results) == [0, 1]
    (failure,) = [err for code, _, err in results if code == 1]
    assert "already registered" in failure
    assert "IntegrityError" not in failure
    assert len(users(db)) == 1


@pytest.mark.integration
def test_an_unreachable_database_is_reported_without_a_traceback_or_the_url(db):
    url = make_url(db["runtime_url"]).set(port=1).render_as_string(hide_password=False)
    code, out, err = invoke(make_settings(db, database_url=url))
    assert code == 1
    assert "could not be used" in err
    assert "Traceback" not in err
    assert url not in err
    assert "127.0.0.1" not in err
    assert out == ""


@pytest.mark.integration
def test_the_password_never_reaches_stdout_stderr_logs_or_the_database(db, caplog):
    caplog.set_level(logging.DEBUG)
    code, out, err = invoke(make_settings(db))
    assert code == 0
    assert SECRET not in out + err + caplog.text
    dump = str(sql(db, "SELECT * FROM commerce_identity.users"))
    assert SECRET not in dump
    # The failure paths are quiet too.
    invoke(make_settings(db), password="z" * 12)
    assert "z" * 12 not in caplog.text


@pytest.mark.integration
def test_the_public_api_still_cannot_create_an_admin(db):
    with TestClient(create_app(make_settings(db), clock=lambda: NOW)) as client:
        refused = client.post(
            "/api/v1/auth/register", json={**register_body(email="x@example.com"), "role": "ADMIN"}
        )
        assert refused.status_code == 400
        assert refused.json()["code"] == "VALIDATION_ERROR"
        assert users(db) == []

        ordinary = client.post("/api/v1/auth/register", json=register_body(email="y@example.com"))
        assert ordinary.status_code == 201
        assert ordinary.json()["role"] == "CUSTOMER"
    assert [row["role"] for row in users(db)] == ["CUSTOMER"]
