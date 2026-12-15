# TYB Golf — Production Release Checklist

Status as of 2026-10-11: **code complete; deployed to staging; 1.1.2 store builds
made. Production API and admin deployed.** Two security/logic audits have been run and their
critical/high findings fixed; all 21 page-review P1s are fixed; API unit and
DB integration suites pass. Remaining work is deployment, data repair, store
configuration and a device smoke test.

Legend: `[x]` done · `[ ]` to do · **(blocker)** must be done before release.

---

## 0. Release log (2026-10-11)

- Prod deployed at 82b4030 (API + migrations 20261015100000, 20261016100000; admin; emails;
  dashboard views). Backup: `/root/backups/tyb-prod-pre-ladies-support-20261011-201901.sql.gz`.
- Prod settings: app name "TYB Golf"; placeholder support email cleared -> set Support Contacts.
- Thursday Ladies' morning tee times generated (05:30-12:50, women only, 3,000 / 13,000).
- OTA published to `production` for runtimes 1.1.0 and 1.1.1.
- Store builds: iOS 1.1.2 (50), Android 1.1.2 (71) -- upload these.
- After both stores approve 1.1.2: Admin -> App Updates -> minimum versions 1.1.2 + iOS store link
  https://apps.apple.com/ng/app/tyb-igrcc-golf-club/id6759898608
- Android App Links: add the Play app-signing SHA-256 (Play Console -> App integrity) to
  ANDROID_CERT_SHA256S on the admin container, together with the upload key.

## 1. Verification status

- [x] Client QA list (7 items) fixed in code — **re-test on a device** (section 6)
- [x] Two audits (security, business logic, admin, mobile); critical/high fixed
- [x] Page review P1s (21/21) fixed — `docs/PAGE_REVIEW_CHECKLIST.md`
- [x] API unit tests: 1,387 passed, 0 failed
- [x] API DB integration tests: pass on a fresh Postgres 17 (534 passed, 11
      skipped: 4 need a real Paystack test key, 7 older tests skip without
      demo data). How to run: see section 8
- [x] Migrations: all apply to a fresh Postgres 17 and match `schema/01-schema.sql`
- [x] Mobile + admin `tsc` clean; admin `next build` succeeds
- [ ] `expo lint`: ~43 pre-existing errors (mostly `react-hooks/set-state-in-effect`).
      Decide whether CI enforces lint
- [ ] PAT leaderboard: confirm with real event data (event must be **active**)
- [x] Pushed to `tyb-monorepo`; deployed to **staging** (API + admin)
- [x] Screen-by-screen QA sweep on the iOS simulator (staging): no crashes; display/consistency issues fixed (5f0cb82)

## 2. Before deploying — production data checks (run read-only first)

- [ ] **(blocker)** Wallet double-credits (new unique index fails if any exist):
      `SELECT payment_id, COUNT(*) FROM wallet_transactions WHERE type='topup' AND payment_id IS NOT NULL GROUP BY payment_id HAVING COUNT(*)>1;`
      → must return no rows, else reconcile by hand first
- [ ] Count double-encoded JSON rows that migration `20261013120000` will repair
      (dev DB had 46 in `payments.metadata`):
      `SELECT count(*) FROM payments WHERE jsonb_typeof(metadata)='string';`
- [ ] Membership-number backfill: after migrating, review
      `SELECT * FROM membership_number_reassignments WHERE needs_review AND reviewed_at IS NULL;`
- [ ] Apple-linked memberships migrated to calendar years: spot-check rows
      skipped for overlap (see migration `20261013100000` notes)

## 3. Backend & admin deploy (must ship with the app build)

- [x] **(blocker)** Back up the production database
- [x] Migrations applied: staging and **prod** (prod deployed 2026-10-11 at f6c1f92; dry-run on a
      copy of prod first; backup `/root/backups/tyb-prod-pre-1.1.2-20261011-125449.sql.gz`)
- [x] After deploying, check scheduled jobs run: `docker exec <app> tail /var/log/cron.log`
      (they all failed before 5f0cb82: cron ran without the container env)
- [ ] **(blocker)** **Paystack plans were created at 100× their price** (naira→kobo
      converted twice; now fixed). After deploy, check each plan's amount in
      the Paystack dashboard and re-sync plans from the admin
      (Memberships → sync to Paystack). Recurring billing is now OFF; the
      one-time job cancels existing Paystack subscriptions and notifies
      members (`ENABLE_MEMBERSHIP_BILLING_WORKER`, or staff endpoint
      `POST /memberships/admin/cancel-recurring/`)
- [ ] **(blocker)** Deploy API **and** app together: old app builds can't start
      rounds (no booking) or register (consent now required)
- [ ] Environment (API):
  - `ENV=prod`, `ALLOWED_ORIGINS` (no `*`)
  - `APP_BASE_URL` → web app host (achievement QR, legal pages, delete-account)
  - `FORWARDED_ALLOW_IPS` if the Docker gateway default isn't the proxy
    (per-IP rate limits depend on it — check `request.client.host` in logs)
  - Media storage (MinIO/S3) credentials
  - Workers on by default (each claims work in the DB, safe with 4 workers):
    booking nudge, booking reminders, club news, membership expiry sweep,
    membership billing, tournament waitlist refunds, account anonymisation
- [x] Deploy the admin console (staging + prod, 2026-10-11)
- [ ] Admin → System Settings:
  - Tee Time Pricing: Monday **Closed**, Wednesday **2,000 / 12,000**; save,
    then Tee Times → "sync settings pricing onto existing tee times"
  - Notifications: daily nudge default time; review **Notification Templates**
  - App Updates: App Store link (blank = no iOS update button); leave minimum
    versions blank until the new builds are live
  - Legal pages: replace the placeholder Privacy / Terms / Club Rules text
- [ ] Admin → Tee Times → "Apply closure" for existing bookings on closed days

## 4. Release configuration

- [x] Versions bumped: 1.1.2, iOS build 48, Android versionCode 69 (watch app
      version now follows app.json)
- [ ] **(blocker)** New icon, splash and app name **TYB Golf** need a store build
- [ ] `runtimeVersion` "1.1.0": bump if any native change; this release adds no
      native modules (OTA-safe JS), but the icon/splash/name are native
- [ ] **Staging uses the live Paystack key** (`eas.json` preview) — switch to `pk_test_` unless intended
- [ ] `eas.json` `submit.production` empty — add credentials or submit manually
- [x] `eas whoami` on the Mac build host is the TYB account (`aiq.ng`)
- [ ] Signing secrets backed up off this machine

## 5. Known limitations / follow-ups (not blockers)

- Pairs/Team and Match play hidden (Stableford built)
- No SMS service: TYBID activation codes go by email only; phone-only members use the desk
- Apple in-app memberships are legacy only (new purchases rejected)
- 7 older integration tests skip without demo data; could create their own
- Watches cap scores at 12 (phone allows 20)
- `docs/PAGE_REVIEW_CHECKLIST.md`: P2/P3 polish items remain

## 6. Device smoke test (iPhone + Android, staging API with this release)

- [ ] Login: email, phone, **TYBID**; first-time **TYBID activation**; Google (account picker) / Apple; logout → other account
- [ ] Profile pop-up: add + verify email (code), confirm handicap / "no handicap" (54), Remind me later
- [ ] Booking: closed day greyed; per-seat member/non-member quote; pay; cancel ≥24h (wallet refund) and <24h (no-refund confirm)
- [ ] Play: only today's booking; party capped; Stableford round shows points
- [ ] Live scoring: 10+ scores, net, end round, offline scores then reconnect
- [ ] Scoreboard / event leaderboard (countback, WD/DNF), share link opens
- [ ] Club news: post types, gallery, links confirm, RSVP + capacity, urgent banner
- [ ] Notifications: inbox, detail, settings switches, book-later reminder
- [ ] Achievements: celebration dialog, QR, share
- [ ] Membership: "Renew for <year>" from 1 Nov (staging date permitting)
- [ ] Delete account (code) → signed out; staff "Cancel deletion" shows follow-ups
- [ ] Starter: check-in window + override; member seat "Collect difference"
- [ ] Marshal scoring: unsaved guard, complete round
- [ ] Watch (iOS + Wear OS): new round only for today's booking, scoring sync
- [ ] Force update + OTA restart; Reduce Motion

## 7. Release & after

- [ ] `eas build --profile production --platform all`; TestFlight / internal testing first
- [ ] `eas update --channel production` for existing installs (only if runtimeVersion unchanged)
- [ ] After store approval: set minimum versions in Admin → App Updates
- [ ] Watch logs: 400s on `POST /rounds/` and `/auth/register/` (old clients)
- [ ] Tell the client what's in this release

## 8. Running the API integration tests

Needs a throwaway Postgres 17 and MinIO (e.g. Docker):

```
export DATABASE_URL=postgresql://USER:PASS@localhost:PORT/DB ENV=test \
  ALLOWED_ORIGINS=http://localhost:3000 MINIO_ENDPOINT=localhost:PORT \
  MINIO_ACCESS_KEY=… MINIO_SECRET_KEY=… MINIO_SECURE=false \
  ENABLE_BOOKING_NUDGE_WORKER=false ENABLE_BOOKING_REMINDER_WORKER=false \
  ENABLE_CLUB_NEWS_WORKER=false ENABLE_MEMBERSHIP_EXPIRY_SWEEP=false \
  ENABLE_TOURNAMENT_WAITLIST_REFUND_WORKER=false \
  ENABLE_ACCOUNT_ANONYMISATION_WORKER=false ENABLE_MEMBERSHIP_BILLING_WORKER=false
cd apps/api && poetry run pytest tests -q
```

conftest loads functions, triggers, migrations, views and seeds itself. Tests
marked `paystack` run only with a working `PAYSTACK_SECRET_KEY` (`sk_test_…`).
