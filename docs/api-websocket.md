# WebSocket + Live Rounds (tyb-management)

This document describes the current WebSocket client implementation in this repo (management app) and how it relates to live rounds, scoring, scoreboard snapshots, and event replay. It is written to guide another AI implementing the same behavior on mobile.

## Source of truth in this repo

- WebSocket client + channel subscriptions: `src/hooks/use-dashboard-realtime.ts`
- Tournament live ops (HTTP): `src/api/agents/tournament.ts`
- Tournament operational UI (marshal mode + scoreboard/event replay): `src/features/tournaments/components/tournament-workflow-panels.tsx`
- Tournament E2E contract notes: `tournament-workflow.md`

## WebSocket URL + auth

The client reads the base URL from:

- `NEXT_PUBLIC_WS_URL`

Connection URL format:

- `WS_URL?token=<ACCESS_TOKEN>`

Code path:

- `src/hooks/use-dashboard-realtime.ts` creates the socket via:
  - `new WebSocket(\`\${url}?token=\${encodeURIComponent(token)}\`)`

### Token source

In the management app, the access token is read from a cookie:

- `Cookies.get(COOKIE_KEYS.ACCESS_TOKEN)`

For mobile, the equivalent is typically “read the current access token from secure storage”, then connect using the same `?token=` query parameter.

## Client → server messages (requests)

The client sends only subscription control messages:

### Subscribe

```json
{ "type": "subscribe", "channel": "dashboard:overview" }
```

### Unsubscribe

```json
{ "type": "unsubscribe", "channel": "round:<ROUND_ID>:scores" }
```

Notes:

- The hook re-subscribes to all known channels on reconnect.
- Channels include:
  - “default channels” (dashboard sections) when enabled
  - “manual channels” added by feature code (currently `round:<id>:scores`)

## Server → client messages (events)

The hook currently handles 3 message types:

### 1) `dashboard_section_update`

Shape:

```json
{
  "type": "dashboard_section_update",
  "timestamp": "2026-05-18T10:00:00Z",
  "section": "overview",
  "data": {}
}
```

Behavior:

- Updates the corresponding section in the in-memory dashboard snapshot.
- Special-case: when `section === "round_scores"`, it also attempts to interpret `data` as a full “round scores payload” and stores it as `latestRound`.

### 2) `dashboard_update`

Shape:

```json
{
  "type": "dashboard_update",
  "timestamp": "2026-05-18T10:00:00Z",
  "sections": ["overview", "rounds"],
  "data": {
    "overview": {},
    "rounds": []
  }
}
```

Behavior:

- Applies the update for each key in `sections`.
- Special-case: if the key is `round_scores`, it also attempts to interpret that payload as a full “round scores payload” and stores it as `latestRound`.

### 3) `round_scores_update`

Shape:

```json
{
  "type": "round_scores_update",
  "timestamp": "2026-05-18T10:00:00Z",
  "roundId": "<ROUND_ID>",
  "round": { "id": "<ROUND_ID>", "participants": [] }
}
```

Behavior:

- If `round` exists, stores it as `latestRound`.

#### Observed payload (May 18, 2026)

In practice, `round` can be a rich full snapshot with embedded objects (creator account, game format, scorecard, settings, etc.). Example (trimmed):

```json
{
  "type": "round_scores_update",
  "timestamp": "2026-05-18T17:22:07.756652",
  "roundId": "176d3251-e7bf-4b4f-abb6-70fd6a5f5ec4",
  "round": {
    "id": "176d3251-e7bf-4b4f-abb6-70fd6a5f5ec4",
    "name": "Casual Round",
    "type": "regular",
    "code": "RND94D89E2",
    "startDate": "2026-05-03",
    "startTime": "13:13:02",
    "holeType": "full_18",
    "holeCount": 18,
    "startingHole": 1,
    "isComplete": false,
    "createdAt": "2026-05-03T13:13:30.169655+01:00",
    "updatedAt": "2026-05-03T13:13:30.169655+01:00",
    "createdBy": "550e8400-e29b-41d4-a716-446655440042",
    "createdByAccount": {
      "id": "550e8400-e29b-41d4-a716-446655440042",
      "accountType": "admin"
    },
    "gameFormatId": "3755f820-f40f-443b-94f2-9641f5c8a158",
    "gameFormat": {
      "id": "3755f820-f40f-443b-94f2-9641f5c8a158",
      "name": "Stroke Play"
    },
    "participants": [{ "accountId": "..." }],
    "roundSettings": {
      "scoreEntryMode": "scattered",
      "display": { "scorecardViewType": "carousel" }
    },
    "scorecardId": "550e8400-e29b-41d4-a716-446655440100",
    "scorecard": { "holes": [{ "holeNumber": 1, "par": 4 }] },
    "settings": "{\"name\":\"Casual Round\",\"round_type\":\"regular\",...}"
  }
}
```

Mobile implementation notes:

- Treat `round` as an authoritative full snapshot, but be resilient to extra keys and nested objects.
- Prefer parsing only the fields you need for UI (participants + scores + scorecard holes + settings); keep the raw payload for debugging if needed.

## Channels

### Default dashboard channels

When `useDashboardRealtime({ includeDefaultChannels: true })` is enabled, it subscribes to:

- `dashboard:overview`
- `dashboard:memberships`
- `dashboard:payments`
- `dashboard:revenue`
- `dashboard:tee_time_utilization`
- `dashboard:player_performance`
- `dashboard:handicap_progression`
- `dashboard:tournaments`
- `dashboard:rounds`
- `dashboard:round_scores`
- `dashboard:leaderboards`

### Manual channel: round live scores

The hook provides:

- `subscribeToRoundScores(roundId)` → subscribes to: `round:<ROUND_ID>:scores`
- `unsubscribeFromRoundScores(roundId)` → unsubscribes from: `round:<ROUND_ID>:scores`

This is the primary “live round” channel used by the current client.

### Tournament live channels (not currently subscribed in management hook)

The repo-level flow documentation (`tournament-workflow.md`) refers to additional channels which may exist server-side:

- `tournament:<TOURNAMENT_ID>:scoreboard`
- `tournament:<TOURNAMENT_ID>:score_events`

The current management WebSocket hook does not subscribe to these channels yet; instead, the management UI fetches those views via HTTP endpoints (below).

For a mobile implementation, prefer:

- Use the WebSocket channels if available server-side
- Always keep HTTP fallbacks for resync and initial load

## Round scores payload (what “live round” delivers)

The management client treats `round_scores` data and `round_scores_update.round` as an opaque “round scores payload” and uses it as a full snapshot of a round.

Expected (current) shape is defined in:

- `src/hooks/use-dashboard-realtime.ts` → `RoundScoresPayload`

Important fields (mobile should treat missing fields as normal):

- `id` (string, required by the normalizer)
- `name` (string)
- `holeType`, `holeCount`, `startDate`, `startTime`
- `tournamentId`, `tournamentName`
- `participants[]`
  - `accountId` (string)
  - identity fields: `firstName`, `lastName`, `username`, `profileImageUrl`, `handicap`
  - `totalStrokes`
  - `scores[]` where each score item can include:
    - `holeNumber`, `strokes`, `par`, `hcp`, `net`
    - `createdAt`, `updatedAt`

Mobile rendering strategy:

- Treat the payload as an authoritative snapshot for the round.
- Render a “scorecard” view by grouping `participants[].scores[]` by player and ordering by `holeNumber`.
- Keep this view separate from scoreboard/leaderboard (see next section).

## Scoreboard vs scorecard (important distinction)

- **Scorecard**: per-player, per-hole strokes (hole-by-hole scoring grid).
  - In this repo, “live round scores payload” supports scorecard rendering.
- **Scoreboard**: tournament standings snapshot (“position”, “toPar”, “thru”, “today”, totals).
  - This is a tournament-level aggregate view and is not the same as a scorecard.

HTTP source of truth for scoreboard snapshot:

- `GET /tournaments/{tournament_id}/scoreboard`
  - client: `getTournamentScoreboard()` in `src/api/agents/tournament.ts`

## Score events (replay/resync)

Score events are for:

- resyncing state after reconnect
- “what changed since sequence N” replay

HTTP endpoint:

- `GET /tournaments/{tournament_id}/score-events/?since_seq=<n>&limit=<m>`
  - client: `getTournamentScoreEvents()` in `src/api/agents/tournament.ts`

Operational pattern (mobile):

1. Load initial scoreboard snapshot (`/scoreboard`) and/or round snapshot (HTTP endpoint if you have one).
2. Open WebSocket and subscribe to the live channels.
3. Track last seen `seq` from score events (when your API returns it).
4. On reconnect, query `/score-events/?since_seq=<lastSeq>` to replay missed events, then refresh `/scoreboard`.

## Writing scores (marshal / official / admin)

This repo supports two write paths:

- Admin write: `POST /tournaments/{tournament_id}/rounds/{round_id}/scores`
- Scoped write (marshal/official/admin): `POST /tournaments/{tournament_id}/rounds/{round_id}/scores/entry/`

Client functions:

- `submitTournamentRoundScores()` (admin)
- `submitTournamentScoreEntry()` (scoped)

The UI entry form (marshal mode) builds a payload like:

```json
{
  "overrideLock": false,
  "scores": [
    {
      "accountId": "<PLAYER_ACCOUNT_ID>",
      "holeNumber": 1,
      "strokes": 4,
      "expectedScoreVersion": 12,
      "reason": "optional"
    }
  ]
}
```

Mobile guardrails:

- Prefer the scoped endpoint for marshal/official users.
- Use the “my scoring permissions” endpoint to understand what a marshal is allowed to score.
- Expect concurrency/locking; use `expectedScoreVersion` when you have it and surface conflicts to the user.

## Suggested mobile implementation outline

1. **Initial load**
   - Fetch the tournament scoreboard (`GET /scoreboard`).
   - Fetch “my scoring permissions” and “my scoring dashboard” for marshal views.
2. **Open socket**
   - Connect to `NEXT_PUBLIC_WS_URL?token=<access_token>`.
   - Subscribe to round channel(s) the UI needs:
     - `round:<roundId>:scores`
   - (If supported server-side) subscribe to:
     - `tournament:<tournamentId>:scoreboard`
     - `tournament:<tournamentId>:score_events`
3. **Handle messages**
   - Parse JSON, switch on `type`.
   - If `round_scores_update`, replace your local round state.
   - If `dashboard_section_update` for `round_scores`, treat `data` as a full round snapshot.
4. **Reconnect + resync**
   - Reconnect on close with a backoff.
   - Re-subscribe to previously selected channels.
   - Pull `/score-events/?since_seq=...` and then refresh `/scoreboard`.
5. **Write scores**
   - POST score entries as the marshal.
