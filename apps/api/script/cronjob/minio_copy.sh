#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

for env_name in staging prod; do
	if [ ! -f "$REPO_ROOT/.envs/$env_name/.env.minio" ]; then
		echo "Missing MinIO env file: .envs/$env_name/.env.minio"
		exit 1
	fi
done

echo "🪣 Copying staging MinIO objects into prod buckets without deleting prod objects..."
docker run --rm \
	--network host \
	--entrypoint /bin/sh \
	-v "$REPO_ROOT/.envs:/envs:ro" \
	minio/mc -c '
		set -eu
		set -a
		. /envs/staging/.env.minio
		STAGING_MINIO_PORT="$MINIO_PORT"
		STAGING_MINIO_ROOT_USER="$MINIO_ROOT_USER"
		STAGING_MINIO_ROOT_PASSWORD="$MINIO_ROOT_PASSWORD"
		. /envs/prod/.env.minio
		set +a

		mc alias set staging "http://127.0.0.1:$STAGING_MINIO_PORT" "$STAGING_MINIO_ROOT_USER" "$STAGING_MINIO_ROOT_PASSWORD" >/dev/null
		mc alias set prod "http://127.0.0.1:$MINIO_PORT" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
		mc mirror staging/public prod/public
		mc mirror staging/membership prod/membership
		echo "prod size/count after copy:"
		mc du prod
	'
