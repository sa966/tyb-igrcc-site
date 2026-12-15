#!/bin/bash

set -euo pipefail

ENV_NAME=${1:-local}
PROJECT_NAME=$(basename "$(pwd)" | tr '[:upper:]' '[:lower:]')

for env_file in .envs/$ENV_NAME/.env.*; do
  if [ -f "$env_file" ]; then
    set -a
    source "$env_file"
    set +a
  fi
done

DB_HOST=${DB_HOST:-database}
DB_USER=${DB_USER:-postgres}
DB_NAME=${DB_NAME:-golfapp}

echo "🔁 Backfilling tournament registration roles for environment: $ENV_NAME"

docker compose -p "$PROJECT_NAME-$ENV_NAME" exec -T "$DB_HOST" psql -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" <<'SQL'
INSERT INTO tournament_registration_roles (
  registration_id, tournament_id, account_id, role, is_active
)
SELECT
  tr.id,
  tr.tournament_id,
  tr.account_id,
  COALESCE(tr.registration_role, 'player'),
  true
FROM tournament_registrations tr
ON CONFLICT (registration_id, role)
DO UPDATE SET
  is_active = true,
  updated_at = NOW();
SQL

echo "✅ Backfill completed."
