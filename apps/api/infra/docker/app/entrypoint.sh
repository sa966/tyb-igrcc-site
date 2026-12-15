#!/bin/bash

# cron starts jobs with an empty environment, so without this every job
# failed on missing DATABASE_URL/DB_USER. The container's environment is
# written to a root-only file at startup and each job sources it first.
CRON_ENV_FILE="/etc/cron.env"

BACKUP_SCRIPT_PATH="/usr/local/bin/backup.sh"
BACKUP_CRON="0 2 * * * . $CRON_ENV_FILE && ENV=$ENV /bin/bash $BACKUP_SCRIPT_PATH >> /var/log/cron.log 2>&1"

CLEANUP_PY_PATH="/app/script/cronjob/cleanup_expired_bookings.py"
CLEANUP_CRON="* * * * * cd /app && . $CRON_ENV_FILE && ENV=$ENV PYTHONPATH=/app /usr/local/bin/python3 $CLEANUP_PY_PATH >> /var/log/cron.log 2>&1"

REMINDER_PY_PATH="/app/script/cronjob/send_tee_time_reminders.py"
REMINDER_CRON="*/5 * * * * cd /app && . $CRON_ENV_FILE && ENV=$ENV PYTHONPATH=/app /usr/local/bin/python3 $REMINDER_PY_PATH >> /var/log/cron.log 2>&1"

TEE_TIME_GEN_PY_PATH="/app/script/cronjob/auto_generate_tee_times.py"
TEE_TIME_GEN_CRON="0 0 * * * cd /app && . $CRON_ENV_FILE && ENV=$ENV PYTHONPATH=/app /usr/local/bin/python3 $TEE_TIME_GEN_PY_PATH >> /var/log/cron.log 2>&1"

# ---- Timezone setup ----
	if [ -n "$TZ" ]; then
		echo "🕒 Setting container timezone to $TZ"
		ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone
	fi

# ---- Cron setup ----
if [[ "$ENV" == "prod" || "$ENV" == "staging" ]]; then
	echo "✅ Production environment detected. Setting up cron job..."

	export -p | grep -vE '^declare -x (HOME|PWD|OLDPWD|SHLVL|_)=' > "$CRON_ENV_FILE"
	chmod 600 "$CRON_ENV_FILE"

	echo "⏱ Starting cron service..."
	service cron start

	echo "🛠 Setting up backup cron job..."
	(
		echo "SHELL=/bin/bash"
		crontab -l 2>/dev/null | grep -v '^SHELL=' | grep -v "$BACKUP_SCRIPT_PATH" | grep -v "$CLEANUP_PY_PATH" | grep -v "$REMINDER_PY_PATH" | grep -v "$TEE_TIME_GEN_PY_PATH"
		echo "$BACKUP_CRON"
		echo "$CLEANUP_CRON"
		echo "$REMINDER_CRON"
		echo "$TEE_TIME_GEN_CRON"
	) | crontab -

	if [ $? -eq 0 ]; then
		echo "✅ Backup cron job set. Runs daily at 2 AM."
		echo "✅ Cleanup cron job set. Runs every minute."
		echo "✅ Tee time reminders cron job set. Runs every 5 minutes."
		echo "✅ Tee time auto-generation cron job set. Runs daily at midnight."
	else
		echo "❌ Failed to set cron jobs."
	fi
else
	echo "⚙️  Non-production environment detected. Skipping cron setup."
fi

# ---- Client IP behind the reverse proxy ----
# The host's reverse proxy (nginx for staging.tybigrcc.ng etc.)
# reaches us through the published port, so every request arrives from the
# Docker bridge gateway and request.client.host would be that gateway for
# everyone (breaking per-IP rate limits and audit IPs). uvicorn rewrites the
# client IP from X-Forwarded-For / X-Forwarded-Proto, but only for
# connections from FORWARDED_ALLOW_IPS.
#
# docker-compose publishes "${APP_PORT}:8000" on all host interfaces, so the
# app port may be reachable directly from the internet: trusting "*" would let
# anyone spoof their IP with an X-Forwarded-For header. Default: trust only
# the container's default gateway (the Docker bridge; host-local processes
# such as nginx reach the published port from there, while direct external
# traffic keeps its real source IP and is not trusted). Set
# FORWARDED_ALLOW_IPS (comma-separated IPs/CIDRs) in .env.app to override,
# e.g. when the proxy runs in another container/host. Never use "*" unless
# the port is bound to 127.0.0.1 or firewalled.
detect_gateway() {
	# Default route's gateway from /proc/net/route (little-endian hex);
	# plain bash, since the slim image's awk (mawk) has no strtonum.
	local iface dest gw _
	while read -r iface dest gw _; do
		if [[ "$dest" == "00000000" && "$gw" != "00000000" && ${#gw} -eq 8 ]]; then
			printf '%d.%d.%d.%d\n' "$((16#${gw:6:2}))" "$((16#${gw:4:2}))" "$((16#${gw:2:2}))" "$((16#${gw:0:2}))"
			return
		fi
	done < "${1:-/proc/net/route}" 2>/dev/null
}
if [ -z "$FORWARDED_ALLOW_IPS" ]; then
	FORWARDED_ALLOW_IPS="$(detect_gateway)"
	FORWARDED_ALLOW_IPS="${FORWARDED_ALLOW_IPS:-127.0.0.1}"
fi
export FORWARDED_ALLOW_IPS
PROXY_ARGS=(--proxy-headers --forwarded-allow-ips "$FORWARDED_ALLOW_IPS")
echo "🔐 Trusting proxy headers from: $FORWARDED_ALLOW_IPS"

echo "🚀 Starting the application..."
if [[ "$ENV" == "local" || "$ENV" == "dev" ]]; then
	APP_WORKERS="${APP_WORKERS:-1}"
	MAX_REQ="${UVICORN_LIMIT_MAX_REQUESTS:-10000}"
	KEEP_ALIVE="${UVICORN_TIMEOUT_KEEP_ALIVE:-60}"
	GRACEFUL="${UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN:-5}"
	echo "🔁 Running in development mode with --reload (workers=${APP_WORKERS}, max_requests=${MAX_REQ})"
	exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers "$APP_WORKERS" \
		--timeout-keep-alive "$KEEP_ALIVE" --timeout-graceful-shutdown "$GRACEFUL" \
		--limit-max-requests "$MAX_REQ" "${PROXY_ARGS[@]}" --reload
elif [[ "$ENV" == "staging" ]]; then
	APP_WORKERS="${APP_WORKERS:-4}"
	MAX_REQ="${UVICORN_LIMIT_MAX_REQUESTS:-100000}"
	KEEP_ALIVE="${UVICORN_TIMEOUT_KEEP_ALIVE:-60}"
	GRACEFUL="${UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN:-120}"
	# Heavy exports (members PDF) starve the health check on a small box; 5 s default killed workers mid-request.
	HEALTHCHECK="${UVICORN_TIMEOUT_WORKER_HEALTHCHECK:-60}"
	echo "🧪 Running in staging mode (workers=${APP_WORKERS}, max_requests=${MAX_REQ}, reload=off)"
	exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers "$APP_WORKERS" \
		--timeout-keep-alive "$KEEP_ALIVE" --timeout-graceful-shutdown "$GRACEFUL" \
		--timeout-worker-healthcheck "$HEALTHCHECK" \
		--limit-max-requests "$MAX_REQ" "${PROXY_ARGS[@]}"
else
	APP_WORKERS="${APP_WORKERS:-4}"
	MAX_REQ="${UVICORN_LIMIT_MAX_REQUESTS:-100000}"
	KEEP_ALIVE="${UVICORN_TIMEOUT_KEEP_ALIVE:-60}"
	GRACEFUL="${UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN:-300}"
	# Heavy exports (members PDF) starve the health check on a small box; 5 s default killed workers mid-request.
	HEALTHCHECK="${UVICORN_TIMEOUT_WORKER_HEALTHCHECK:-60}"
	echo "🏭 Running in production mode (workers=${APP_WORKERS}, max_requests=${MAX_REQ})"
	exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers "$APP_WORKERS" \
		--timeout-keep-alive "$KEEP_ALIVE" --timeout-graceful-shutdown "$GRACEFUL" \
		--timeout-worker-healthcheck "$HEALTHCHECK" \
		--limit-max-requests "$MAX_REQ" "${PROXY_ARGS[@]}"
fi
