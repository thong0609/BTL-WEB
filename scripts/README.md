# Development scripts

Use `dev.ps1` on PowerShell or `uv run --locked --all-packages python scripts/dev.py` from the repo root. Commands include run/worker/lint/typecheck/test/build, broker diagnostics and infra dev/test lifecycle. All paths resolve from the scripts directory. See [step 6](../docs/development/SETUP-STEP-6.md) for verified commands, local RabbitMQ defaults, optional app containers and guarded test resets. Workers are always explicit.

`database.py` supports explicit bootstrap, upgrade/current/check/revision and runtime permission inspection. See [step 3](../docs/development/SETUP-STEP-3.md) for environment variables, target guards and apply flags. It never runs on API startup and does not contain credentials.

`broker.py` supports explicit check, topology --apply and smoke --apply for Inventory/Order/Payment. See [step 4](../docs/development/SETUP-STEP-4.md). It neither starts business consumers nor reads/writes PostgreSQL.

`smoke_web.py` starts isolated loopback Catalog/gateway/Next.js processes to verify the HTTP chain, rewrite headers/cookies and upstream outages. Run with `uv run --locked --all-packages python scripts/smoke_web.py` after installing frontend dependencies. It disables DB/broker, ignores backend dev env files and cleans up its own processes. See [step 5](../docs/development/SETUP-STEP-5.md).

`seed_demo.py` fills a dev database with a demo computer-accessories shop through the services' HTTP APIs: 6 categories, 24 products with stock and a picture each (`scripts/seed_images/`, original art drawn by `apps/web/tools/product-art.mjs`; products that already have a picture are left alone), 4 customers and, with `--with-orders`, 8 orders in every state. Dry run by default; `--apply` writes. Re-running only adds what is missing (orders excepted). It needs an existing ADMIN (password asked at a hidden prompt) and saves customer passwords to the ignored `infra/.local/seed-accounts.json`. See [the run guide](../docs/development/HUONG-DAN-CHAY-DU-AN.md), section 6.

`check_repository.py` checks tracked/unignored file paths, empty active credential fields in env templates and local Markdown links/fences. It rejects accidental local env/certificate/dependency files before reading them and reports filenames/line numbers only. Run `uv run --locked --all-packages python scripts/check_repository.py`; the backend CI job also runs it. See [step 7](../docs/development/SETUP-STEP-7.md) for CI and handoff status.

`local_docker.py` (`dev.py local init|up|seed|status|down|reset`) runs the whole shop on Docker Desktop from `infra/compose.local.yaml`: its own PostgreSQL 16 (TLS) and RabbitMQ, migrations, all services, workers and web, then the ADMIN and demo data (`infra/local/seed_local.py`). Secrets are generated into the ignored `infra/.local/local.env`; `reset --apply` deletes the local data. See [CHAY-BANG-DOCKER.md](../docs/development/CHAY-BANG-DOCKER.md).

`demo_sale.py` puts three demo products on sale so the crossed-out price can be shown (DEC-21 needs 30 days of price history, which fresh demo data lacks). It moves their price history 40 days back, then cuts the price through Catalog's own `change_price`. Run inside the Catalog container: `docker exec -i commerce-local-catalog-service-1 python - --apply < scripts/demo_sale.py` (dry run without `--apply`). It refuses any database host other than the local stack's.
