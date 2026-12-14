"""The Docker Desktop stack: generated secrets, the local bootstrap target, the compose file."""

import base64
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.serialization import load_pem_private_key

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import database  # noqa: E402
import local_docker  # noqa: E402
from local_stack import SetupError  # noqa: E402

PASSWORDS = "x" * 24


def test_init_writes_single_line_secrets_once(tmp_path):
    path = tmp_path / "local.env"
    assert local_docker.init(path) is True
    first = path.read_text(encoding="utf-8")
    values = local_docker.read_env(path)

    assert set(values) == set(local_docker.generate_values()) | set(local_docker.GOOGLE_KEYS)
    assert all(values[k] == "" for k in local_docker.GOOGLE_KEYS)  # Google is opt-in
    generated = {k: v for k, v in values.items() if k not in local_docker.GOOGLE_KEYS}
    assert all("\n" not in v and v for v in generated.values())
    assert len(base64.urlsafe_b64decode(values["OAUTH_COOKIE_SECRET"])) == 32
    assert len({values[t] for t in local_docker.TOKENS}) == len(local_docker.TOKENS)
    pem = values["JWT_PRIVATE_KEY_PEM"].replace("\\n", "\n").encode()
    assert load_pem_private_key(pem, password=None).key_size == 2048

    assert local_docker.init(path) is False  # the database volume keeps the old passwords
    assert path.read_text(encoding="utf-8") == first


def test_init_adds_new_keys_to_an_older_env_file_and_keeps_the_rest(tmp_path):
    path = tmp_path / "local.env"
    old = {k: v for k, v in local_docker.generate_values().items() if k != "OAUTH_COOKIE_SECRET"}
    path.write_text(local_docker.render_env(old), encoding="utf-8")
    assert local_docker.init(path) is False
    values = local_docker.read_env(path)
    assert {k: values[k] for k in old} == old
    assert len(base64.urlsafe_b64decode(values["OAUTH_COOKIE_SECRET"])) == 32
    assert values["GOOGLE_CLIENT_ID"] == ""
    before = path.read_text(encoding="utf-8")
    local_docker.init(path)
    assert path.read_text(encoding="utf-8") == before  # nothing appended twice


def test_half_a_google_client_is_refused_before_starting():
    local_docker.check_google({})
    local_docker.check_google({"GOOGLE_CLIENT_ID": "id", "GOOGLE_CLIENT_SECRET": "secret"})
    with pytest.raises(SetupError, match="GOOGLE_CLIENT_SECRET"):
        local_docker.check_google({"GOOGLE_CLIENT_ID": "id", "GOOGLE_CLIENT_SECRET": " "})


def test_init_refuses_an_incomplete_env_file(tmp_path):
    path = tmp_path / "local.env"
    path.write_text("POSTGRES_PASSWORD='abc'\n", encoding="utf-8")
    with pytest.raises(SetupError, match="lacks"):
        local_docker.init(path)


def test_reset_needs_apply():
    with pytest.raises(SetupError, match="--apply"):
        local_docker.manage("reset")


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        (f"postgresql+asyncpg://postgres:{PASSWORDS}@postgres:5432/commerce_local", True),
        (f"postgresql+asyncpg://postgres:{PASSWORDS}@127.0.0.1:55432/commerce_local", True),
        (f"postgresql+asyncpg://postgres:{PASSWORDS}@postgres:5432/postgres", False),
        (f"postgresql+asyncpg://postgres:{PASSWORDS}@db.abc.supabase.co/commerce_local", False),
    ],
)
def test_local_bootstrap_only_targets_the_local_container(monkeypatch, url, ok):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("LOCAL_ADMIN_DATABASE_URL", url)
    monkeypatch.delenv("BOOTSTRAP_SSL_MODE", raising=False)
    if ok:
        parsed, tls = database.bootstrap_target("local")
        assert parsed.database == "commerce_local"
        assert tls is not False  # always TLS
    else:
        with pytest.raises(ValueError):
            database.bootstrap_target("local")


def test_local_bootstrap_refuses_plain_tcp(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv(
        "LOCAL_ADMIN_DATABASE_URL",
        f"postgresql+asyncpg://postgres:{PASSWORDS}@postgres:5432/commerce_local",
    )
    monkeypatch.setenv("BOOTSTRAP_SSL_MODE", "disable")
    with pytest.raises(ValueError, match="SSL"):
        database.bootstrap_target("local")


needs_docker = pytest.mark.skipif(not shutil.which("docker"), reason="docker is not installed")


def rendered_compose(tmp_path: Path) -> tuple[dict, dict[str, str]]:
    values = local_docker.generate_values()
    env = tmp_path / "local.env"
    env.write_text(local_docker.render_env(values), encoding="utf-8")
    result = subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "infra/compose.local.yaml")]
        + ["--env-file", str(env), "--profile", "seed", "config", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout), values


@needs_docker
def test_compose_wires_matching_service_tokens(tmp_path):
    compose, values = rendered_compose(tmp_path)
    env = {name: svc.get("environment", {}) for name, svc in compose["services"].items()}
    assert env["order-service"]["INVENTORY_SERVICE_TOKEN"] == values["INVENTORY_ORDER_TOKEN"]
    assert env["inventory-service"]["INVENTORY_ORDER_TOKEN"] == values["INVENTORY_ORDER_TOKEN"]
    assert env["catalog-service"]["INVENTORY_SERVICE_TOKEN"] == values["INVENTORY_CATALOG_TOKEN"]
    assert env["inventory-service"]["INVENTORY_CATALOG_TOKEN"] == values["INVENTORY_CATALOG_TOKEN"]
    assert env["order-service"]["PAYMENT_SERVICE_TOKEN"] == values["PAYMENT_INTERNAL_TOKEN"]
    assert env["payment-service"]["INTERNAL_SERVICE_TOKEN"] == values["PAYMENT_INTERNAL_TOKEN"]
    assert env["identity-service"]["JWT_PRIVATE_KEY_PEM"] == values["JWT_PRIVATE_KEY_PEM"]
    assert env["identity-service"]["OAUTH_COOKIE_SECRET"] == values["OAUTH_COOKIE_SECRET"]
    assert env["identity-service"]["GOOGLE_REDIRECT_URI"] == local_docker.GOOGLE_REDIRECT_URI
    for service in (
        "inventory-service",
        "order-service",
        "payment-service",
        "order-worker",
        "notification-worker",
    ):
        assert env[service]["BROKER_ENABLED"] == "true"
    assert env["notification-worker"]["SMTP_HOST"] == "mailpit"
    assert values["NOTIFICATION_RUNTIME_PASSWORD"] in env["notification-worker"]["DATABASE_URL"]
    assert (
        env["db-setup"]["NOTIFICATION_MIGRATOR_PASSWORD"]
        == values["NOTIFICATION_MIGRATOR_PASSWORD"]
    )
    assert env["catalog-service"]["BROKER_ENABLED"] == "false"
    for name, svc in compose["services"].items():
        for port in svc.get("ports", []):
            assert port["host_ip"] == "127.0.0.1", name  # never published on the LAN
