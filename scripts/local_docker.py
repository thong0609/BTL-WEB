"""The whole shop on Docker Desktop: its own PostgreSQL, RabbitMQ, services, web and demo data.

    uv run python scripts/dev.py local init      # generate infra/.local/local.env (secrets)
    uv run python scripts/dev.py local up        # build, start, migrate and seed
    uv run python scripts/dev.py local seed      # seed again (adds only what is missing)
    uv run python scripts/dev.py local status
    uv run python scripts/dev.py local down      # stop; data is kept
    uv run python scripts/dev.py local reset --apply   # stop and DELETE the local data

Nothing here talks to Supabase. Secrets live only in the ignored infra/.local/local.env.
"""

from __future__ import annotations

import base64
import json
import secrets
import shutil
import subprocess
from pathlib import Path

from local_stack import ROOT, SetupError

LOCAL = ROOT / "infra/.local"
ENV_FILE = LOCAL / "local.env"
OUTPUT = LOCAL / "local"
ACCOUNTS_FILE = OUTPUT / "seed-accounts.json"
COMPOSE_FILE = ROOT / "infra/compose.local.yaml"
PROJECT = "commerce-local"
ADMIN_EMAIL = "admin.demo@example.com"
ROLE_PREFIXES = ("identity", "catalog", "inventory", "order", "payment", "notification")
# Generated values that are not tied to data in the volumes: an env file from an older
# version gets them added instead of needing a reset.
ADDABLE = {
    "OAUTH_COOKIE_SECRET",
    # Roles of a service added later: bootstrap creates them with whatever is generated.
    "NOTIFICATION_RUNTIME_PASSWORD",
    "NOTIFICATION_MIGRATOR_PASSWORD",
}
# Filled in by the developer (Google Cloud console); empty means Google sign-in is off.
GOOGLE_KEYS = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = "http://localhost:3100/api/v1/auth/google/callback"
TOKENS = (
    "CATALOG_SERVICE_TOKEN",
    "INVENTORY_ORDER_TOKEN",
    "INVENTORY_CATALOG_TOKEN",
    "PAYMENT_INTERNAL_TOKEN",
)


def private_key_line() -> str:
    """A fresh RSA key as one line, line breaks written as the two characters \\n."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return pem.replace("\n", "\\n")


def generate_values() -> dict[str, str]:
    values = {
        "POSTGRES_PASSWORD": secrets.token_hex(24),
        "BROKER_PASSWORD": secrets.token_hex(24),
    }
    for prefix in ROLE_PREFIXES:
        for role in ("RUNTIME", "MIGRATOR"):
            values[f"{prefix.upper()}_{role}_PASSWORD"] = secrets.token_hex(24)
    for token in TOKENS:
        values[token] = secrets.token_hex(32)
    values["SEED_ADMIN_EMAIL"] = ADMIN_EMAIL
    values["SEED_ADMIN_PASSWORD"] = "Admin-" + secrets.token_hex(8)
    values["JWT_PRIVATE_KEY_PEM"] = private_key_line()
    # Encrypts the short-lived Google sign-in cookies: base64url of 32 random bytes.
    values["OAUTH_COOKIE_SECRET"] = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    return values


def render_env(values: dict[str, str]) -> str:
    lines = ["# Docker Desktop stack secrets (scripts/local_docker.py). Never commit this file.\n"]
    for key, value in values.items():
        if "\n" in value or "\r" in value or "'" in value:
            raise SetupError("Generated values must be single-line and unquoted")
        # Single quotes: Compose keeps the value literally (the PEM's \n stays two characters).
        lines.append(f"{key}='{value}'\n")
    return "".join(lines)


def read_env(path: Path = ENV_FILE) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value.strip("'")
    return values


GOOGLE_HELP = f"""
# Google sign-in (optional). Create an OAuth client of type "Web application" in the Google
# Cloud console, add the redirect URI {GOOGLE_REDIRECT_URI}
# and paste its ID and secret below, then run local up again. Empty: Google sign-in is off.
GOOGLE_CLIENT_ID=''
GOOGLE_CLIENT_SECRET=''
"""


def init(path: Path = ENV_FILE) -> bool:
    """Create the env file once. Returns False when it already exists. Existing values are
    kept (the database volume was created with those passwords); values added by a newer
    version that hold no data, such as the Google cookie key, are appended."""
    if path.exists():
        existing = read_env(path)
        fresh = generate_values()
        missing = set(fresh) - set(existing)
        if missing - ADDABLE:
            raise SetupError(
                f"{path.name} lacks {', '.join(sorted(missing - ADDABLE))}; "
                "run local reset --apply, delete it and init again"
            )
        extra = render_env({k: fresh[k] for k in sorted(missing)}).split("\n", 1)[1]
        if not set(GOOGLE_KEYS) <= set(existing):
            extra += GOOGLE_HELP
        if extra.strip():
            text = path.read_text(encoding="utf-8")
            path.write_text(text.rstrip("\n") + "\n" + extra, encoding="utf-8", newline="\n")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_env(generate_values()) + GOOGLE_HELP, encoding="utf-8", newline="\n")
    return True


def check_google(values: dict[str, str]) -> None:
    """Identity refuses to start with only half of the Google client configured."""
    filled = [key for key in GOOGLE_KEYS if values.get(key, "").strip()]
    if len(filled) == 1:
        missing = next(key for key in GOOGLE_KEYS if key not in filled)
        raise SetupError(
            f"{ENV_FILE.name} has {filled[0]} but no {missing}; fill in both or neither"
        )


def compose_command(*args: str) -> list[str]:
    docker = shutil.which("docker")
    if not docker:
        raise SetupError("docker is not on PATH; start Docker Desktop first")
    return [
        docker,
        "compose",
        "--project-name",
        PROJECT,
        "--file",
        str(COMPOSE_FILE),
        "--env-file",
        str(ENV_FILE),
        *args,
    ]


def compose(*args: str) -> None:
    if not ENV_FILE.exists():
        raise SetupError("Run local init first")
    if subprocess.run(compose_command(*args), cwd=ROOT).returncode != 0:
        raise SetupError(f"docker compose {args[0]} failed; see the output above")


def summary() -> None:
    values = read_env()
    print("\nShop:      http://localhost:3100")
    print("Gateway:   http://localhost:3000")
    if values.get("SMTP_HOST", "mailpit") != "mailpit":
        print(f"Email:     sent for real through {values['SMTP_HOST']}")
    else:
        print("Email:     http://localhost:8025 (Mailpit: every order email lands here)")
    print("RabbitMQ:  http://localhost:15673 (user commerce_local, password BROKER_PASSWORD)")
    print("Postgres:  127.0.0.1:55432 db commerce_local (user postgres, POSTGRES_PASSWORD)")
    print(f"ADMIN:     {values['SEED_ADMIN_EMAIL']}  (password: SEED_ADMIN_PASSWORD in {ENV_FILE})")
    if values.get("GOOGLE_CLIENT_ID") and values.get("GOOGLE_CLIENT_SECRET"):
        print("Google:    on (redirect URI " + GOOGLE_REDIRECT_URI + ")")
    else:
        print(f"Google:    off; set GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET in {ENV_FILE}")
    if ACCOUNTS_FILE.is_file():
        customers = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8")).get("customers", [])
        print(f"Customers: {len(customers)} accounts, passwords in {ACCOUNTS_FILE}")


def manage(operation: str, *, apply: bool = False) -> None:
    if operation == "init":
        print("Created" if init() else "Kept existing", ENV_FILE)
    elif operation == "up":
        print("Created" if init() else "Using", ENV_FILE)
        check_google(read_env())
        OUTPUT.mkdir(parents=True, exist_ok=True)
        compose("up", "--detach", "--build", "--wait", "--wait-timeout", "300")
        compose("run", "--rm", "seed")
        summary()
    elif operation == "seed":
        OUTPUT.mkdir(parents=True, exist_ok=True)
        compose("run", "--rm", "seed")
        summary()
    elif operation == "status":
        compose("ps", "--all")
    elif operation == "down":
        compose("down")
    elif operation == "reset":
        if not apply:
            raise SetupError("reset deletes the local database and queues; add --apply")
        compose("down", "--volumes")
        ACCOUNTS_FILE.unlink(missing_ok=True)
        print("Local data deleted; local up starts again from an empty shop.")
    else:
        raise SetupError(f"Unknown operation {operation}")
