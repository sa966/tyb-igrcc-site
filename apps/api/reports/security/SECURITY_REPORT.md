# GolfApp Backend Security Assessment Report

## Document Control
- Project: `golfApp-backend`
- Assessment Date: 2026-05-10
- Assessor: Codex (code + runtime assisted review)
- Environment Reviewed:
  - Source tree at `/workspace/aiq/golfApp-backend`
  - Live Docker runtime (dev stack) on `http://127.0.0.1:3804`
- Report Type: Application Security Review (Static + Targeted Runtime Probes)

## Executive Summary

The application is **not currently production-secure**.  
The most serious risks are:

1. **Critical secret exposure** (live credentials/private keys in repository and runtime files).
2. **Payment webhook trust boundary weakness** (signature fallback path + runtime 500 behavior).
3. **Authorization/control gaps** in real-time messaging capabilities.
4. **Missing anti-automation controls** (rate limiting / lockout patterns for auth-sensitive endpoints).

Until the critical and high issues are remediated, this stack should be treated as **at high risk of compromise** if repository access or host access is not tightly restricted.

---

## Standards and Control Frameworks Mapped

- OWASP Top 10 (2021): A01, A02, A03, A04, A05, A07, A08, A09
- OWASP ASVS (v4.0.3) control families:
  - V1 Architecture, V2 Authentication, V3 Session, V4 Access Control
  - V5 Validation/Sanitization, V6 Cryptography, V7 Errors/Logging
  - V9 Communications, V10 Malicious Code, V12 Files/Resources, V14 Config
- NIST-aligned control intent (access control, secrets, auditability, incident readiness)

---

## Methodology

1. Repository-wide static review of:
   - Auth/session/middleware logic
   - Payment/webhook handling
   - Dynamic SQL construction patterns
   - CORS/config/deployment files
   - Secret-bearing files and key material
2. Runtime probing with `curl` against Dockerized app:
   - Auth/public route behavior
   - CORS behavior
   - Webhook path behavior
   - Response security header posture
3. Limited test execution attempt:
   - `pytest -q tests/integration/test_security_fixes.py`
   - Blocked due to missing dependency: `ModuleNotFoundError: asyncpg`

---

## Severity Scale

- **Critical**: Immediate compromise or major financial/data impact likely.
- **High**: Exploitable weakness with significant business/security impact.
- **Medium**: Important weakness requiring near-term remediation.
- **Low**: Hardening or best-practice gap with limited standalone exploitability.

---

## Findings

## 1) Critical: Secrets and private keys committed in project files
- Severity: **Critical**
- OWASP Mapping: A02 Cryptographic Failures, A05 Security Misconfiguration
- Evidence:
  - `.envs/prod/.env.app:6,12-14,28,38,40` (app secret, DB creds, live Paystack key, Redis password, email auth key)
  - `storage/private/golfApp-auth-firebase.json:5` (Firebase private key)
  - `storage/private/AuthKey_tyb.p8:1` (APNS private key)
- Risk:
  - Immediate credential misuse, payment fraud, service impersonation, data breach.
  - Long-term risk if secrets exist in git history and forks/clones.
- Required Remediation:
  1. Rotate all exposed secrets **immediately**.
  2. Invalidate old credentials with providers (Paystack, Firebase, APNS, email API).
  3. Remove secrets from repository and history (BFG/git-filter-repo).
  4. Enforce secret scanning in CI and pre-commit.
  5. Move all runtime secrets to secret manager / CI vault only.

## 2) High: Webhook signature fallback weakens trust boundary and currently fails with 500
- Severity: **High**
- OWASP Mapping: A04 Insecure Design, A08 Software and Data Integrity Failures
- Evidence:
  - `src/modules/payment/router.py:266-277`: if signature invalid, fallback can call `confirm_payment(reference, provider="paystack")`
  - Runtime probe returned 500:
    - `POST /api/v1/payments/webhook/` with invalid signature payload => `'Payment' object has no attribute 'confirm_payment'`
- Risk:
  - Signature verification bypass pattern enables abuse attempts via crafted references.
  - Current implementation instability (500) also impacts availability and incident noise.
- Required Remediation:
  1. In production, reject all unsigned/invalid signature webhooks.
  2. Remove fallback path or gate behind strict emergency feature flag (default OFF).
  3. Add replay protection (idempotency key + timestamp window).
  4. Add source IP validation where applicable.
  5. Fix missing method path to prevent 500 behavior.

## 3) High: Missing explicit authorization on WebSocket broadcast endpoints
- Severity: **High**
- OWASP Mapping: A01 Broken Access Control
- Evidence:
  - `src/modules/websocket/router.py:185-251` defines:
    - `POST /api/v1/websocket/broadcast`
    - `POST /api/v1/websocket/channel/{channel}/broadcast`
    - `POST /api/v1/websocket/user/{user_id}/send`
  - No role checks (`auth.require_permission`) inside handlers.
- Risk:
  - Any authenticated user could potentially send privileged/global in-app events.
- Required Remediation:
  1. Require admin/staff role checks for broadcast endpoints.
  2. Enforce channel authorization model (publisher rights by channel namespace).
  3. Add audit trail for broadcast actor, scope, payload hash.

## 4) High: Anti-bruteforce/rate-limiting controls not evident for auth-sensitive endpoints
- Severity: **High**
- OWASP Mapping: A07 Identification and Authentication Failures
- Evidence:
  - No rate-limit middleware in `src/main.py`.
  - Auth endpoints exposed publicly (`/login`, `/forgot-password`, `/reset-password`, `/verify-email`, etc.).
- Risk:
  - Credential stuffing, OTP brute force, endpoint abuse.
- Required Remediation:
  1. Add per-IP and per-account rate limits.
  2. Add account/device lockout thresholds and cooldown windows.
  3. Add OTP attempt caps and expiry enforcement telemetry.
  4. Consider bot detection / CAPTCHA on high-risk flows.

## 5) Medium: Dynamic SQL identifier interpolation creates future injection risk
- Severity: **Medium**
- OWASP Mapping: A03 Injection
- Evidence:
  - `src/core/manager.py:260,768,834,841,853` uses f-string interpolation for table/column/filter identifiers.
  - Values are parameterized, but SQL identifiers are still dynamic strings.
- Risk:
  - If caller-controlled identifiers bypass validation, SQL injection is possible.
- Required Remediation:
  1. Central allowlist for legal tables/columns/operators.
  2. Reject unknown identifier inputs.
  3. Constrain manager APIs to typed query builders per module.

## 6) Medium: Production hardening posture issues in config/deployment
- Severity: **Medium**
- OWASP Mapping: A05 Security Misconfiguration
- Evidence:
  - `.envs/prod/.env.app:2` => `DEBUG=True`
  - `.envs/prod/.env.app:10` includes localhost/IP in `ALLOWED_ORIGINS`
  - `infra/docker/app/Dockerfile` runs as root (no non-root `USER`)
- Risk:
  - Increased attack surface and weaker blast-radius containment.
- Required Remediation:
  1. Set `DEBUG=False` in production.
  2. Restrict allowed origins to real production frontends only.
  3. Use non-root runtime user in container; drop unnecessary capabilities.

## 7) Medium: CORS policy in runtime allows arbitrary Origin in current environment
- Severity: **Medium** (dev), **High if mirrored in prod**
- OWASP Mapping: A05 Security Misconfiguration
- Runtime Evidence:
  - `OPTIONS /api/v1/ping/` with `Origin: https://evil.example` returned:
    - `access-control-allow-origin: https://evil.example`
    - `access-control-allow-credentials: true`
- Risk:
  - Cross-origin abuse potential if sensitive cookie/session patterns evolve.
- Required Remediation:
  1. Explicit origin allowlist by environment.
  2. Avoid permissive CORS with credentials enabled.

## 8) Medium: Missing modern HTTP security headers
- Severity: **Medium**
- OWASP Mapping: A05 Security Misconfiguration
- Runtime Evidence:
  - Responses lacked headers like:
    - `Strict-Transport-Security`
    - `X-Content-Type-Options`
    - `X-Frame-Options` / `frame-ancestors`
    - `Content-Security-Policy` (API-specific baseline)
- Risk:
  - Reduced browser-side protection against common abuse classes.
- Required Remediation:
  1. Add security headers middleware at edge/app gateway.
  2. Enforce HSTS at TLS terminator for production domains.

---

## Runtime Validation Snapshot (Docker)

- Containers discovered:
  - `golfapp-backend-dev-app-1` mapped `3804->8000`
  - postgres/minio/redis also exposed
- Key probe outcomes:
  - `GET /api/v1/ping/` => 200 OK
  - `POST /api/v1/websocket/broadcast` (no auth) => 401 Unauthorized
  - Invalid signature webhook call => 500 due to fallback path bug
  - CORS preflight from arbitrary origin accepted in current env

---

## Security Posture Rating

- Current overall security posture: **High Risk**
- Production security readiness: **Not Ready**

Minimum gate to consider production acceptance:
1. Secret rotation + purge complete
2. Webhook signature-only enforcement + fallback fix
3. Broadcast endpoint RBAC enforced
4. Rate limiting and abuse controls deployed
5. Production hardening baseline applied (debug/cors/headers/container user)

---

## Prioritized Remediation Plan

## 0–24 Hours (Emergency)
1. Rotate every exposed credential/key.
2. Revoke/replace live payment and service keys.
3. Disable or block vulnerable webhook fallback behavior.

## 2–7 Days
1. Remove committed secrets and rewrite git history.
2. Add RBAC for websocket broadcast/send endpoints.
3. Add auth/OTP rate limiting and lockout controls.
4. Apply production CORS and debug hardening.

## 2–4 Weeks
1. Security headers baseline and TLS/HSTS validation.
2. CI security gates: SAST, secret scan, dependency scan.
3. Formal incident response runbook + key rotation SOP.
4. ASVS checklist evidence pack for release signoff.

---

## Appendix A: Files/Areas Reviewed

- Core: `src/main.py`, `src/core/auth.py`, `src/core/middleware.py`, `src/core/database.py`, `src/core/manager.py`
- Auth flows: `src/modules/authentication/*`
- Payments: `src/services/payment.py`, `src/modules/payment/router.py`
- Realtime: `src/modules/websocket/router.py`, `src/core/websocket.py`
- Config/Deploy: `.envs/*`, `docker-compose.yaml`, `infra/docker/app/Dockerfile`, `Jenkinsfile`, `.gitignore`

---

## Appendix B: Known Assessment Limitations

1. Security integration tests were not executed due to missing local dependency (`asyncpg`) in test runtime.
2. Dynamic exploitation depth was intentionally constrained to safe probes (no destructive testing).
3. This review does not replace external penetration testing against staging/production perimeter.

