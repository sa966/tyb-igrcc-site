#!/bin/bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

inventory_env() {
	local env_name="$1"
	local env_file="$REPO_ROOT/.envs/$env_name/.env.minio"

	if [ ! -f "$env_file" ]; then
		echo "Missing MinIO env file: .envs/$env_name/.env.minio"
		exit 1
	fi

	echo "🪣 ${env_name^} MinIO inventory..."
	docker run --rm \
		--network host \
		--entrypoint /bin/sh \
		--env-file "$env_file" \
		minio/mc -c '
			set -eu
			mc alias set target "http://127.0.0.1:${MINIO_PORT}" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
			echo "'"$env_name"' buckets:"
			mc ls target
			echo "'"$env_name"' size/count:"
			mc du target
		'
}

if [ "$#" -gt 0 ]; then
	for env_name in "$@"; do
		inventory_env "$env_name"
	done
else
	inventory_env staging
	inventory_env prod
fi
