import os
import secrets
import socket
import subprocess
import time
from uuid import uuid4

import pytest


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    for name in list(os.environ):
        if name.upper().startswith(
            ("ORDER_", "INVENTORY_", "PAYMENT_", "NOTIFICATION_", "SMTP_", "MAIL_")
        ):
            monkeypatch.delenv(name, raising=False)
    for name in (
        "DATABASE_URL",
        "MIGRATION_DATABASE_URL",
        "DB_SCHEMA",
        "DB_SSL_MODE",
        "DB_SSL_CA_FILE",
        "BROKER_URL",
        "BROKER_SSL_CA_FILE",
        "BROKER_CONNECT_TIMEOUT_SECONDS",
        "BROKER_PUBLISH_TIMEOUT_SECONDS",
        "SERVICE_NAME",
        "HTTP_PORT",
        "HTTP_HOST",
        "CATALOG_BASE_URL",
        "ORDER_BASE_URL",
        "CATALOG_SERVICE_TOKEN",
        "SHIPPING_FEE_AMOUNT",
        "SHIPPING_ORIGIN_PROVINCE",
        "SHIPPING_FEE_SAME_PROVINCE",
        "SHIPPING_FEE_SAME_REGION",
        "SHIPPING_FEE_OTHER_REGION",
        "FREE_SHIPPING_MIN_SUBTOTAL",
        "CORS_ORIGINS",
        "HTTP_TIMEOUT_SECONDS",
        "HTTP_MAX_CONNECTIONS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_ENABLED", "false")
    monkeypatch.setenv("BROKER_ENABLED", "false")


def docker_run(container, arguments, env=None, attempts=3):
    """Start a disposable container, retrying: image pulls on CI fail now and then."""
    for attempt in range(1, attempts + 1):
        result = subprocess.run(
            ["docker", "run", "--detach", "--rm", "--name", container, *arguments],
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if result.returncode == 0 or attempt == attempts:
            return result
        subprocess.run(["docker", "rm", "--force", container], capture_output=True, timeout=30)
        time.sleep(5 * attempt)
    raise AssertionError("unreachable")


def docker_error(result):
    """Docker's own message (image pull, port, daemon); arguments with secrets are not in it."""
    lines = [line for line in result.stderr.strip().splitlines() if line.strip()]
    return lines[-1][:300] if lines else f"exit code {result.returncode}"


def pytest_addoption(parser):
    parser.addoption(
        "--run-postgres", action="store_true", help="Run isolated Docker PostgreSQL tests"
    )
    parser.addoption(
        "--run-rabbitmq", action="store_true", help="Run isolated Docker RabbitMQ tests"
    )


@pytest.fixture(scope="session")
def postgres_test(request):
    if not request.config.getoption("--run-postgres"):
        pytest.skip("Use --run-postgres to create an isolated, disposable test database")
    import asyncio

    import asyncpg

    container = "commerce-db-test-" + uuid4().hex[:12]
    password = secrets.token_urlsafe(24)
    result = docker_run(
        container,
        [
            "--publish",
            "127.0.0.1::5432",
            "--env",
            "POSTGRES_DB=commerce_test",
            "--env",
            "POSTGRES_USER=postgres",
            "--env",
            f"POSTGRES_PASSWORD={password}",
            "postgres:16",
        ],
    )
    if result.returncode:
        pytest.fail(
            "Unable to start PostgreSQL test container; check Docker daemon/image access: "
            + docker_error(result)
        )
    try:
        binding = subprocess.check_output(
            ["docker", "port", container, "5432/tcp"], text=True, timeout=10
        ).strip()
        port = int(binding.rsplit(":", 1)[1])

        async def wait_ready():
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                try:
                    connection = await asyncpg.connect(
                        host="127.0.0.1",
                        port=port,
                        database="commerce_test",
                        user="postgres",
                        password=password,
                        ssl=False,
                        timeout=2,
                    )
                    await connection.close()
                    return
                except (OSError, asyncpg.PostgresError):
                    await asyncio.sleep(0.2)
            raise RuntimeError("PostgreSQL test database startup timed out")

        asyncio.run(wait_ready())
        admin_url = f"postgresql+asyncpg://postgres:{password}@127.0.0.1:{port}/commerce_test"
        role_password = secrets.token_urlsafe(24) + "':\\probe"
        env = os.environ.copy()
        env.update(APP_ENV="test", TEST_ADMIN_DATABASE_URL=admin_url)
        for prefix in ("IDENTITY", "CATALOG", "INVENTORY", "ORDER", "PAYMENT", "NOTIFICATION"):
            for kind in ("RUNTIME", "MIGRATOR"):
                env[f"{prefix}_{kind}_PASSWORD"] = role_password
        yield {
            "admin_url": admin_url,
            "password": role_password,
            "port": port,
            "env": env,
            "container": container,
        }
    finally:
        subprocess.run(["docker", "stop", container], capture_output=True, timeout=30, check=False)


@pytest.fixture(scope="session")
def rabbitmq_test(request):
    if not request.config.getoption("--run-rabbitmq"):
        pytest.skip("Use --run-rabbitmq for disposable local RabbitMQ integration tests")
    import asyncio

    from commerce_backend_common.messaging import Broker
    from commerce_backend_common.settings import ServiceSettings

    container = "commerce-broker-test-" + uuid4().hex[:12]
    # Pick a loopback port once: Docker's auto-assigned host port may change on restart.
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        requested_port = reservation.getsockname()[1]
    password = secrets.token_hex(24)
    env = {**os.environ, "RABBITMQ_DEFAULT_PASS": password}
    try:
        result = docker_run(
            container,
            [
                "--publish",
                f"127.0.0.1:{requested_port}:5672",
                "--env",
                "RABBITMQ_DEFAULT_USER=commerce_test",
                "--env",
                "RABBITMQ_DEFAULT_PASS",
                "--env",
                "RABBITMQ_DEFAULT_VHOST=commerce_test",
                "rabbitmq:4-alpine",
            ],
            env=env,
        )
        if result.returncode:
            pytest.fail(
                "RabbitMQ test container could not start; check Docker/image access: "
                + docker_error(result)
            )
        binding = subprocess.check_output(
            ["docker", "port", container, "5672/tcp"], text=True, timeout=10
        ).strip()
        port = int(binding.rsplit(":", 1)[1])
        url = f"amqp://commerce_test:{password}@127.0.0.1:{port}/commerce_test"

        async def wait_ready():
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                settings = ServiceSettings(
                    service_name="broker-test",
                    http_port=3099,
                    broker_url=url,
                    broker_connect_timeout_seconds=1,
                )
                broker = Broker(settings, role="test-startup")
                try:
                    await broker.open()
                    return
                except Exception:
                    await asyncio.sleep(0.5)
                finally:
                    await broker.close()
            raise RuntimeError("RabbitMQ test startup timed out")

        asyncio.run(wait_ready())
        yield {"url": url, "container": container, "password": password}
    finally:
        subprocess.run(["docker", "stop", container], capture_output=True, timeout=30, check=False)


# Modules that derive other module-level values from NOW when they load (CUTOFF, default
# arguments). They issue no access tokens, so they keep the NOW of the start of the run.
KEEP_LOAD_TIME_NOW = {"test_identity_purge_sessions"}


@pytest.fixture(autouse=True, scope="module")
def fresh_identity_now(request):
    """Give each Identity test module a NOW taken when the module starts, not when it loaded.

    ``test_identity_auth_api.NOW`` is the frozen clock of the Identity tests and must stay close
    to real time: PyJWT checks token expiry against the real clock. All test modules load at the
    start of a run, so in a run longer than an access token's 15 minutes the tokens of later
    modules were already expired and the tests failed with 401. Modules read NOW at call time,
    so setting it here is enough; it is set back afterwards. Every module sharing that NOW is
    updated, not only the running one: tests also call helpers of other modules
    (``test_identity_google_api``), which read their own module's NOW.
    """
    import datetime as dt
    import sys

    auth = sys.modules.get("test_identity_auth_api")
    module = request.module
    if (
        auth is None
        or module.__name__ in KEEP_LOAD_TIME_NOW
        or getattr(module, "NOW", None) is not auth.NOW
    ):
        yield
        return
    previous = auth.NOW
    sharing = [
        loaded
        for loaded in list(sys.modules.values())
        # __dict__, not getattr: some loaded modules import lazily on attribute access.
        if getattr(loaded, "__dict__", {}).get("NOW") is previous
        and loaded.__name__ not in KEEP_LOAD_TIME_NOW
    ]
    fresh = dt.datetime.now(dt.UTC).replace(microsecond=0)
    for loaded in sharing:
        loaded.NOW = fresh
    try:
        yield
    finally:
        for loaded in sharing:
            loaded.NOW = previous
