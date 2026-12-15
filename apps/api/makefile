ALLOWED_ENV_NAMES = dev staging prod local
PROJECT_NAME := $(shell echo $(notdir $(CURDIR)) | tr '[:upper:]' '[:lower:]')
ENV_NAME ?= $(if $(env),$(env),$(if $(ENV),$(ENV),local))
ATLAS_CONFIG=file://config/atlas/atlas.hcl
MIGRATION_IMAGE ?= $(PROJECT_NAME)

define LOAD_ENV
	set -a; \
	ENV_NAME=$(1); \
	DUMP_ENV=$$( [ "$$ENV_NAME" = "staging" ] && echo "dev" || echo "$$ENV_NAME" ); \
	PROJECT_NAME=$(PROJECT_NAME); \
	export DUMP_ENV; \
	for f in .envs/$$ENV_NAME/.env.*; do \
		case "$$f" in *.example) continue ;; esac; \
		if [ -f "$$f" ]; then \
			echo "📥 Loading env file: $$f"; \
			while IFS= read -r line; do \
				case "$$line" in \
					\#*|'') continue ;; \
					[A-Za-z_]*=*) eval "export $$line" ;; \
				esac; \
			done < "$$f"; \
		fi; \
	done; \
	set +a
endef

define COMPOSE_UP
	$(call LOAD_ENV,$(1)); \
	if [ "$$ENV_NAME" = "prod" ] || [ "$$ENV_NAME" = "staging" ]; then \
		ENV=$$ENV_NAME docker compose -p $(PROJECT_NAME)-$$ENV_NAME --profile prod up --build --force-recreate -d; \
	else \
		ENV=$$ENV_NAME docker compose -p $(PROJECT_NAME)-$$ENV_NAME up --build -d; \
	fi; \
	docker image prune -f
endef

.PHONY: $(ALLOWED_ENV_NAMES) stop help logs logs-% migration migrate diff init-migration \
        k8s-describe k8s-logs k8s-exec k8s-restart k8s-events \
        grpc-generate test test-inference seed proto npm \
        backup backup-db backup-redis backup-minio \
        generate-tee-times cleanup-bookings send-reminders \
        security-static security-sast security-sca security-ci \
        preflight-prod ci-release-gate backfill-registration-roles \
        redis-host-tune clear-tournament-scores migration-report \
        migration-report-paystack migration-review-files \
        migration-review-enhance migration-review-finalize \
        migration-apply-dry-run migration-apply migration-applied-report \
        minio-inventory minio-copy redeploy-app

$(ALLOWED_ENV_NAMES):
	@echo "🔧 Starting environment: $@"
	@$(call COMPOSE_UP,$@)

# Code deploy with only a few seconds of downtime: build the image while the
# running app keeps serving, then recreate just the app container (database,
# redis and minio keep running). Run `make migrate` after when there are
# migrations. Usage: make redeploy-app env=prod PROJECT_NAME=...
redeploy-app:
	@ENV_NAME=$(ENV_NAME); \
	$(call LOAD_ENV,$$ENV_NAME); \
	echo "🧹 Reclaiming old Docker build cache and dangling images..."; \
	docker builder prune -f --filter until=72h >/dev/null 2>&1 || true; \
	docker image prune -f >/dev/null 2>&1 || true; \
	echo "🔁 Building the app image for $$ENV_NAME (current app keeps serving)..."; \
	ENV=$$ENV_NAME docker compose -p $(PROJECT_NAME)-$$ENV_NAME --profile prod build app && \
	echo "🔄 Swapping the app container only..." && \
	ENV=$$ENV_NAME docker compose -p $(PROJECT_NAME)-$$ENV_NAME --profile prod up -d --no-deps --force-recreate app

test:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	ENV=$$ENV_NAME docker exec -i $$CONTAINER_ID sh -lc 'PYTHONPATH=/app pytest -n auto --dist=loadscope'

test-verbose:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	ENV=$$ENV_NAME docker exec -i $$CONTAINER_ID sh -lc 'PYTHONPATH=/app pytest -v --tb=short -n auto --dist=loadscope'

%:
	$(MAKE) --no-print-directory help

up:
	@ENV_NAME=$(ENV_NAME); \
	echo "🔧 Starting environment: $$ENV_NAME"; \
	$(call COMPOSE_UP,$(ENV_NAME))

down:
	@ENV_NAME=$(ENV_NAME); \
	if [ "$$ENV_NAME" = "dev" ]; then \
		VOLUME_FLAG=$${v:-v}; \
	else \
		VOLUME_FLAG=$${v:-}; \
	fi; \
	if [ "$$VOLUME_FLAG" = "v" ]; then \
		echo "🛑 Stopping environment: $$ENV_NAME (with volumes)"; \
		docker compose -p $(PROJECT_NAME)-$$ENV_NAME down -v; \
	else \
		echo "🛑 Stopping environment: $$ENV_NAME"; \
		docker compose -p $(PROJECT_NAME)-$$ENV_NAME down; \
	fi

logs:
	@ENV_NAME=$(ENV_NAME); \
	TAIL=$${tail:-100}; \
	docker compose -p $(PROJECT_NAME)-$$ENV_NAME logs --tail=$$TAIL -f

logs-%:
	@ENV_NAME=$(ENV_NAME); \
	TAIL=$${tail:-100}; \
	docker compose -p $(PROJECT_NAME)-$$ENV_NAME logs --tail=$$TAIL -f $*

exec-%:
	@ENV_NAME=$(ENV_NAME); \
	CONTAINER_NAME=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q $*); \
	if [ -z "$$CONTAINER_NAME" ]; then \
		echo "❌ No container found for service: $*"; \
	else \
		echo "💻 Executing into container $$CONTAINER_NAME..."; \
		docker exec -it $$CONTAINER_NAME bash || docker exec -it $$CONTAINER_NAME /bin/bash || docker exec -it $$CONTAINER_NAME /bin/sh; \
	fi

restart-%:
	@ENV_NAME=$(ENV_NAME); \
	CONTAINER_NAME=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q $*); \
	if [ -z "$$CONTAINER_NAME" ]; then \
		echo "❌ No container found for service: $*"; \
	else \
		echo "🔄 Restarting service $* (container $$CONTAINER_NAME)..."; \
		docker compose -p $(PROJECT_NAME)-$$ENV_NAME restart $*; \
	fi

redis-host-tune:
	@echo "🔧 Applying Redis host kernel tuning (vm.overcommit_memory=1)..."
	@sudo sysctl -w vm.overcommit_memory=1
	@echo "vm.overcommit_memory = 1" | sudo tee /etc/sysctl.d/99-redis-overcommit.conf
	@sudo sysctl --system
	@echo "✅ Redis host kernel tuning applied."

start-%:
	@ENV_NAME=$(ENV_NAME); \
	echo "▶️ Starting service $*..."; \
	docker compose -p $(PROJECT_NAME)-$$ENV_NAME start $*

stop-%:
	@ENV_NAME=$(ENV_NAME); \
	CONTAINER_NAME=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q $*); \
	if [ -z "$$CONTAINER_NAME" ]; then \
		echo "❌ No container found for service: $*"; \
	else \
		echo "🛑 Stopping service $* (container $$CONTAINER_NAME)..."; \
		docker compose -p $(PROJECT_NAME)-$$ENV_NAME stop $*; \
	fi

migrate:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	$(call LOAD_ENV,$$ENV_NAME); \
	echo "🔄 Running migrations..."; \
	ENV=$$ENV_NAME docker compose -p $(PROJECT_NAME)-$$ENV_NAME run --rm atlas; \
	echo "📊 Applying views, functions, and triggers..."; \
	DB_HOST=$${DB_HOST:-database}; \
	DB_USER=$${DB_USER:-postgres}; \
	DB_NAME=$${DB_NAME:-golfapp}; \
	docker compose -p $(PROJECT_NAME)-$$ENV_NAME exec -T $$DB_HOST psql -v ON_ERROR_STOP=1 -U $$DB_USER -d $$DB_NAME -f /schema/02-views.sql; \
	docker compose -p $(PROJECT_NAME)-$$ENV_NAME exec -T $$DB_HOST psql -v ON_ERROR_STOP=1 -U $$DB_USER -d $$DB_NAME -f /schema/03-functions.sql; \
	docker compose -p $(PROJECT_NAME)-$$ENV_NAME exec -T $$DB_HOST psql -v ON_ERROR_STOP=1 -U $$DB_USER -d $$DB_NAME -f /schema/04-triggers.sql; \
	echo "✅ Migrations and schema updates completed!"

migration:
	@ENV_NAME=$(ENV_NAME); \
	atlas migrate diff --config $(ATLAS_CONFIG) --env $$ENV_NAME

init:
	@ENV_NAME=$(ENV_NAME); \
	atlas migrate hash --config $(ATLAS_CONFIG) --env $$ENV_NAME

diff:
	@ENV_NAME=$(ENV_NAME); \
	atlas migrate diff --config $(ATLAS_CONFIG) --env $$ENV_NAME

seed:
	@MODE=$(if $(mode),$(mode),safe); \
	./script/database/seed.sh $(ENV_NAME) $$MODE

backfill-registration-roles:
	@./script/database/backfill_registration_roles.sh $(ENV_NAME)

clear-tournament-scores:
	@TOURNAMENT_ID=$(if $(tournamentID),$(tournamentID),$(TOURNAMENT_ID)); \
	if [ -z "$$TOURNAMENT_ID" ]; then \
		echo "❌ tournamentID is required. Example: make clear-tournament-scores env=dev tournamentID=<uuid>"; \
		exit 1; \
	fi; \
	./script/database/clear_tournament_scores.sh $(ENV_NAME) $$TOURNAMENT_ID

proto:
	@echo "🧹 Cleaning up existing generated protobuf files..."
	@rm -rf src/grpc/* client/typescript/*.ts client/typescript/*.js client/typescript/*.d.ts client/dist client/dart
	@echo "🔧 Generating fresh protobuf files..."
	@./script/grpc/generate.sh
	@echo "✅ Protobuf generation completed successfully!"

npm:
	@echo "🔄 Running make proto first..."
	@$(MAKE) proto
	@echo "📦 Publishing npm package..."
	@cd client && node script/publish.mjs
	@echo "✅ npm package published successfully!"

k8s-prep:
	@set -e; \
	ENV_NAME=$(ENV_NAME); \
	if [ -z "$(REGISTRY_TYPE)" ]; then \
	  echo "⚠️ REGISTRY_TYPE is not set. Please export REGISTRY_TYPE=NULL if you want to skip generating image pull secret else set to appropriate registry e.g ghcr or ecr"; \
	  exit 1; \
	elif [ "$(REGISTRY_TYPE)" != "NULL" ]; then \
	  infra/scripts/k8s/generate-image-pull-secret.sh $(REGISTRY_TYPE) $$ENV_NAME; \
	else \
	  echo "Skipping image pull secret generation because REGISTRY_TYPE is set to NULL."; \
	fi; \
	infra/scripts/k8s/generate-secrets.sh $$ENV_NAME; \
	infra/scripts/k8s/generate-configmaps.sh $$ENV_NAME; \
	infra/scripts/k8s/generate-templates.sh $$ENV_NAME

k8s-apply:
	@echo "DEBUG: Running kubectl with config: $$KUBECONFIG"
	kubectl get ns
	@ENV_NAME=$(ENV_NAME); \
	echo "🚀 Deploying Kubernetes manifests for environment: $$ENV_NAME"; \
	infra/scripts/k8s/apply-manifests.sh $$ENV_NAME

k8s-describe-%:
	@APP_INPUT=$*; \
	ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	APP_NAME=$$(echo "$$APP_INPUT" | sed -E 's/[0-9]+$$//'); \
	INDEX_STR=$$(echo "$$APP_INPUT" | grep -oE '[0-9]+$$'); \
	PODS_LINE=$$(kubectl get pods -n $$NAMESPACE -l app=$$APP_NAME -o jsonpath='{.items[*].metadata.name}'); \
	set -- $$PODS_LINE; \
	if [ -z "$$INDEX_STR" ]; then \
		for POD in "$$@"; do \
			echo "🔍 Describing pod $$POD in namespace $$NAMESPACE..."; \
			kubectl describe pod -n $$NAMESPACE $$POD || true; \
			echo ""; \
		done; \
	else \
		INDEX=$$((INDEX_STR)); \
		POD=$$(eval "echo \$$$$(($$INDEX + 1))"); \
		if [ -z "$$POD" ]; then \
			echo "❌ No pod at index $$INDEX_STR for app=$$APP_NAME"; \
		else \
			echo "🔍 Describing pod $$POD (index $$INDEX_STR) in namespace $$NAMESPACE..."; \
			kubectl describe pod -n $$NAMESPACE $$POD; \
		fi; \
	fi

k8s-logs-%:
	@APP_INPUT=$*; \
	ENV_NAME=$(ENV_NAME); \
	TAIL=$${tail:-100}; \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	APP_NAME=$$(echo "$$APP_INPUT" | sed -E 's/[0-9]+$$//'); \
	INDEX_STR=$$(echo "$$APP_INPUT" | grep -oE '[0-9]+$$'); \
	PODS_LINE=$$(kubectl get pods -n $$NAMESPACE -l app=$$APP_NAME -o jsonpath='{.items[*].metadata.name}'); \
	set -- $$PODS_LINE; \
	if [ -z "$$INDEX_STR" ]; then \
		echo "📦 Merged logs from all $$APP_NAME pods in $$NAMESPACE (color-coded)..."; \
		( \
			trap 'echo ""; echo "🛑 Stopping logs..."; pkill -9 -f "kubectl logs" 2>/dev/null; exit 0' INT TERM; \
			( \
				INDEX=0; \
				for POD in "$$@"; do \
					COLOR=$$(expr 31 + $$INDEX % 7); \
					kubectl logs -n $$NAMESPACE $$POD --tail=$$TAIL -f 2>/dev/null | \
					awk -v c="$$COLOR" -v p="[$$POD]" 'NF { printf "\033[%sm%s\033[0m %s\n", c, p, $$0; fflush(); }' & \
					INDEX=$$(expr $$INDEX + 1); \
				done; \
				wait \
			) & \
			wait \
		); \
	else \
		INDEX=$$INDEX_STR; \
		POD=$$(eval "echo \$$$$(($$INDEX + 1))"); \
		if [ -z "$$POD" ]; then \
			echo "❌ No pod at index $$INDEX_STR for app=$$APP_NAME"; \
		else \
			echo "📦 Logs from $$POD (index $$INDEX_STR):"; \
			kubectl logs -n $$NAMESPACE $$POD --tail=$$TAIL -f; \
		fi; \
	fi


k8s-exec-%:
	@APP_INPUT=$*; \
	ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	APP_NAME=$$(echo "$$APP_INPUT" | sed -E 's/[0-9]+$$//'); \
	INDEX_STR=$$(echo "$$APP_INPUT" | grep -oE '[0-9]+$$'); \
	PODS_LINE=$$(kubectl get pods -n $$NAMESPACE -l app=$$APP_NAME -o jsonpath='{.items[*].metadata.name}'); \
	set -- $$PODS_LINE; \
	INDEX=$$(if [ -z "$$INDEX_STR" ]; then echo 0; else echo $$INDEX_STR; fi); \
	POD=$$(eval "echo \$$$$(($$INDEX + 1))"); \
	if [ -z "$$POD" ]; then \
		echo "❌ No pod at index $$INDEX for app=$$APP_NAME"; \
	else \
		echo "💻 Executing into pod $$POD (index $$INDEX)..."; \
		kubectl exec -n $$NAMESPACE -it $$POD -- bash 2>/dev/null || \
		kubectl exec -n $$NAMESPACE -it $$POD -- /bin/bash 2>/dev/null || \
		kubectl exec -n $$NAMESPACE -it $$POD -- /bin/sh; \
	fi


k8s-restart-%:
	@APP_INPUT=$*; \
	ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	APP_NAME=$$(echo "$$APP_INPUT" | sed -E 's/[0-9]+$$//'); \
	INDEX_STR=$$(echo "$$APP_INPUT" | grep -oE '[0-9]+$$'); \
	PODS_LINE=$$(kubectl get pods -n $$NAMESPACE -l app=$$APP_NAME -o jsonpath='{.items[*].metadata.name}'); \
	set -- $$PODS_LINE; \
	if [ -z "$$INDEX_STR" ]; then \
		echo "🔁 Restarting ALL pods for app=$$APP_NAME in $$NAMESPACE..."; \
		kubectl delete pod -n $$NAMESPACE "$$@"; \
	else \
		INDEX=$$((INDEX_STR)); \
		POD=$$(eval "echo \$$$$(($$INDEX + 1))"); \
		if [ -z "$$POD" ]; then \
			echo "❌ No pod at index $$INDEX for app=$$APP_NAME"; \
		else \
			echo "🔁 Restarting pod $$POD (index $$INDEX) for app=$$APP_NAME in $$NAMESPACE..."; \
			kubectl delete pod -n $$NAMESPACE $$POD; \
		fi; \
	fi

k8s-rollout-%:
	@APP_INPUT=$*; \
	ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	APP_NAME=$$(echo "$$APP_INPUT" | sed -E 's/[0-9]+$$//'); \
	INDEX_STR=$$(echo "$$APP_INPUT" | grep -oE '[0-9]+$$'); \
	if [ -z "$$INDEX_STR" ]; then \
		echo "🔁 Rolling restart of deployment $$APP_NAME in $$NAMESPACE..."; \
		kubectl rollout restart deployment $$APP_NAME -n $$NAMESPACE; \
	else \
		echo "⚠️  Cannot restart a single pod with rollout restart. Restarting entire deployment $$APP_NAME instead..."; \
		kubectl rollout restart deployment $$APP_NAME -n $$NAMESPACE; \
	fi


k8s-events-%:
	@APP_INPUT=$*; \
	ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	if [ -z "$$APP_INPUT" ]; then \
		echo "📜 Fetching all events from namespace $$NAMESPACE..."; \
		kubectl get events -n $$NAMESPACE --sort-by='.lastTimestamp'; \
	else \
		APP_NAME=$$(echo "$$APP_INPUT" | sed -E 's/[0-9]+$$//'); \
		INDEX_STR=$$(echo "$$APP_INPUT" | grep -oE '[0-9]+$$'); \
		PODS_LINE=$$(kubectl get pods -n $$NAMESPACE -l app=$$APP_NAME -o jsonpath='{.items[*].metadata.name}'); \
		set -- $$PODS_LINE; \
		if [ -z "$$INDEX_STR" ]; then \
			for POD in "$$@"; do \
				echo "📜 Events for pod $$POD:"; \
				kubectl get events -n $$NAMESPACE --field-selector involvedObject.name=$$POD --sort-by='.lastTimestamp' || true; \
				echo ""; \
			done; \
		else \
			INDEX=$$((INDEX_STR)); \
			POD=$$(eval "echo \$$$$(($$INDEX + 1))"); \
			if [ -z "$$POD" ]; then \
				echo "❌ No pod at index $$INDEX for app=$$APP_NAME"; \
			else \
				echo "📜 Events for pod $$POD (index $$INDEX):"; \
				kubectl get events -n $$NAMESPACE --field-selector involvedObject.name=$$POD --sort-by='.lastTimestamp'; \
			fi; \
		fi; \
	fi


k8s-pods:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "📦 Listing pods in namespace $$NAMESPACE..."; \
	kubectl get pods -n $$NAMESPACE

k8s-nodes:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "🖥️ Listing nodes in namespace $$NAMESPACE..."; \
	kubectl get nodes

k8s-services:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "🔌 Listing services in namespace $$NAMESPACE..."; \
	kubectl get services -n $$NAMESPACE

k8s-pvcs:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "📦 Listing persistent volumes in namespace $$NAMESPACE..."; \
	kubectl get pv -n $$NAMESPACE

k8s-secrets:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "🔐 Listing secrets in namespace $$NAMESPACE..."; \
	kubectl get secrets -n $$NAMESPACE

k8s-configmaps:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "🧾 Listing configmaps in namespace $$NAMESPACE..."; \
	kubectl get configmaps -n $$NAMESPACE

k8s-drop:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "🗑️ Deleting namespace..."; \
	kubectl delete namespace $$NAMESPACE

k8s:
	@ENV_NAME=$(ENV_NAME); \
	NAMESPACE=$(PROJECT_NAME)-$$ENV_NAME; \
	echo "🌐 Getting Kubernetes resources in namespace $$NAMESPACE..."; \
	kubectl get all -n $$NAMESPACE -o wide; \

force-drop:
	docker exec -it golfapp-backend-local-database-1 dropdb -U postgres -f GOLF_DB
createdb:
	docker exec golfapp-backend-local-database-1 createdb -U postgres GOLF_DB

setup:
	make force-drop
	make createdb
	make migrate
	make seed

backup: backup-db backup-redis backup-minio
	@ENV_NAME=$(ENV_NAME); \
	echo "📁 Backup directory: storage/$$ENV_NAME/backups"

backup-db:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	case " $(ALLOWED_ENV_NAMES) " in \
		*" $$ENV_NAME "*) ;; \
		*) echo "❌ Invalid env '$$ENV_NAME'. Use env=dev|staging|prod|local"; exit 1 ;; \
	esac; \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	echo "🗄️ Running database backup for environment: $$ENV_NAME..."; \
	docker exec -i $$CONTAINER_ID rm -f /tmp/backup_cron_last_run_epoch; \
	docker exec -i $$CONTAINER_ID bash -c "ENV=$$ENV_NAME /bin/bash /usr/local/bin/backup.sh"

backup-redis:
	@./script/cronjob/backup_redis.sh "$(ENV_NAME)"

backup-minio:
	@./script/cronjob/backup_minio.sh "$(ENV_NAME)"

migration-report:
	@SINCE=$${since:-2026-04-22}; \
	echo "🔎 Building staging-to-prod migration dry-run report since $$SINCE..."; \
	docker run --rm --network host --entrypoint python3 -v "$$(pwd)":/app -w /app $(MIGRATION_IMAGE) \
		script/migration/staging_to_prod_report.py --since "$$SINCE" --out-dir reports/migration-dry-run

migration-report-paystack:
	@SINCE=$${since:-2026-04-22}; \
	echo "🔎 Building staging-to-prod migration report with Paystack verification since $$SINCE..."; \
	docker run --rm --network host --entrypoint python3 -v "$$(pwd)":/app -w /app $(MIGRATION_IMAGE) \
		script/migration/staging_to_prod_report.py --since "$$SINCE" --verify-paystack --out-dir reports/migration-paystack

migration-review-files:
	@SINCE=$${since:-2026-05-22T00:00:00+00:00}; \
	echo "🧾 Building curated migration review files since $$SINCE..."; \
	python3 script/migration/build_review_files.py --since "$$SINCE"

migration-review-enhance:
	@echo "🧠 Enhancing migration review with live DB evidence..."; \
	docker run --rm --network host --entrypoint python3 -v "$$(pwd)":/app -w /app $(MIGRATION_IMAGE) \
		script/migration/enhance_review_files.py

migration-review-finalize:
	@CUTOFF=$${cutoff:-2026-05-22T00:00:00+00:00}; \
	echo "✅ Finalizing migration review decisions with cutoff $$CUTOFF..."; \
	python3 script/migration/finalize_review_decisions.py --cutoff "$$CUTOFF"

migration-apply-dry-run:
	@CUTOFF=$${cutoff:-2026-05-22T00:00:00+00:00}; \
	echo "🧪 Dry-running reviewed staging-to-prod migration with cutoff $$CUTOFF..."; \
	docker run --rm --network host --entrypoint python3 -v "$$(pwd)":/app -w /app $(MIGRATION_IMAGE) \
		script/migration/apply_review_migration.py --cutoff "$$CUTOFF"

migration-apply:
	@CUTOFF=$${cutoff:-2026-05-22T00:00:00+00:00}; \
	echo "🚚 Applying reviewed staging-to-prod migration with cutoff $$CUTOFF..."; \
	docker run --rm --network host --entrypoint python3 -v "$$(pwd)":/app -w /app $(MIGRATION_IMAGE) \
		script/migration/apply_review_migration.py --cutoff "$$CUTOFF" --apply

migration-applied-report:
	@echo "📄 Generating applied migration CSV report..."; \
	docker run --rm --network host --entrypoint python3 -v "$$(pwd)":/app -w /app $(MIGRATION_IMAGE) \
		script/migration/generate_applied_report.py

minio-inventory:
	@./script/cronjob/minio_inventory.sh

minio-copy:
	@./script/cronjob/minio_copy.sh

generate-tee-times:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	echo "⛳ Running tee time auto-generation for environment: $$ENV_NAME..."; \
	docker exec -i $$CONTAINER_ID bash -c "cd /app && ENV=$$ENV_NAME PYTHONPATH=/app /usr/local/bin/python3 /app/script/cronjob/auto_generate_tee_times.py"

cleanup-bookings:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	echo "🧹 Running expired bookings cleanup for environment: $$ENV_NAME..."; \
	docker exec -i $$CONTAINER_ID bash -c "cd /app && ENV=$$ENV_NAME PYTHONPATH=/app /usr/local/bin/python3 /app/script/cronjob/cleanup_expired_bookings.py"

send-reminders:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	echo "🔔 Running tee time reminders for environment: $$ENV_NAME..."; \
	docker exec -i $$CONTAINER_ID bash -c "cd /app && ENV=$$ENV_NAME PYTHONPATH=/app /usr/local/bin/python3 /app/script/cronjob/send_tee_time_reminders.py"

set-admin-credentials:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	ENV=$$ENV_NAME docker exec -i $$CONTAINER_ID \
		python script/security/set_admin_credentials.py $(ARGS)

generate-pdf:
	@ENV_NAME=$(ENV_NAME); \
	PROJECT_NAME=$(PROJECT_NAME); \
	OUTPUT=$${output:-storage/membership/members_report.pdf}; \
	STATUS=$${status:-}; \
	CONTAINER_ID=$$(docker compose -p $(PROJECT_NAME)-$$ENV_NAME ps -q app); \
	 if [ -z "$$CONTAINER_ID" ]; then \
		echo "❌ App container not running. Start it with: make $${ENV_NAME}"; \
		exit 1; \
	fi; \
	echo "📄 Generating members PDF report..."; \
	if [ -n "$$STATUS" ]; then \
		ENV=$$ENV_NAME docker exec -i $$CONTAINER_ID python script/generate_members_pdf.py --output $$OUTPUT --status $$STATUS; \
	else \
		ENV=$$ENV_NAME docker exec -i $$CONTAINER_ID python script/generate_members_pdf.py --output $$OUTPUT; \
	fi; \
	echo "✅ PDF saved to: $$OUTPUT (accessible in ./storage/membership/ on host)"


test-integration:
	@$(call LOAD_ENV,test); \
	PROJECT_NAME=$(PROJECT_NAME); \
	ENV_NAME=$(ENV_NAME); \
	MODULE=$${module:-}; \
	ENDPOINT=$${endpoint:-}; \
	MODE=$${mode:-}; \
	PYTEST_ARGS=""; \
	if [ "$$MODE" = "live" ] && [ "$$ENV_NAME" = "prod" ]; then \
		echo "❌ Refusing to run integration tests in live mode with env=prod."; \
		exit 1; \
	fi; \
	if [ "$$MODE" = "live" ]; then \
		PYTEST_ARGS="--use-live-server"; \
	fi; \
	if [ -n "$$MODULE" ] && [ -n "$$ENDPOINT" ]; then \
	if [ -f "tests/$$MODULE/$$ENDPOINT/test_$$ENDPOINT.py" ]; then \
		TEST_PATH="tests/$$MODULE/$$ENDPOINT/test_$$ENDPOINT.py"; \
	else \
		TEST_PATH="tests/$$MODULE/test_$$ENDPOINT.py"; \
	fi; \
	echo "🧪 Running test for endpoint: $$MODULE/$$ENDPOINT"; \
	elif [ -n "$$MODULE" ]; then \
	TEST_PATH="tests/$$MODULE/"; \
	echo "🧪 Running integration tests for module: $$MODULE"; \
	else \
	TEST_PATH=$${tests:-tests/}; \
	echo "🧪 Running all integration tests from $$TEST_PATH"; \
	fi; \
	PYTHONPATH=. poetry run pytest $$TEST_PATH $$PYTEST_ARGS -m integration -n auto --dist=loadscope

test-integration-verbose:
	@$(call LOAD_ENV,test); \
	PROJECT_NAME=$(PROJECT_NAME); \
	ENV_NAME=$(ENV_NAME); \
	MODULE=$${module:-}; \
	ENDPOINT=$${endpoint:-}; \
	MODE=$${mode:-}; \
	PYTEST_ARGS=""; \
	if [ "$$MODE" = "live" ] && [ "$$ENV_NAME" = "prod" ]; then \
		echo "❌ Refusing to run integration tests in live mode with env=prod."; \
		exit 1; \
	fi; \
	if [ "$$MODE" = "live" ]; then \
		PYTEST_ARGS="--use-live-server"; \
	fi; \
	if [ -n "$$MODULE" ] && [ -n "$$ENDPOINT" ]; then \
	if [ -f "tests/$$MODULE/$$ENDPOINT/test_$$ENDPOINT.py" ]; then \
		TEST_PATH="tests/$$MODULE/$$ENDPOINT/test_$$ENDPOINT.py"; \
	else \
		TEST_PATH="tests/$$MODULE/test_$$ENDPOINT.py"; \
	fi; \
	echo "🧪 Running test (verbose) for endpoint: $$MODULE/$$ENDPOINT"; \
	elif [ -n "$$MODULE" ]; then \
	TEST_PATH="tests/$$MODULE/"; \
	echo "�� Running integration tests (verbose) for module: $$MODULE"; \
	else \
	TEST_PATH=$${tests:-tests/}; \
	echo "🧪 Running all integration tests (verbose) from $$TEST_PATH"; \
	fi; \
	PYTHONPATH=. poetry run pytest $$TEST_PATH $$PYTEST_ARGS -m integration -v --tb=short -n auto --dist=loadscope

test-integration-coverage:
	@$(call LOAD_ENV,test); \
	PROJECT_NAME=$(PROJECT_NAME); \
	MODULE=$${module:-}; \
	ENDPOINT=$${endpoint:-}; \
	if [ -n "$$MODULE" ] && [ -n "$$ENDPOINT" ]; then \
	if [ -f "tests/$$MODULE/$$ENDPOINT/test_$$ENDPOINT.py" ]; then \
		TEST_PATH="tests/$$MODULE/$$ENDPOINT/test_$$ENDPOINT.py"; \
	else \
		TEST_PATH="tests/$$MODULE/test_$$ENDPOINT.py"; \
	fi; \
	echo "🧪 Running test with coverage for endpoint: $$MODULE/$$ENDPOINT"; \
	elif [ -n "$$MODULE" ]; then \
	TEST_PATH="tests/$$MODULE/"; \
	echo "🧪 Running integration tests with coverage for module: $$MODULE"; \
	else \
	TEST_PATH="tests/"; \
	echo "🧪 Running all integration tests with coverage"; \
	fi; \
	PYTHONPATH=. poetry run pytest $$TEST_PATH -m integration --cov=src --cov-report=html --cov-report=term

test-unit:
	@$(call LOAD_ENV,test); \
	PROJECT_NAME=$(PROJECT_NAME); \
	MODULE=$${module:-}; \
	if [ -n "$$MODULE" ]; then \
	TEST_PATH="src/modules/$$MODULE/"; \
	echo "🧪 Running unit tests for module: $$MODULE"; \
	else \
	TEST_PATH="src/"; \
	echo "�� Running all unit tests"; \
	fi; \
	PYTHONPATH=. poetry run pytest $$TEST_PATH -n auto --dist=loadscope

security-static:
	@echo "🔎 Running baseline static security checks..."
	@rg -n "eval\\(|exec\\(|pickle\\.loads\\(|yaml\\.load\\(|os\\.system\\(|subprocess\\.(Popen|run|call|check_output)" src || true
	@rg -n "shell\\s*=\\s*True|verify\\s*=\\s*False|ssl\\s*=\\s*False" src || true
	@echo "✅ Baseline static checks completed"

security-sast:
	@echo "🛡️ Running bandit SAST..."
	@poetry run python -m bandit -r src -q -ll -ii \
		-x "src/**/test.py,src/**/tests/**" \
		-s B101,B104,B105,B106,B107,B608

security-sca:
	@echo "📦 Running dependency vulnerability scan..."
	@poetry run python -m pip_audit \
		--ignore-vuln CVE-2025-8869 \
		--ignore-vuln CVE-2026-1703 \
		--ignore-vuln CVE-2026-3219 \
		--ignore-vuln CVE-2026-6357 \
		--ignore-vuln CVE-2025-71176

security-ci: security-static security-sast security-sca
	@echo "✅ Security CI gates passed"

preflight-prod:
	@echo "🚦 Running production preflight checks..."
	@python3 script/security/preflight_prod.py

ci-release-gate:
	@set -e; \
	$(call LOAD_ENV,test); \
	ENV_NAME=$(ENV_NAME); \
	if [ "$$ENV_NAME" = "prod" ]; then \
		echo "❌ Refusing to run live-server integration checks with env=prod."; \
		exit 1; \
	fi; \
	echo "🧪 Running unit tests for release gate..."; \
	PYTHONPATH=. poetry run pytest src/ -n auto --dist=loadscope; \
	echo "🧪 Running integration tests for release gate..."; \
	PYTHONPATH=. poetry run pytest tests/ -m integration --use-live-server -n 4 --dist=loadscope --junitxml=reports/integration-junit.xml; \
	echo "🔒 Enforcing no skipped tests in critical suites..."; \
	python3 script/ci/check_critical_skips.py --junit reports/integration-junit.xml


help:
	@echo "Available commands:"
	@echo "  make dev                             – start dev environment"
	@echo "  make staging                         – start staging environment"
	@echo "  make prod                            – start prod environment"
	@echo "  make stop env=dev|staging|prod [v=v] – stop environment with optional volumes"
	@echo "  make logs env=dev|staging|prod       – show logs for the specified environment"
	@echo "  make logs-<pod> env=...              – show logs for a specific service"
	@echo "  make migration env=...               – generate new Atlas migration"
	@echo "  make migrate env=...                 – apply Atlas migrations"
	@echo "  make diff env=...                    – show Atlas schema diff"
	@echo "  make migrate-init env=...          – create initial migration hash"
	@echo "  make seed env=...                     – apply seed data to database"
	@echo "  make k8s-describe pod=<name> [env=dev]     – describe pods by service in k8s"
	@echo "  make k8s-logs pod=<name> [env=dev] [tail=100] – stream logs from matching pods"
	@echo "  make k8s-exec pod=<name> [env=dev]         – open shell in first matching pod"
	@echo "  make k8s-restart pod=<name> [env=dev]      – delete pods to trigger restart"
	@echo "  make k8s-rollout pod=<name> [env=dev]      – rollout restart of deployment"
	@echo "  make k8s-prep env=dev|staging|prod   – prepare Kubernetes manifests and secrets"
	@echo "  make k8s-events env=dev|staging|prod – fetch events from the specified Kubernetes namespace"
	@echo "  make k8s-pods env=dev|staging|prod   – list pods in the specified Kubernetes namespace"
	@echo "  make k8s-nodes env=dev|staging|prod  – list nodes in the specified Kubernetes namespace"
	@echo "  make k8s-services env=dev|staging|prod – list services in the specified Kubernetes namespace"
	@echo "  make k8s-pvcs env=dev|staging|prod   – list persistent volumes in the specified Kubernetes namespace"
	@echo "  make k8s-secrets env=dev|staging|prod – list secrets in the specified Kubernetes namespace"
	@echo "  make k8s-configmaps env=dev|staging|prod – list configmaps in the specified Kubernetes namespace"
	@echo "  make k8s env=dev|staging|prod        – get all Kubernetes resources in the specified namespace"
	@echo "  make grpc-generate                     – generate gRPC Python code from proto file"
	@echo "  make proto                             – clean up and regenerate all protobuf files"
	@echo "  make npm                               – regenerate protobuf files and publish npm package"
	@echo "  make test-inference                    – test inference service functionality"
	@echo "  make set-admin-credentials env=... ARGS=... – create/rotate an admin login (see help)"
	@echo "  make generate-pdf env=... [output=...] [status=...] – generate members PDF report in container"
	@echo "  make redis-host-tune                    – apply Redis vm.overcommit_memory host tuning"
	@echo "  make backup env=dev|staging|prod              – run DB, Redis, and MinIO backups manually"
	@echo "  make backup-db env=dev|staging|prod           – run database backup manually"
	@echo "  make backup-redis env=dev|staging|prod        – run Redis RDB backup manually"
	@echo "  make backup-minio env=dev|staging|prod        – run MinIO object backup manually"
	@echo "  make migration-report [since=YYYY-MM-DD]       – dry-run staging-to-prod migration report"
	@echo "  make migration-report-paystack [since=YYYY-MM-DD] – migration report with Paystack live verification"
	@echo "  make migration-review-files             – build curated review CSVs from migration reports"
	@echo "  make migration-review-enhance           – enhance account review with live DB evidence"
	@echo "  make migration-review-finalize          – finalize account review decisions for apply"
	@echo "  make migration-apply-dry-run            – dry-run approved staging-to-prod migration"
	@echo "  make migration-apply                    – apply approved staging-to-prod migration"
	@echo "  make migration-applied-report           – generate CSV report for applied migration"
	@echo "  make minio-inventory                    – compare staging/prod MinIO bucket counts and sizes"
	@echo "  make minio-copy                         – copy staging MinIO objects into prod buckets"
	@echo "  make generate-tee-times env=dev|staging|prod  – run tee time auto-generation manually"
	@echo "  make cleanup-bookings env=dev|staging|prod    – run expired bookings cleanup manually"
	@echo "  make send-reminders env=dev|staging|prod      – run tee time reminders manually"
	@echo "  make security-ci                     – run static checks + SAST + dependency audit"
	@echo "  make preflight-prod                  – run production configuration readiness checks"
	@echo "  make ci-release-gate                 – run unit/integration + fail on critical skipped suites"
