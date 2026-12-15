# TYB IGRCC website and CMS

The public site for Tukur Yusuf Buratai International Golf Resort & Country Club (Mambilla Barracks, Abuja) and a small CMS at `/cms`, in one Next.js app (App Router, TypeScript).

Page copy, image slots and editable numbers come from `data/content.json`, validated with zod. Edit them in the CMS and the site shows the change on the next page load. Live news, membership plans and tournament data are read from the club backend when configured. There is no database.

## Run it

```bash
npm install
cp .env.example .env.local      # already present in this folder; change the password
npm run dev                     # http://localhost:3100  (the dev script already sets -p 3100)
```

To run in the background and keep a log:

```bash
mkdir -p .run && nohup npm run dev > .run/dev.log 2>&1 &
```

| URL | What |
| --- | --- |
| `/` | Home (hero cup and ball, club, course, membership, game, caddies, app, finale) |
| `/course` | Eighteen hole plans drawn as yardage-book SVGs, scorecard |
| `/membership` | How induction works, plans, application form |
| `/scoreboard` | Redirects to `SCOREBOARD_URL`; without it, shows backend scores or a local-preview notice and link to the public scoreboard |
| `/book` | Three-step tee time request |
| `/news`, `/news/<id>` | Live club news, or the editable local-preview article when no backend is configured |
| `/cms` | Admin (sign in) |

Production build: `npm run build && npm start` (port 3100).

## CMS sign-in

- The password is set and reset in the admin (Settings, Website CMS), where it can be copied. The site asks the backend to check it (`API_BASE_URL` and `WEBSITE_SITE_KEY`); the password itself is never stored here.
- Until a password has been set in the admin, `CMS_PASSWORD` works as the bootstrap. Once one is set, only the admin's counts. If the backend cannot be reached, nobody signs in; an outage never opens the door. With no backend configured (local development), `CMS_PASSWORD` alone. The development default (`tyb-dev-password`) is refused in production.
- Sessions are a signed (HMAC-SHA256), `httpOnly`, `SameSite=Strict` cookie, valid for eight hours. The signing key is `SESSION_SECRET`; if unset, a random key is generated once and kept in `data/.session-secret` (git-ignored).
- Eight failed sign-ins in ten minutes from one address (and forty from anywhere) are throttled. State-changing API calls also check the `Origin` header.

CMS screens: Dashboard, Pages (copy, image slots and local-preview fallbacks, with a live preview), Media library (upload, replace, alt text), Tee sheet and Subscribers (CSV export), Managed in the admin (where live news, tournaments, plans, applications and the password are edited), Navigation and footer, Brand and SEO (share image, app store links, popup copy and on/off), Users and roles (read-only, one administrator).

## Content model

`src/lib/schema.ts` is the single definition (zod). `src/lib/seed.ts` is the seed copy, used to create `data/content.json` the first time the site runs. `src/lib/preview-data.ts` provides safe defaults for local-only fallback content.

The website reads live club data from the backend when configured. With no backend, the Pages editor can manage clearly marked local-preview news, membership plans, scoreboard links and booking notices. Preview plans cannot be submitted and tee-time requests remain local:

| Lives in the admin (read live by the site) | Lives here (edited in the CMS) |
| --- | --- |
| Live club news posts | Page copy, headings, photos, hole plans, local-preview article |
| Tournaments and the live leaderboard | Navigation, footer, brand and SEO, popups, local-preview scoreboard link |
| Live membership plans and fees | Local-preview plans and their preview-only notices |
| Membership applications (sent only when the membership service is configured) | Tee-time request flow and its local-preview notices |
| | Newsletter subscribers |
| The CMS password | |

```
brand       siteTitle, description, shareImage, appStoreUrl, playStoreUrl, popup{ enabled, delayMs, app and news copy }
nav, cta    header links and button
footer      address, handles, website, patron line, club name
home        seo, hero, tribute, event gallery, land, story and course link, membership, game and scoreboard preview, caddies and lounge, app, finale
course      seo, header, holes[18] { par, metersMen, metersWomen, index, plan, note }, scorecard text
membership  seo, header, steps, includes, live plans note, local-preview plans, application copy and preview-only notices
book        seo, first/last tee, interval, max players, days ahead, blocked times, live and local-preview messages
newsPage    seo, header text, local-preview article and notices for /news
media[]     id, file, alt, kind   (files live in data/uploads and are served from /media/<file>)
```

A content file saved before news, scores and plans moved to the admin stays valid: removed keys are ignored and new fields have defaults.

Image slots hold a media id (for example `aerial-green`), never a path. Replace the file in the Media library and every slot that uses it updates.

Other state in `data/`:

- `submissions.json` holds tee requests, membership applications, subscribers and the activity log. Seeded with clearly marked **sample** rows.
- `uploads/` holds photographs, the crest, the app captures and the booking video.

Writes are atomic (temp file, fsync, rename) and serialised inside the process. The CMS sends the revision it loaded; if someone else saved first the save is refused (409) instead of overwriting. A damaged `content.json` falls back to the seed copy so the site stays up.

Rules for editors:

- News body is plain text. A blank line starts a paragraph, `## ` starts a heading, `> ` a quotation.
- Hole `par`, `metersMen`, `metersWomen` and `index` come from the club scorecard (par 72; gents' tees 5,495 m, ladies' tees 4,899 m). A blank value shows "To confirm" instead of an invented figure. Edit them under Pages, Course, Holes.
- Scores marked "Sample data" show a tag on the public scoreboard. Replace them with official results and turn the flag off.
- Booking availability is derived from the first/last tee, interval, blocked times (`HH:MM` every day, or `YYYY-MM-DD HH:MM`), past times and requests that are not declined. Local fallback times are always labelled Sample; live availability is not.

## Public API

| Route | |
| --- | --- |
| `GET /api/content` | public content (drafts omitted) |
| `GET /api/availability` / `?date=YYYY-MM-DD` | hero summary / all slots for a day |
| `POST /api/tee-requests` | tee time request. 201 `{ref}`, 409 with nearest open times if taken, 422 with field errors |
| `POST /api/applications` | membership application |
| `POST /api/subscribe` | club news sign-up |
| `/api/cms/*` | CMS only (401 when signed out) |

## Popups and motion

On the first load of a session, after the delay in Brand and SEO (1.4 s by default), "Your tee sheet, in your pocket." opens. Closing it or choosing a store opens the club-news sign-up. Both are modal dialogs (focus moves in and is trapped, Escape closes, the page behind is inert) and become bottom sheets on phones. Dismissal is remembered: the app popup once per session (`sessionStorage`), the sign-up for seven days after dismissal and for good after subscribing (`localStorage`). Add `?popup=reset` to the URL to see them again. They never open inside `/cms` or the CMS preview frame.

The ball drops into the cup on the hero, on Membership, on the Scoreboard, on booking confirmation and in the footer sign-up. With `prefers-reduced-motion` the ball is simply already in the cup and nothing slides.

## Tests

```bash
npm test          # vitest: content store, validation, auth tokens, popup rules, availability, scores, CSV
npm run e2e       # Playwright against the running server on :3100 (backs up and restores data/)
npm run shots     # screenshots of the public pages into .run/shots
```

## Deploying

It is a standard Node server (`next build`, then `next start`, or the standalone output in the `Dockerfile`). Needs Node 20 or newer, and a writable data folder that survives restarts (a mounted volume, not an ephemeral container disk).

Required environment in production:

| Variable | |
| --- | --- |
| `API_BASE_URL` | the club's backend, e.g. `https://api.tybigrcc.ng/api/v1`: news, plans, applications, tournaments, the CMS password |
| `WEBSITE_SITE_KEY` | shared secret the site sends to the backend when checking the CMS password; the same value is set on the backend |
| `SCOREBOARD_URL` | the public scoreboard site; `/scoreboard` redirects there (308) |
| `ADMIN_URL` | the admin console, linked from "Managed in the admin" |
| `SITE_URL` | the website's public origin, for Open Graph, sitemap and robots |
| `SESSION_SECRET` | 32+ random characters; signs the CMS session cookie |
| `CMS_PASSWORD` | bootstrap only, until a password is set in the admin (the development default is refused) |
| `DATA_DIR` | optional; where `content.json`, `submissions.json` and `uploads/` live |

Put it behind HTTPS (the session cookie is `Secure` in production and HSTS is sent). Run a single instance, because writes are serialised in-process and the sign-in throttle is in memory. Back up the data folder; it is the whole site. `robots.txt` and `sitemap.xml` are generated from `SITE_URL` and the published news.

Before going live, check: `npm test`, `npm run build`, `npm run e2e` against a production start, and set the real social handles and store links under Brand and SEO and Navigation and footer.

## Known simplifications

- Single administrator; role accounts (Editor, Marshal, Starter) are listed but not built.
- "Publish" is a draft/published flag on news posts plus preview mode. Page copy saves live.
- Tee requests are requests only; there is no live link to the club's tee sheet. Members book instantly in the app.
- Subscribers, tee requests and applications are stored in the CMS, and no email is sent from here: staff check the CMS (Tee sheet, Applications, Subscribers) and answer by phone, WhatsApp or email.
- Images are served from disk with a short cache; put a CDN in front if traffic grows.
