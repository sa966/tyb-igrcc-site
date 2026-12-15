# TYB Ansible

See [../README.md](../README.md) for the runbook (fresh server, deploy, restore,
secrets).

- `inventory.yml` — `prod` and `staging` groups.
- `group_vars/<env>/vars.yml` — hostnames, ports, checkout mode, legacy domain.
- `group_vars/<env>/vault.yml` — Ansible Vault: env/credential files by repo
  path, legacy TLS certificate, deploy key.
- Roles: `base`, `docker`, `nginx`, `app`, `admin`, `backups`.
- Playbooks: `site.yml` (fresh server), `deploy.yml`, `restore.yml`, `smoke.yml`.
- `secrets/` (gitignored) is the old plaintext copy used before the vault; the
  vault is now the source of truth and `secrets/` can be deleted.
