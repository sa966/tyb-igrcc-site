# TYB admin security review

Reviewed 12 December 2026 against the local management app and API. The review covered authentication, role enforcement, accounts, payments, settings, golf operations, tournaments, member data, support, broadcasts, uploads, live dashboard subscriptions, and dependency advisories. It combined source inspection, automated tests, and synthetic local sign-in data.

## Findings addressed locally

| Severity | Finding | Change |
| --- | --- | --- |
| Critical | The management lockfile contained critical advisories in Next.js and jsPDF. | Updated the dependencies and the affected PostCSS transitive dependency. The standalone management production dependency scan reported zero known advisories. |
| High | The WebSocket automatically subscribed all authenticated users to dashboard updates. Account-level subscriptions also applied to multiple connections. | Enforced the dashboard API permission per subscribed socket and rechecked it at delivery. |
| High | Legacy staff bearer tokens and pre-verification cookies could retain access after email verification was introduced. | Required verified browser sessions for staff. Bearer sessions now check account status, ownership, revocation, expiry and built-in mobile permissions. |
| High | Accounts managers could create staff accounts and administer other privileged accounts. | Restricted staff creation and administration of other admin and staff accounts to admins. |
| High | Accounts management permission allowed wallet credits and debits. | Required Wallet manage permission in the API and UI. |
| Medium | The repository prompted for a client-side access code even though the redacted directory was public. | Removed the code and redirected the old gate route to the public directory. |
| Medium | A post-login redirect could normalize into an external path. | Validated the normalized destination for login and list navigation. |
| Medium | Debug logs included account and session attributes and email provider response bodies. | Removed those values from the affected logging paths. |

## Remaining findings and verification limits

- **API dependencies.** The local API image scan returned 199 advisory entries across 20 packages, including packaging and test tools. Runtime packages flagged include Starlette, aiohttp, Pillow, python-multipart, PyJWT and cryptography. Applicability and API upgrades remain open. Some fixed versions require upgrades outside the framework and cryptography lines currently pinned by the API.
- **Financial retries.** Manual payment and wallet adjustment handlers accept writes without a client idempotency key. Retrying after an ambiguous response can record the operation twice.
- **Deployment.** The review did not verify the running production proxy, mail provider, database privileges, object storage, secret management or rate-limit enforcement.
- **Email.** The added sign-in step depends on the security of the inbox. Email lacks phishing resistance and does not qualify as an out-of-band authenticator under NIST SP 800-63B. [NIST authenticator guidance](https://pages.nist.gov/800-63-4/sp800-63b/authenticators/)

## Verification

The selected API suite passed 1,101 tests with two skips. A rolled-back PostgreSQL transaction verified code expiry, the five-attempt limit and one-time use. A local API sign-in verified cross-origin rejection, cookie issuance after code verification, and access to a protected endpoint. The sign-in test used a stubbed email sender.
