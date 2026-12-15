# TYB infrastructure: run from infra/ansible. See ../README.md.
# ENV=prod|staging selects the inventory group (default differs per target).

SHELL := /bin/bash
VENV := .venv
PLAY := $(VENV)/bin/ansible-playbook
VAULT := $(VENV)/bin/ansible-vault
TF := terraform -chdir=../terraform
TF_ENV := set -a; source ~/.config/tyb/cloudflare.env; [ -f ~/.config/tyb/digitalocean.env ] && source ~/.config/tyb/digitalocean.env; set +a; export CLOUDFLARE_API_TOKEN=$$TYB_CLOUDFLARE_KEY;
BACKUP_DIR := ../backups

.PHONY: help setup syntax site deploy restore smoke backup vault-edit tf-init tf-plan tf-apply

help: ## Show targets
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z_-]+:.*##/ {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Controller venv + ansible-core + collections
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade 'ansible-core==2.17.*'
	$(VENV)/bin/ansible-galaxy collection install -r requirements.yml

syntax: ## Syntax-check every playbook
	for p in site deploy restore smoke; do $(PLAY) $$p.yml --syntax-check || exit 1; done

site: ## Fresh server end to end (ENV=prod)
	$(PLAY) site.yml -e target=$${ENV:-prod}

deploy: ## Code deploy: API + migrations + admin (ENV=staging, then ENV=prod)
	$(PLAY) deploy.yml -e target=$${ENV:-staging}

restore: ## Restore DB (+ MINIO) — ENV=prod [DB=path MINIO=path | LOCAL_DB=path LOCAL_MINIO=path]
	$(PLAY) restore.yml -e target=$${ENV:-prod} \
	  $${DB:+-e restore_db=$$DB} $${MINIO:+-e restore_minio=$$MINIO} \
	  $${LOCAL_DB:+-e local_db=$$LOCAL_DB} $${LOCAL_MINIO:+-e local_minio=$$LOCAL_MINIO}

smoke: ## Check every hostname (ENV=prod)
	$(PLAY) smoke.yml -e target=$${ENV:-prod}

backup: ## Back up prod now and copy the files to ../backups (off-server copy)
	mkdir -p $(BACKUP_DIR)
	ssh root@142.93.251.196 /usr/local/bin/tyb-backup
	scp "root@142.93.251.196:$$(ssh root@142.93.251.196 'ls -t /opt/tyb/backups/prod-*-nightly.sql.gz | head -1')" $(BACKUP_DIR)/
	scp "root@142.93.251.196:$$(ssh root@142.93.251.196 'ls -t /opt/tyb/backups/prod-*-minio.tar.gz | head -1')" $(BACKUP_DIR)/

vault-edit: ## Edit secrets (ENV=prod|staging)
	$(VAULT) edit group_vars/$${ENV:-prod}/vault.yml

tf-init: ## terraform init
	$(TF) init

tf-plan: ## terraform plan (Cloudflare + DigitalOcean)
	$(TF_ENV) $(TF) plan

tf-apply: ## terraform apply
	$(TF_ENV) $(TF) apply
