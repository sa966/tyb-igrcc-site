#!/bin/bash

set -euo pipefail

ENV_NAME="${1:-${ENV:-dev}}"
ALLOWED_ENV_NAMES=" dev staging prod local "

case "$ALLOWED_ENV_NAMES" in
	*" $ENV_NAME "*) ;;
	*)
		echo "Invalid env '$ENV_NAME'. Use env=dev|staging|prod|local"
		exit 1
		;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PROJECT_NAME="$(basename "$REPO_ROOT" | tr '[:upper:]' '[:lower:]')"
BACKUP_PATH="$REPO_ROOT/storage/$ENV_NAME/backups/redis"
TIMESTAMP="$(date +%F_%H-%M-%S)"
BACKUP_FILE="$BACKUP_PATH/${TIMESTAMP}_redis.rdb"
CONTAINER_TMP="/tmp/${TIMESTAMP}_redis.rdb"

mkdir -p "$BACKUP_PATH"

REDIS_CONTAINER="$(docker compose -p "$PROJECT_NAME-$ENV_NAME" ps -q redis)"
if [ -z "$REDIS_CONTAINER" ]; then
	echo "Redis container not running. Start it with: make $ENV_NAME"
	exit 1
fi

echo "🔴 Running Redis backup for environment: $ENV_NAME..."
docker exec -e REDIS_BACKUP_TMP="$CONTAINER_TMP" "$REDIS_CONTAINER" sh -lc '
	set -e
	REDISCLI_AUTH="${REDIS_PASSWORD:-}" redis-cli -h 127.0.0.1 -p 6379 --rdb "$REDIS_BACKUP_TMP" >/dev/null 2>&1
'
docker cp "$REDIS_CONTAINER:$CONTAINER_TMP" "$BACKUP_FILE"
docker exec "$REDIS_CONTAINER" rm -f "$CONTAINER_TMP" >/dev/null

ls -1t "$BACKUP_PATH"/*.rdb 2>/dev/null | tail -n +11 | xargs -r rm -f

echo "Redis backup successfully created: ${BACKUP_FILE#$REPO_ROOT/}"
