# Tournament Full E2E Flow (Admin + User + Live Scoring)

## Context

This flow separates concerns clearly:

- Admin controls tournament configuration, participant approval, scorer permissions, and official scoring operations.
- Users can discover tournaments, register, and consume live competition views.
- Marshals/officials can score only within scopes explicitly approved by admin.

Core rule: registration is not equivalent to playable membership. Only confirmed participants are treated as active tournament participants.

## 1) End-to-End Flow

1. Admin creates tournament: `POST /tournaments/`
2. Users list/view tournaments:
   - `GET /tournaments/`
   - `GET /tournaments/{tournament_id}/`
3. User registers:
   - `POST /tournaments/{tournament_id}/register/`
   - If `entryFee=0`: registration can proceed without payment.
   - If `entryFee>0`: payment initialize/confirm flow is required.
4. Admin reviews/approves or rejects:
   - `GET /tournaments/{tournament_id}/registrations/`
   - `PATCH /tournaments/registrations/{registration_id}/status/`
5. Admin can directly add participants (existing account/TYBID/email/guest):
   - `POST /tournaments/{tournament_id}/participants/`
6. Admin can assign scoring permissions for marshal/official:
   - `PATCH /tournaments/registrations/{registration_id}/scoring-permissions/`
7. Admin creates tournament round:
   - `POST /tournaments/{tournament_id}/rounds/`
8. Scoring:
   - Admin scoring: `POST /tournaments/{tournament_id}/rounds/{round_id}/scores/`
   - Scoped marshal/official scoring: `POST /tournaments/{tournament_id}/rounds/{round_id}/scores/entry/`
9. Live viewing:
   - WebSocket channels:
     - `round:{round_id}:scores`
     - `tournament:{tournament_id}:scoreboard`
     - `tournament:{tournament_id}:score_events`
   - HTTP views:
     - `GET /tournaments/{tournament_id}/leaderboard/`
     - `GET /tournaments/{tournament_id}/scoreboard/`
     - `GET /tournaments/{tournament_id}/score-events/?since_seq=<n>&limit=<m>`

### Flow outcome by state

- `pending`: registration exists but not yet eligible for competition actions.
- `confirmed`: participant is eligible for round inclusion/leaderboard/scoreboard participation.
- `cancelled` or `waitlisted`: not eligible for scoring/competition operations.

---

## 2) Tournament Create (Admin)

Endpoint: `POST /tournaments/` (admin/staff only)

### Why this step exists

Tournament creation is a single source-of-truth setup stage. The richer metadata (format, fees, rounds, handicaps, prizes, cut rules) avoids ad-hoc tournament behavior later in scoring and ranking.

### Required fields

- `name` (string)
- `startDate` or `start_date` (date)
- `endDate` or `end_date` (date)
- `tournamentType` or `tournament_type` (string)
- `format` (string)

### Optional fields

- `description`
- `status`
- `registrationStartDate` / `registration_start_date`
- `registrationEndDate` / `registration_end_date`
- `venueName` / `venue_name`
- `courseName` / `course_name`
- `courseId` / `course_id`
- `maxParticipants` / `max_participants`
- `minParticipants` / `min_participants`
- `maxTeams` / `max_teams`
- `teamSize` / `team_size`
- `entryFee` / `entry_fee`
- `currency`
- `purseAmount` / `purse_amount`
- `handicapRequired` / `handicap_required`
- `minHandicap` / `min_handicap`
- `maxHandicap` / `max_handicap`
- `handicapAllowance` / `handicap_allowance`
- `holesPerRound` / `holes_per_round`
- `numberOfRounds` / `number_of_rounds`
- `scoringType` / `scoring_type`
- `scoringMode` / `scoring_mode`
- `teeTimeMode` / `tee_time_mode`
- `cutEnabled` / `cut_enabled`
- `cutAfterRound` / `cut_after_round`
- `cutTopN` / `cut_top_n`
- `divisions` (array)
- `flights` (array)
- `prizes` (array)
- `sponsorships` (array)
- `payoutRules` / `payout_rules` (object)
- `rules`
- `playoffRules` / `playoff_rules`
- `termsAndConditions` / `terms_and_conditions`
- `registrationRequiresApproval` / `registration_requires_approval`
- `isPublic` / `is_public`
- `participants` (inline participant onboarding at create time)

### Full sample payload (includes inline players + marshal scopes + guest)

```json
{
  "name": "July Championship",
  "description": "Production championship event",
  "tournamentType": "stroke_play",
  "format": "individual",
  "status": "open_registration",
  "registrationStartDate": "2026-06-01T00:00:00Z",
  "registrationEndDate": "2026-07-09T23:59:59Z",
  "startDate": "2026-07-10",
  "endDate": "2026-07-13",
  "venueName": "Ikoyi Club",
  "courseName": "Championship Course",
  "courseId": "550e8400-e29b-41d4-a716-446655440000",
  "maxParticipants": 120,
  "minParticipants": 2,
  "maxTeams": 30,
  "teamSize": 4,
  "entryFee": 10000,
  "currency": "NGN",
  "purseAmount": 1000000,
  "handicapRequired": true,
  "minHandicap": 0,
  "maxHandicap": 36,
  "handicapAllowance": 95,
  "holesPerRound": 18,
  "numberOfRounds": 4,
  "scoringType": "stroke",
  "scoringMode": "gross",
  "teeTimeMode": "tee_times",
  "cutEnabled": true,
  "cutAfterRound": 2,
  "cutTopN": 70,
  "divisions": [{ "name": "Open", "eligibility": "all" }],
  "flights": [{ "name": "Championship Flight" }],
  "prizes": [
    { "position": 1, "amount": 500000, "description": "Winner" },
    { "position": 2, "amount": 300000, "description": "Runner-up" }
  ],
  "sponsorships": [{ "name": "Main Sponsor", "tier": "gold", "value": 250000 }],
  "payoutRules": { "method": "fixed", "ties": "split_evenly" },
  "rules": "USGA Rules of Golf apply",
  "playoffRules": "Sudden death on hole 18",
  "termsAndConditions": "All participants must check in before tee time",
  "registrationRequiresApproval": true,
  "isPublic": true,
  "participants": [
    {
      "accountId": "550e8400-e29b-41d4-a716-446655440033",
      "registrationRole": "player",
      "approvalNote": "Seeded participant"
    },
    {
      "tybid": "JO/001",
      "registrationRole": "marshal",
      "scoringScopes": [
        { "scopeType": "tournament" },
        {
          "scopeType": "team",
          "teamId": "92abf529-82c3-4c97-b49d-2443128769e8"
        },
        {
          "scopeType": "player",
          "playerAccountId": "550e8400-e29b-41d4-a716-446655440033"
        }
      ],
      "approvalNote": "Marshal with mixed scopes"
    },
    {
      "email": "guest_tour@example.com",
      "guest": true,
      "firstName": "Guest",
      "lastName": "Player",
      "registrationRole": "player",
      "handicap": 12.3
    }
  ]
}
```

### Notes

- Inline `participants` is optional. You can create the tournament first, then onboard participants later.
- When inline participants include marshal/official with `scoringScopes`, permissions are assigned during onboarding if approved.

---

## 3) User Registration (Free vs Paid)

Endpoint: `POST /tournaments/{tournament_id}/register/`

### Why this step exists

Self-registration lets users opt into a tournament, but admin remains the final gate for participation quality/control.

### Required fields

- Free tournament (`entryFee=0`): no payment provider required.
- Paid tournament (`entryFee>0`): payment provider/callback inputs required by your payment flow.

### Optional fields

- `registrationRole` / `registration_role`:
  - `player` (default), `marshal`, `official`, `spectator`
- `requestedScopes` / `requested_scopes`:
  - for marshal/official request intent, reviewed by admin
- `registrationMetadata` / `registration_metadata`
- `accountAllocations` / `account_allocations` (if used by your payment split flow)

### Paid registration sample

```json
{
  "provider": "paystack",
  "callbackUrl": "https://app.example.com/payments/complete",
  "registrationRole": "player",
  "requestedScopes": [
    {
      "scopeType": "player",
      "playerAccountId": "550e8400-e29b-41d4-a716-446655440033"
    }
  ],
  "registrationMetadata": {
    "note": "player self registration"
  }
}
```

### Behavior

- `entryFee=0`: registration can proceed without payment.
- `entryFee>0`: payment must be initialized/confirmed before final confirmation.

### Operational context

- Free tournaments reduce friction, but still keep approval control if enabled.
- Paid tournaments ensure only completed payment registrations advance toward confirmation.

---

## 4) Admin Direct Participant Onboarding

Endpoint: `POST /tournaments/{tournament_id}/participants/` (admin/staff only)

### Why this step exists

Admin onboarding supports real-world operations where participants may come from different sources (existing members, TYBID references, guests, or imported lists).

### Top-level fields

- `approve` (optional, boolean; default false)
- `participants` (required, array)

### Participant resolution options (one of)

1. `account_id` or `accountId`
2. `tybid`
3. `email` (existing account lookup)
4. guest payload (`guest=true` + guest profile data)

### Participant role/scoring fields (all accepted in same payload)

- `registrationRole` or `registration_role`:
  - `player`, `marshal`, `official`, `spectator`
- `scoringScopes` or `scoring_scopes` (for marshal/official, usually with `approve=true`):
  - tournament scope: `{ "scopeType": "tournament" }`
  - team scope: `{ "scopeType": "team", "teamId": "..." }`
  - player scope: `{ "scopeType": "player", "playerAccountId": "..." }`
- `approvalNote` or `approval_note` (optional)

### Full sample payload (all supported variants in one request)

```json
{
  "approve": true,
  "participants": [
    {
      "account_id": "550e8400-e29b-41d4-a716-446655440041",
      "registrationRole": "player",
      "approvalNote": "Existing account by ID"
    },
    {
      "tybid": "JO/001",
      "registration_role": "marshal",
      "scoringScopes": [
        { "scopeType": "tournament" },
        {
          "scopeType": "team",
          "teamId": "92abf529-82c3-4c97-b49d-2443128769e8"
        },
        {
          "scopeType": "player",
          "playerAccountId": "550e8400-e29b-41d4-a716-446655440033"
        }
      ],
      "approval_note": "Existing account by TYBID + immediate scoring scopes"
    },
    {
      "email": "existing_user@example.com",
      "registrationRole": "official",
      "scoringScopes": [
        {
          "scopeType": "player",
          "playerAccountId": "550e8400-e29b-41d4-a716-446655440052"
        }
      ]
    },
    {
      "email": "guest@example.com",
      "guest": true,
      "first_name": "Guest",
      "last_name": "Player",
      "handicap": 12.4,
      "registrationRole": "player"
    }
  ]
}
```

### Approval behavior when `approve=true`

- registration status becomes `confirmed`
- `source=admin`
- `registered_by_admin=true`
- `approved_by` is set to acting admin/staff

### Operational context

- Use this endpoint for bulk onboarding and immediate operational readiness.
- This is also where marshal/official scopes can be attached early so scoring can begin without extra setup calls.

---

## 5) Admin Update Tournament

Endpoint: `PATCH /tournaments/{tournament_id}/` (admin/staff only)

Purpose: edit tournament config post-creation (dates, fee, metadata, scoring config, publication/status controls, etc).

Typical use cases:

- shift registration or event dates
- adjust fee/purse/rules
- publish/unpublish or move lifecycle status

---

## 6) Scoring and Live Updates

### Scoring model context

Scoring is designed for simultaneous play across holes and groups. Writes are independent per player/hole, so players can be on different holes at the same time without blocking each other.

### Admin scoring endpoint

- `POST /tournaments/{tournament_id}/rounds/{round_id}/scores/`

Sample:

```json
{
  "scores": [
    { "account_id": "uuid-1", "hole_number": 1, "strokes": 4 },
    { "account_id": "uuid-2", "hole_number": 1, "strokes": 5 }
  ]
}
```

### Scoped scorer endpoint (marshal/official/admin)

- `POST /tournaments/{tournament_id}/rounds/{round_id}/scores/entry/`

Accepted score-entry controls:

- `expectedScoreVersion` / `expected_score_version` (optional optimistic concurrency)
- `overrideLock` / `override_lock` (admin override for locked round/tournament)
- `reason` (optional write reason)
- `rateLimitOverride` / `rate_limit_override` (test-only deterministic limiter override)

Sample:

```json
{
  "scores": [
    {
      "accountId": "550e8400-e29b-41d4-a716-446655440033",
      "holeNumber": 5,
      "strokes": 4,
      "expectedScoreVersion": 1,
      "reason": "marshal live entry"
    }
  ],
  "overrideLock": false
}
```

### Live channels

- `round:{round_id}:scores` (live score updates)
- `tournament:{tournament_id}:scoreboard` (live scoreboard updates)
- `tournament:{tournament_id}:score_events` (sequenced score events)

### Reliability behavior

- Live websocket stream is low-latency fanout.
- `score-events` endpoint + sequence cursor provides replay after reconnect.
- Scoreboard endpoint provides authoritative snapshot for state resync.

### WebSocket subscription example

```json
{
  "type": "subscribe",
  "channel": "tournament:0298a784-4ac6-42b3-b509-bc1e507237da:scoreboard"
}
```

---

## 7) Tournament Scoreboard (Big Screen)

Endpoint: `GET /tournaments/{tournament_id}/scoreboard/`

Response row includes fields for live golf display:

- `position` / `positionLabel`
- `player` (name/TYBID/profile/handicap as available)
- `toPar` / `toParLabel`
- `today` / `todayLabel`
- `thru` (`1..18` or `F`)
- `totalStrokes`
- `parPlayed`
- `holesPlayed`
- `rounds` (per-round breakdown)

Ordering is ranking-first and updates as new scores arrive.

### Display flow recommendation

1. Open screen and fetch scoreboard snapshot via HTTP.
2. Subscribe to `tournament:{tournament_id}:scoreboard` and `tournament:{tournament_id}:score_events`.
3. If `tournament_score_event` arrives without a matching `tournament_scoreboard_update`, treat it as a realtime signal and refetch the HTTP snapshot (throttled).
4. On reconnect, replay from `score-events` cursor and refetch snapshot if needed.

---

## 8) Admin + User Visibility Endpoints

- Admin:
  - `GET /tournaments/{tournament_id}/registrations/`
  - `PATCH /tournaments/registrations/{registration_id}/status/`
  - `PATCH /tournaments/registrations/{registration_id}/scoring-permissions/`
  - `GET /tournaments/{tournament_id}/score-events/`
  - `GET /tournaments/{tournament_id}/scoring-dashboard/`
- User:
  - `GET /tournaments/`
  - `GET /tournaments/{tournament_id}/`
  - `GET /tournaments/{tournament_id}/leaderboard/`
  - `GET /tournaments/{tournament_id}/scoreboard/`
  - `GET /tournaments/{tournament_id}/my-scoring-permissions/`

---

## 9) Normal Round Scoring Compatibility

Normal rounds are compatible with the same score consistency model:

- `POST /rounds/{round_id}/scores/` supports `expectedScoreVersion` checks.
- `GET /rounds/{round_id}/score-events/?since_seq=<n>&limit=<m>` supports replay.
- realtime score event stream is available for normal rounds too.

This keeps normal game scoring and tournament scoring behavior consistent for clients and operational tooling.
