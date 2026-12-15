# TYB infrastructure

Everything needed to rebuild TYB from nothing:

- `terraform/` — Cloudflare (tybigrcc.ng zone settings, every DNS record, the
  origin certificate) and DigitalOcean (prod droplet + firewall).
- `ansible/` — configures a server and runs the stack: OS baseline, Docker,
  nginx, API (FastAPI + Postgres 17 + Redis + MinIO + Atlas migrations), the
  admin console (Next.js), nightly backups, restore, smoke tests.

| Environment | Server | Hostnames | Checkout | Notes |
|---|---|---|---|---|
| prod | DigitalOcean droplet 604265445, nyc1, s-1vcpu-1gb, Ubuntu 24.04 | api / admin / repository / starter / scoreboard `.tybigrcc.ng` (+ legacy `tybgolfclub.aiq.ng`) | `/opt/tyb`, cloned from GitHub with a deploy key | TYB's alone |
| staging | 159.65.100.108 | `stg-admin.tybigrcc.ng` admin and API, `stg.tybigrcc.ng` website, `stg-cms.tybigrcc.ng` CMS (+ legacy `staging.tybgolfclub.aiq.ng`) | `/root/tyb-golf-monorepo`, pushed from the operator machine | **shared with other projects**: Ansible only writes TYB's nginx file and containers; Terraform only manages its DNS record |

## Operator machine setup (once)

```bash
cd infra/ansible && make setup           # venv, ansible-core, collections
# secrets outside git
~/.config/tyb/vault-pass                 # Ansible Vault password (0600)
~/.config/tyb/cloudflare.env             # TYB_CLOUDFLARE_KEY=<account API token: DNS + SSL edit on tybigrcc.ng>
~/.config/tyb/digitalocean.env           # DIGITALOCEAN_TOKEN=<DigitalOcean API token>
cd ../terraform && cp terraform.tfvars.example terraform.tfvars   # your SSH CIDR + DO key fingerprint
```

Also needed: SSH access as root to both servers, Docker (admin images are built
locally — prod has 1 GB RAM), and the monorepo checked out at `tyb-monorepo`.

Secrets live in `ansible/group_vars/<env>/vault.yml` (Ansible Vault). Each holds
every env/credential file the server needs, keyed by its path in the repo
(`apps/api/.envs/prod/.env.app`, `apps/management/infra/prod/.env.prod`,
`apps/api/storage/private/AuthKey_tyb.p8`, ...), plus the legacy Let's Encrypt
certificate and (prod) the GitHub deploy key.

## Routine deploy

```bash
cd infra/ansible
make deploy ENV=staging     # API rebuild + swap, migrations, admin, smoke test
make deploy ENV=prod
```

Deploys the `tyb-monorepo` ref (`-e tyb_ref=<branch|sha>` to override). Push to
GitHub first: prod pulls from GitHub; staging is pushed from this machine.

### Website and CMS (`apps/site`)

`make deploy` also builds and ships the website and CMS (role `cms`), the same way as the admin: built locally from git at the ref, shipped with `docker save/load`, run from a compose file in `<tyb_dir>-site` (prod `/opt/tyb-site`, staging `/root/tyb-golf-monorepo-site`). Its content, uploads and form submissions are the `data/` folder next to it: they survive deploys and are included in the nightly backup (`<env>-<time>-site.tar.gz`).

| | Prod | Staging |
| --- | --- | --- |
| URL | `https://cms.tybigrcc.ng` (site at `/`, CMS at `/cms`) | `https://stg-cms.tybigrcc.ng`  |
| Container / port | `tyb-prod-site`, 127.0.0.1:3010 | `tyb-staging-site`, 127.0.0.1:5003 |

- **DNS first.** `make tf-apply` creates the prod `cms` record (the staging `stg-cms` and `stg-admin` records live in Cloudflare, added by hand); the smoke test checks both hostnames, so they must resolve before a deploy.
- **Secrets.** `vault_site_cms_password` and `vault_site_session_secret` live in each `group_vars/<env>/vault.yml` (`make vault-edit ENV=prod`). The CMS password is the one used to sign in at `/cms`.
- **nginx.** The role writes one file of its own, `/etc/nginx/conf.d/tyb-<env>-site.conf`, tests it with `nginx -t` before reloading and removes it if the test fails. The shared vhost and the other sites on the staging server are not touched. Behind Cloudflare the site is given the visitor's address from `CF-Connecting-IP`.
- **First run** seeds `data/` from the content shipped in the image, with no sample submissions. After that the folder is the source of truth.
- `site_enabled: false` in `group_vars/all.yml` turns the role off.

Mobile OTA updates and store builds are separate (EAS, see `apps/mobile`).

## Fresh server (disaster recovery)

1. **Infrastructure.** `make tf-init && make tf-plan && make tf-apply`.
   First run on the existing setup: `terraform/imports.tf` adopts the current
   DNS records and droplet instead of recreating them. To build a new droplet
   instead, remove the droplet `import` block (or `terraform state rm
   digitalocean_droplet.prod`) and apply; DNS follows the new droplet's IP.
   The apply also writes the Cloudflare origin certificate to
   `~/.config/tyb/origin/`.
2. **Point Ansible at it.** Put the new IP in `ansible/inventory.yml`
   (`terraform -chdir=../terraform output prod_ip`).
3. **Build the server.** `make site ENV=prod` — Docker, swap, nginx (origin
   certificate), the API stack, migrations, the admin, nightly backups, smoke test.
4. **Restore data.** From an off-server copy (`make backup` keeps one in
   `infra/backups/`):
   `make restore ENV=prod LOCAL_DB=../backups/prod-…-nightly.sql.gz LOCAL_MINIO=../backups/prod-…-minio.tar.gz`
   (asks for confirmation; drops and recreates the database).
5. **Check.** `make smoke ENV=prod`, then sign in to admin.tybigrcc.ng.
6. **Strict TLS.** Once every server serves the origin certificate, set
   `ssl_mode = "strict"` in `terraform.tfvars` and `make tf-apply`.

## Backups

`/usr/local/bin/tyb-backup` runs nightly at 02:30 UTC on prod: `pg_dump` +
MinIO files into `/opt/tyb/backups`, kept 14 days. `make backup` runs one now
and copies it to `infra/backups/` (gitignored) — keep that copy somewhere safe;
a backup on the same droplet does not survive losing the droplet.

## Secrets

```bash
make vault-edit ENV=prod      # change an env file / key, then make deploy ENV=prod
```

Rotating: change the value at the provider (Paystack, ZeptoMail, Cloudflare,
DigitalOcean, DB password...), update the vault, deploy. A database password
change also needs `ALTER USER` in Postgres before the deploy. The Cloudflare and
DigitalOcean tokens live only in `~/.config/tyb/*.env`.

## Retiring tybgolfclub.aiq.ng

Still used by: members' app versions before the 22 Oct 2026 OTA, the app's
universal links (`apps/mobile/app.json` associated domains — needs a store
build), stored file URLs in the database, and the email sender until ZeptoMail
sends from tybigrcc.ng. When those are moved:

1. `legacy_domain: ""` in `ansible/group_vars/prod/vars.yml` and
   `group_vars/staging/vars.yml`; remove `vault_legacy_tls` from both vaults.
2. `make site ENV=prod` (nginx drops the legacy server block and redirects) and
   the same for staging.
3. Delete the old DNS records where `aiq.ng` is hosted, and
   `restrict_web_to_cloudflare = true` in `terraform.tfvars` → `make tf-apply`
   (80/443 then only accept Cloudflare).

## Still manual

- **Paystack** dashboard: webhook URL
  `https://api.tybigrcc.ng/api/v1/payments/webhook/`, callback domains.
- **ZeptoMail**: verify the sending domain on the Mail Agent whose token is in
  the vault (`EMAIL_AUTH_KEY`, `EMAIL_SENDER_ADDRESS` in `.env.app`).
- **Zoho Mail** (support@tybigrcc.ng mailbox): MX/SPF/DKIM are in Terraform; the
  mailbox itself is configured in Zoho.
- **Mobile**: `eas login` (account aiq.ng), OTA updates and App Store / Play
  Store builds.
- **GitHub**: the prod deploy key (in the vault) must stay registered on the repo.
