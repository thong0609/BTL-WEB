#!/bin/sh
# db-setup container (infra/compose.local.yaml). Every step is safe to run again.
set -eu

python scripts/database.py bootstrap --target local --apply

for pair in identity:commerce_identity catalog:commerce_catalog inventory:commerce_inventory \
    order:commerce_orders payment:commerce_payments notification:commerce_notifications; do
  prefix=${pair%%:*}
  schema=${pair#*:}
  password_var=$(echo "${prefix}_MIGRATOR_PASSWORD" | tr a-z A-Z)
  eval "password=\${$password_var}"
  SERVICE_NAME=$prefix-service DB_SCHEMA=$schema DATABASE_ENABLED=true \
    MIGRATION_DATABASE_URL="postgresql+asyncpg://${prefix}_migrator:${password}@postgres:5432/commerce_local" \
    python scripts/database.py upgrade --apply --service "$prefix-service"
done

for service in inventory-service payment-service order-service notification-service; do
  SERVICE_NAME=$service BROKER_ENABLED=true python scripts/broker.py topology --service "$service" --apply
done
echo "Local database and broker are ready."
