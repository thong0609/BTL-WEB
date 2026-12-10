"""seed container (infra/compose.local.yaml): the local ADMIN, then scripts/seed_demo.py.

Runs only against the Docker Desktop database (host ``postgres``, database ``commerce_local``).
The ADMIN password comes from the generated infra/.local/local.env: this is a throwaway local
shop, unlike create-admin, which never takes a password from the environment (DEC-19).
Orders are placed only when the shop has none, so running it again adds nothing twice.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import seed_demo  # noqa: E402

from commerce_backend_common.database import Database  # noqa: E402
from commerce_backend_common.errors import ServiceError  # noqa: E402
from commerce_identity.auth_service import create_admin_user  # noqa: E402
from commerce_identity.db import SPEC  # noqa: E402
from commerce_identity.settings import Settings  # noqa: E402

LOCAL_HOST = "postgres"
LOCAL_DATABASE = "commerce_local"
ADMIN_NAME = "Quản trị viên (local)"


def local_settings() -> Settings:
    settings = Settings()
    url = make_url(settings.database_url.get_secret_value()) if settings.database_url else None
    if url is None or url.host != LOCAL_HOST or url.database != LOCAL_DATABASE:
        raise SystemExit("seed_local only runs against the Docker Desktop database; stopped.")
    return settings


async def ensure_admin(settings: Settings, email: str, password: str) -> bool:
    database = Database(settings, SPEC)
    try:
        async with database.session() as session:
            await create_admin_user(session, email=email, full_name=ADMIN_NAME, password=password)
        return True
    except ServiceError as error:
        if error.status == 409:
            return False
        raise
    finally:
        await database.close()


def main() -> int:
    settings = local_settings()
    email = os.environ["SEED_ADMIN_EMAIL"].strip().lower()
    password = os.environ["SEED_ADMIN_PASSWORD"]
    created = asyncio.run(ensure_admin(settings, email, password))
    print(f"ADMIN {email}: {'created' if created else 'already exists'}")

    urls = seed_demo.Urls(
        identity="http://identity-service:3001",
        catalog="http://catalog-service:3002",
        inventory="http://inventory-service:3003",
        order="http://order-service:3004",
    )
    api = seed_demo.Api(urls)
    try:
        admin = api.login(email, password)
        _, orders = api.call(
            "GET", f"{urls.order}/api/v1/admin/orders", admin, params={"pageSize": 1}
        )
        with_orders = int(orders["total"]) == 0
        if not with_orders:
            print("The shop already has orders; no demo orders added.")
        report = seed_demo.run(
            api,
            email,
            password,
            with_orders=with_orders,
            accounts_file=Path(os.environ.get("SEED_ACCOUNTS_FILE", seed_demo.ACCOUNTS_FILE)),
        )
    except seed_demo.SeedError as exc:
        print(f"Seed stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        api.close()
    done = ", ".join(f"{n} {kind}" for kind, n in report.created.items()) or "nothing new"
    print(f"Seed done: created {done}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
