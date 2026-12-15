# golfApp-backend

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Atlas CLI (for local development)

### Install Atlas CLI
```bash
# macOS
brew install ariga/tap/atlas

# Linux
curl -sSL https://atlasgo.sh | sh

# Windows
winget install ariga.atlas
```

### Start the Application
```bash
# Start all services (app, database, redis, minio)
make up

# Or start specific environment
make up env=dev
make up env=staging
make up env=prod
```

### Database Migrations
```bash
# Generate new migration (runs locally)
make migration env=dev

# Apply migrations (runs in Docker)
make migrate env=dev

# Show schema diff (runs locally)
make diff env=dev

# Initialize migrations (runs locally)
make migrate-init env=dev
```

### Other Commands
```bash
# View logs
make logs env=dev

# Stop services
make down env=dev

# Get help
make help
```

## Security And Release Gates
```bash
# Static checks + SAST + dependency audit
make security-ci

# Production configuration preflight
make preflight-prod

# Full release gate (unit + integration + critical-skip enforcement)
BASE_URL=http://localhost:3804 make ci-release-gate
```

## CI/CD Notes
- Tests workflow runs security gates and release gate.
- Staging and production deploy workflows require tests to pass first.
- Critical skipped-suite enforcement:
  - `script/ci/check_critical_skips.py`
  - `reports/integration-junit.xml` produced by release-gate integration run.

## Environment Variables
Configure your environment in `.envs/{env}/.env.*` files.

## WebSocket Event Contracts
- `round:{roundId}:scores`
  - Event: `round_scores_update`
  - Payload includes a full `round` snapshot used by live scoreboards.
  - Participant leaderboard fields include: `position`, `positionDisplay`, `gross`, `net`, `scoreToPar`, `todayGross`, `todayToPar`, `thru`, `thruDisplay`.

- `round:{roundId}:score_events`
  - Event: `round_score_event`
  - Incremental payload with `sequence` and `event.saved[]` entries for cursor-based sync.

- `tournament:{tournamentId}:scoreboard`
  - Event: `tournament_scoreboard_update`
  - Payload contains `scoreboard.tournament`, `scoreboard.rounds`, `scoreboard.cutline`, `scoreboard.entries[]`.
  - `entries[].roundSplits` is keyed by round number (`r1`, `r2`, `r3`, ...) based on rounds linked to the tournament.

- Contract endpoint:
  - `GET /api/v1/tournaments/{tournament_id}/scoreboard/schema/`
  - Returns websocket channel name, field guide, payload schema, and a live payload example for frontend integration.

## Monorepo (TYB) notes

This backend now lives at `apps/api` inside the TYB pnpm/turbo monorepo (root: `../..`).
It is Python/FastAPI and is intentionally NOT a pnpm workspace package — it keeps its
own Poetry environment and Docker Compose stack.

Quick start from the monorepo root:

```bash
# 1. Copy example envs (dev defaults are gitignored)
cp apps/api/.envs/dev/.env.*.example ... # see apps/api/.envs/dev/*.example

# 2. Backend via Docker (Postgres + Redis + MinIO + API)
cd apps/api && docker compose up --build

# 3. Or run the API process directly
cd apps/api && poetry install && poetry run uvicorn src.main:app --reload

# Health check
curl http://localhost:8000/api/v1/ping/
```

The mobile app (`apps/mobile`) talks to this API through `@tyb/api-client`
(`packages/api-client`). Set `EXPO_PUBLIC_API_URL` / `EXPO_PUBLIC_WS_URL` in
`apps/mobile/.env` to point at this server (e.g. `http://10.0.2.2:8000` for the
Android emulator, `http://localhost:8000` for iOS simulator / web).

### WebSocket events
- `round:{roundId}:scores` → `round_scores_update` (full round snapshot)
- `tournament:{tournamentId}:scoreboard` → `tournament_scoreboard_update`
- `tournament:{tournamentId}:score_events` → `tournament_score_event`
Contract docs: `src/../websocket-doc.md` (kept at monorepo `docs/api-websocket.md`).
