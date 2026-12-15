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
ENV_FILE="$REPO_ROOT/.envs/$ENV_NAME/.env.minio"
BACKUP_PATH="$REPO_ROOT/storage/$ENV_NAME/backups/minio"
TIMESTAMP="$(date +%F_%H-%M-%S)"
BACKUP_DIR="${TIMESTAMP}_minio"
BACKUP_TAR="$BACKUP_PATH/${BACKUP_DIR}.tar.gz"

if [ ! -f "$ENV_FILE" ]; then
	echo "Missing MinIO env file: .envs/$ENV_NAME/.env.minio"
	exit 1
fi

mkdir -p "$BACKUP_PATH"
rm -rf "$BACKUP_PATH/$BACKUP_DIR"

echo "🪣 Running MinIO backup for environment: $ENV_NAME..."
docker run --rm \
	--network host \
	--entrypoint /bin/sh \
	--user "$(id -u):$(id -g)" \
	--env-file "$ENV_FILE" \
	-e MC_CONFIG_DIR=/tmp/.mc \
	-v "$BACKUP_PATH:/backup" \
	minio/mc -c '
		set -eu
		mc alias set source "http://127.0.0.1:${MINIO_PORT}" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
		mkdir -p "/backup/'"$BACKUP_DIR"'"
		mc ls source | while IFS= read -r line; do
			bucket=""
			for field in $line; do
				bucket="$field"
			done
			bucket="${bucket%/}"
			if [ -z "$bucket" ]; then
				continue
			fi
			mkdir -p "/backup/'"$BACKUP_DIR"'/$bucket"
			mc mirror --overwrite "source/$bucket" "/backup/'"$BACKUP_DIR"'/$bucket" >/dev/null
		done
	'

tar -C "$BACKUP_PATH" -czf "$BACKUP_TAR" "$BACKUP_DIR"
rm -rf "$BACKUP_PATH/$BACKUP_DIR"
ls -1t "$BACKUP_PATH"/*.tar.gz 2>/dev/null | tail -n +11 | xargs -r rm -f

echo "MinIO backup successfully created: ${BACKUP_TAR#$REPO_ROOT/}"
