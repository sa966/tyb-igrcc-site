#!/bin/bash

set -e

# Use ENV environment variable with default fallback
ENV=${ENV:-dev}
DB_BACKUP_PATH="/app/storage/$ENV/backups"

mkdir -p "$DB_BACKUP_PATH"
BACKUP_FILE="$DB_BACKUP_PATH/$(date +%F_%T)_backup.sql"
BACKUP_STATE_FILE="/tmp/backup_cron_last_run_epoch"

get_backup_settings() {
	if [ -z "$DB_HOST" ] || [ -z "$DB_PORT" ] || [ -z "$DB_USER" ] || [ -z "$DB_NAME" ]; then
		echo "true|24"
		return
	fi

	local settings_row
	settings_row=$(PGPASSWORD="$DB_PASSWORD" psql \
		-h "$DB_HOST" -p "$DB_PORT" \
		-U "$DB_USER" \
		-d "$DB_NAME" \
		-tA -c "SELECT COALESCE((setting_value->'cronjobs'->>'backup_enabled'),'true') || '|' || COALESCE((setting_value->'cronjobs'->>'backup_interval_hours'),'24') FROM settings WHERE entity_type='system' AND setting_key='system_settings' AND entity_id IS NULL ORDER BY updated_at DESC, created_at DESC LIMIT 1;" 2>/dev/null || echo "true|24")

	settings_row=$(echo "$settings_row" | tr -d '[:space:]')
	echo "$settings_row"
}

backup_database() {
	local tmp_backup_file
	tmp_backup_file="$(mktemp "$DB_BACKUP_PATH/.backup.XXXXXX.sql")"

	if PGPASSWORD="$DB_PASSWORD" pg_dump \
		-h "$DB_HOST" -p "$DB_PORT" \
		-U "$DB_USER" \
		-d "$DB_NAME" \
		-F p >"$tmp_backup_file" && [ -s "$tmp_backup_file" ]; then
		mv "$tmp_backup_file" "$BACKUP_FILE"
		echo "Backup successfully created: $BACKUP_FILE"
	else
		status=$?
		rm -f "$tmp_backup_file"
		echo "Backup failed"
		return "$status"
	fi
}

cleanup_old_backups() {
	# Remove empty artifacts from failed runs, then keep the 10 most recent dumps.
	find "$DB_BACKUP_PATH" -maxdepth 1 -type f -name '*.sql' -size 0 -delete
	ls -1t "$DB_BACKUP_PATH"/*.sql 2>/dev/null | tail -n +11 | xargs -r rm -f
}

BACKUP_SETTINGS="$(get_backup_settings)"
BACKUP_ENABLED="$(echo "$BACKUP_SETTINGS" | cut -d'|' -f1)"
BACKUP_INTERVAL_HOURS="$(echo "$BACKUP_SETTINGS" | cut -d'|' -f2)"

if [ "$BACKUP_ENABLED" = "false" ] || [ "$BACKUP_ENABLED" = "0" ]; then
	echo "Backup cronjob is disabled in system settings. Skipping."
	exit 0
fi

if ! [[ "$BACKUP_INTERVAL_HOURS" =~ ^[0-9]+$ ]]; then
	BACKUP_INTERVAL_HOURS=24
fi

if [ -f "$BACKUP_STATE_FILE" ] && [ "$BACKUP_INTERVAL_HOURS" -gt 0 ]; then
	LAST_RUN_EPOCH="$(cat "$BACKUP_STATE_FILE" 2>/dev/null || echo 0)"
	NOW_EPOCH="$(date +%s)"
	MIN_NEXT_RUN=$((LAST_RUN_EPOCH + (BACKUP_INTERVAL_HOURS * 3600)))
	if [ "$NOW_EPOCH" -lt "$MIN_NEXT_RUN" ]; then
		echo "Backup cronjob skipped by interval guard (interval=${BACKUP_INTERVAL_HOURS}h)."
		exit 0
	fi
fi

backup_database
cleanup_old_backups
date +%s > "$BACKUP_STATE_FILE"
