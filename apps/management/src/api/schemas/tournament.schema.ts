import { z } from 'zod';

const jsonObjectSchema = z.record(z.string(), z.unknown());
const uuidish = z
  .string()
  .regex(/^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/);

const nullableNumberInput = z.union([z.number(), z.string(), z.null(), z.undefined()]).transform((value) => {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string' && value.trim().length > 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
});

const normalizedText = z.union([z.string(), z.number(), z.boolean(), z.null(), z.undefined()]).transform((value) => {
  if (value === null || value === undefined) return null;
  return String(value);
});

// Prize Schema
export const prizeSchema = z.object({
  position: z.number().int().positive(),
  prizeType: z.string().optional(),
  description: z.string().optional(),
  amount: z.number().optional(),
});

const normalizedPrizesSchema = z
  .union([z.array(prizeSchema), z.string(), z.null(), z.undefined()])
  .transform((value): Prize[] => {
    if (!value) return [];
    if (Array.isArray(value)) return value;

    if (typeof value === 'string' && value.trim().length > 0) {
      try {
        const parsed = JSON.parse(value);
        if (Array.isArray(parsed)) {
          return parsed.reduce<Prize[]>((acc, item) => {
            const result = prizeSchema.safeParse(item);
            if (result.success) {
              acc.push(result.data);
            }
            return acc;
          }, []);
        }
      } catch {
        return [];
      }
    }

    return [];
  });

// Team Member Schema
export const teamMemberSchema = z.union([
  uuidish, // Simple accountId
  z.object({
    accountId: uuidish,
    role: z.string().optional(),
  }),
]);

// Team Schema
export const teamSchema = z.object({
  teamName: z.string(),
  members: z.array(teamMemberSchema),
});

export const tournamentTeamMemberSchema = z.object({
  id: uuidish.optional(),
  accountId: uuidish.optional(),
  role: z.string().optional().nullable(),
  joinedAt: z.string().optional().nullable(),
  firstName: z.string().optional().nullable(),
  lastName: z.string().optional().nullable(),
  username: z.string().optional().nullable(),
  profileImageUrl: z.string().optional().nullable(),
});

export const tournamentTeamSchema = z.object({
  id: uuidish.optional(),
  tournamentId: uuidish.optional(),
  teamName: z.string(),
  status: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  members: z.array(tournamentTeamMemberSchema).optional(),
});

// Tournament Schema
export const tournamentSchema = z.object({
  id: uuidish,
  name: z.string(),
  description: z.string().optional().nullable(),
  tournamentCode: z.string().optional().nullable(),
  tournamentType: z
    .enum(['stroke_play', 'match_play', 'scramble', 'best_ball'])
    .optional(),
  format: z.string().optional().nullable(),
  status: z
    .enum(['draft', 'open_registration', 'registration_closed', 'in_progress', 'completed', 'cancelled'])
    .optional(),
  registrationStartDate: z.string().optional().nullable(),
  registrationEndDate: z.string().optional().nullable(),
  // When set, marshals/players cannot enter scores until this moment; admins always can.
  scoringOpensAt: z.string().optional().nullable(),
  startDate: z.string(),
  endDate: z.string(),
  venueName: z.string().optional().nullable(),
  courseName: z.string().optional().nullable(),
  courseId: uuidish.optional().nullable(),
  maxParticipants: z.number().int().positive().optional().nullable(),
  minParticipants: z.number().int().positive().optional().nullable(),
  maxTeams: z.number().int().positive().optional().nullable(),
  teamSize: z.number().int().positive().optional().nullable(),
  entryFee: z.number().optional().nullable(),
  entryFeeMember: z.number().optional().nullable(),
  entryFeeNonMember: z.number().optional().nullable(),
  currency: z.string().optional().nullable(),
  purseAmount: z.number().optional().nullable(),
  handicapRequired: z.boolean().optional().nullable(),
  minHandicap: z.number().optional().nullable(),
  maxHandicap: z.number().optional().nullable(),
  handicapAllowance: z.number().optional().nullable(),
  holesPerRound: z.number().int().positive().optional().nullable(),
  scoringType: z.string().optional().nullable(),
  scoringMode: z.string().optional().nullable(),
  teeTimeMode: z.string().optional().nullable(),
  cutEnabled: z.boolean().optional().nullable(),
  cutAfterRound: z.number().int().positive().optional().nullable(),
  cutTopN: z.number().int().positive().optional().nullable(),
  divisions: z.array(jsonObjectSchema).optional().nullable(),
  flights: z.array(jsonObjectSchema).optional().nullable(),
  sponsorships: z.array(jsonObjectSchema).optional().nullable(),
  payoutRules: jsonObjectSchema.optional().nullable(),
  prizes: normalizedPrizesSchema.optional(),
  rules: z.string().optional().nullable(),
  playoffRules: z.string().optional().nullable(),
  termsAndConditions: z.string().optional().nullable(),
  registrationRequiresApproval: z.boolean().optional().nullable(),
  numberOfRounds: z.number().int().nonnegative().optional().nullable(),
  participationType: z
    .enum(["all", "members_only", "non_members_only"])
    .optional()
    .nullable(),
  createdBy: uuidish.optional().nullable(),
  createdByAccount: z
    .object({
      id: uuidish,
      email: z.string().email().nullable().optional(),
      username: z.string().nullable().optional(),
      firstName: z.string().nullable().optional(),
      lastName: z.string().nullable().optional(),
      profileImageUrl: z.string().url().nullable().optional(),
      accountType: z.string().nullable().optional(),
    })
    .optional()
    .nullable(),
  isActive: z.boolean().optional().nullable(),
  isPublic: z.boolean().optional().nullable(),
  registeredCount: z.number().int().nonnegative().optional().nullable(),
  roundsCount: z.number().int().nonnegative().optional().nullable(),
  maxRoundNumber: z.number().int().nonnegative().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  rounds: z
    .array(
      z.object({
        id: uuidish.optional(),
        roundId: uuidish.optional().nullable(),
        round_id: uuidish.optional().nullable(),
        roundNumber: z.number().int().positive().optional(),
        round_number: z.number().int().positive().optional(),
        isFinalRound: z.boolean().optional().nullable(),
        is_final_round: z.boolean().optional().nullable(),
        isComplete: z.boolean().optional().nullable(),
        is_complete: z.boolean().optional().nullable(),
        roundName: z.string().optional().nullable(),
        round_name: z.string().optional().nullable(),
        roundDate: z.string().optional().nullable(),
        round_date: z.string().optional().nullable(),
        name: z.string().optional().nullable(),
        game_format_id: uuidish.optional().nullable(),
        start_date: z.string().optional().nullable(),
        startDate: z.string().optional().nullable(),
        start_time: z.string().optional().nullable(),
        startTime: z.string().optional().nullable(),
        hole_type: z.enum(['full_18', 'front_9', 'back_9']).optional().nullable(),
        holeType: z.enum(['full_18', 'front_9', 'back_9']).optional().nullable(),
        starting_hole: z.number().int().positive().optional().nullable(),
        startingHole: z.number().int().positive().optional().nullable(),
        end_date: z.string().optional().nullable(),
        endDate: z.string().optional().nullable(),
        notes: z.string().optional().nullable(),
        tournament_id: uuidish.optional().nullable(),
        tournamentId: uuidish.optional().nullable(),
      }).passthrough()
    )
    .optional()
    .nullable(),
  registrations: z.array(z.lazy(() => tournamentRegistrationSchema)).optional().nullable(),
  pendingRegistrations: z.array(z.lazy(() => tournamentRegistrationSchema)).optional().nullable(),
  pending_registrations: z.array(z.lazy(() => tournamentRegistrationSchema)).optional().nullable(),
  teams: z.array(tournamentTeamSchema).optional().nullable(),
});

export const scoringScopeSchema = z
  .object({
    scopeType: z.enum(['tournament', 'team', 'player']).optional(),
    scope_type: z.enum(['tournament', 'team', 'player']).optional(),
    teamId: uuidish.optional().nullable(),
    team_id: uuidish.optional().nullable(),
    playerAccountId: uuidish.optional().nullable(),
    player_account_id: uuidish.optional().nullable(),
    // Orthogonal per-hole restriction. Empty/absent = ALL holes (back-compatible).
    holeNumbers: z.array(z.number().int()).optional().nullable(),
    hole_numbers: z.array(z.number().int()).optional().nullable(),
  })
  .transform((scope) => ({
    scopeType: scope.scopeType ?? scope.scope_type ?? 'tournament',
    teamId: scope.teamId ?? scope.team_id ?? undefined,
    playerAccountId: scope.playerAccountId ?? scope.player_account_id ?? undefined,
    holeNumbers: scope.holeNumbers ?? scope.hole_numbers ?? undefined,
  }));

export const tournamentParticipantInputSchema = z.object({
  accountId: uuidish.optional(),
  account_id: uuidish.optional(),
  tybid: z.string().optional(),
  email: z.string().email().optional(),
  guest: z.boolean().optional(),
  firstName: z.string().optional(),
  first_name: z.string().optional(),
  lastName: z.string().optional(),
  last_name: z.string().optional(),
  phoneNumber: z.string().optional(),
  phone_number: z.string().optional(),
  handicap: z.number().optional(),
  registrationRole: z.enum(['player', 'marshal', 'official', 'spectator']).optional(),
  registration_role: z.enum(['player', 'marshal', 'official', 'spectator']).optional(),
  scoringScopes: z.array(scoringScopeSchema).optional(),
  scoring_scopes: z.array(scoringScopeSchema).optional(),
  approvalNote: z.string().optional(),
  approval_note: z.string().optional(),
});

// Create Tournament Request
export const createTournamentRequestSchema = z.object({
  name: z.string().min(1),
  description: z.string().optional(),
  tournamentType: z.enum(['stroke_play', 'match_play', 'scramble', 'best_ball']),
  format: z.string().min(1),
  status: z.enum(['draft', 'open_registration', 'registration_closed', 'in_progress', 'completed', 'cancelled']).optional(),
  registrationStartDate: z.string().optional(),
  registrationEndDate: z.string().optional(),
  // ISO timestamp; scoring is locked for non-admins until this moment. Null clears the lock.
  scoringOpensAt: z.string().nullable().optional(),
  startDate: z.string(),
  endDate: z.string(),
  venueName: z.string().optional(),
  courseName: z.string().optional(),
  courseId: uuidish.optional(),
  maxParticipants: z.number().int().positive().optional(),
  minParticipants: z.number().int().positive().optional(),
  maxTeams: z.number().int().positive().optional(),
  teamSize: z.number().int().positive().optional(),
  entryFee: z.number().nonnegative().optional(),
  // Separate member / non-member fees; null/omitted falls back to entryFee.
  entryFeeMember: z.number().nonnegative().nullable().optional(),
  entryFeeNonMember: z.number().nonnegative().nullable().optional(),
  currency: z.string().optional(),
  purseAmount: z.number().nonnegative().optional(),
  handicapRequired: z.boolean().optional(),
  minHandicap: z.number().optional().nullable(),
  maxHandicap: z.number().optional().nullable(),
  // Percent of the registration-frozen handicap used for net (0-100).
  handicapAllowance: z.number().min(0).max(100).optional(),
  holesPerRound: z.number().int().positive().optional(),
  scoringType: z.string().optional(),
  scoringMode: z.string().optional(),
  teeTimeMode: z.string().optional(),
  cutEnabled: z.boolean().optional(),
  cutAfterRound: z.number().int().positive().optional(),
  cutTopN: z.number().int().positive().optional(),
  divisions: z.array(jsonObjectSchema).optional(),
  flights: z.array(jsonObjectSchema).optional(),
  prizes: z.array(prizeSchema).optional(),
  sponsorships: z.array(jsonObjectSchema).optional(),
  payoutRules: jsonObjectSchema.optional(),
  rules: z.string().optional(),
  playoffRules: z.string().optional(),
  termsAndConditions: z.string().optional(),
  registrationRequiresApproval: z.boolean().optional(),
  numberOfRounds: z.number().int().positive().optional(),
  participationType: z
    .enum(["all", "members_only", "non_members_only"])
    .optional(),
  createdBy: uuidish.optional(),
  isActive: z.boolean().optional(),
  isPublic: z.boolean().optional(),
  teams: z.array(teamSchema).optional(),
  participants: z.array(tournamentParticipantInputSchema).optional(),
});

// Update Tournament Request (same as create)
// Edits send `null` for an optional field the admin cleared, so the API
// actually clears it instead of keeping the old value (an omitted key means
// "unchanged").
export const updateTournamentRequestSchema = createTournamentRequestSchema.partial().extend({
  description: z.string().nullable().optional(),
  registrationStartDate: z.string().nullable().optional(),
  registrationEndDate: z.string().nullable().optional(),
  maxParticipants: z.number().int().positive().nullable().optional(),
  minParticipants: z.number().int().positive().nullable().optional(),
  entryFee: z.number().nonnegative().nullable().optional(),
  numberOfRounds: z.number().int().positive().nullable().optional(),
  rules: z.string().nullable().optional(),
  termsAndConditions: z.string().nullable().optional(),
});

// Get Tournaments Query Params
export const getTournamentsParamsSchema = z.object({
  isActive: z.boolean().optional(),
  status: z.enum(['draft', 'open_registration', 'registration_closed', 'in_progress', 'completed', 'cancelled']).optional(),
  search: z.string().optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
});

// Get Tournaments Response
export const getTournamentsResponseSchema = z.object({
  data: z.array(tournamentSchema).optional(),
  tournaments: z.array(tournamentSchema).optional(),
  total: z.number().optional(),
  meta: z
    .object({
      page: z.number().optional(),
      pageSize: z.number().optional(),
      total: z.number().optional(),
      totalPages: z.number().optional(),
    })
    .optional(),
});

// Get Tournament Response
export const getTournamentResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: tournamentSchema.optional(),
  tournament: tournamentSchema.optional(),
}).passthrough().transform((payload) => ({
  ...payload,
  data: payload.data ?? payload.tournament,
}));

// Create Tournament Response
const tournamentMutationDataSchema = z
  .union([
    tournamentSchema,
    z
      .object({
        id: uuidish.optional(),
      })
      .passthrough(),
  ])
  .optional()
  .nullable();

export const createTournamentResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: tournamentMutationDataSchema,
});

// Tournament Registration Schema
export const tournamentRegistrationSchema = z.object({
  id: uuidish,
  tournamentId: uuidish.optional(),
  tournament_id: uuidish.optional(),
  accountId: uuidish.optional(),
  account_id: uuidish.optional(),
  tybid: z.string().optional().nullable(),
  email: z.string().optional().nullable(),
  teamId: uuidish.optional().nullable(),
  team_id: uuidish.optional().nullable(),
  teamName: z.string().optional().nullable(),
  team_name: z.string().optional().nullable(),
  inTeam: z.boolean().optional().nullable(),
  in_team: z.boolean().optional().nullable(),
  roles: z.array(z.string()).optional().nullable(),
  registrationRole: z.enum(['player', 'marshal', 'official', 'spectator']).optional().nullable(),
  registration_role: z.enum(['player', 'marshal', 'official', 'spectator']).optional().nullable(),
  registrationNumber: z.string().optional().nullable(),
  status: z.enum(['pending', 'confirmed', 'cancelled', 'waitlisted']).optional(),
  handicapAtRegistration: z.number().optional().nullable(),
  playingHandicap: z.number().optional().nullable(),
  playing_handicap: z.number().optional().nullable(),
  division: z.string().optional().nullable(),
  gender: z.string().optional().nullable(),
  veteran: z.boolean().optional().nullable(),
  paymentId: uuidish.optional().nullable(),
  paymentStatus: z.string().optional().nullable(),
  registrationMetadata: z.union([z.record(z.string(), z.any()), z.string(), z.null()]).optional(),
  registeredAt: z.string().optional().nullable(),
  confirmedAt: z.string().optional().nullable(),
  cancelledAt: z.string().optional().nullable(),
  cancellationReason: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  firstName: z.string().optional().nullable(),
  lastName: z.string().optional().nullable(),
  username: z.string().optional().nullable(),
  profileImageUrl: z.string().optional().nullable(),
  scoringScopes: z.array(z.lazy(() => scoringScopeSchema)).optional().nullable(),
  scoring_scopes: z.array(z.lazy(() => scoringScopeSchema)).optional().nullable(),
  requestedScopes: z.array(z.lazy(() => scoringScopeSchema)).optional().nullable(),
  requested_scopes: z.array(z.lazy(() => scoringScopeSchema)).optional().nullable(),
}).passthrough();

// Get Tournament Registrations Response
export const getTournamentRegistrationsResponseSchema = z.object({
  data: z.array(tournamentRegistrationSchema).optional(),
  registrations: z.array(tournamentRegistrationSchema).optional(),
});

// Update Registration Status Request
export const updateRegistrationStatusRequestSchema = z.object({
  status: z.enum(['pending', 'confirmed', 'cancelled', 'waitlisted']),
  cancellationReason: z.string().optional(),
});

// Update Registration Status Response
export const updateRegistrationStatusResponseSchema = z.object({
  data: tournamentRegistrationSchema.optional(),
});

// Tournament Team Schema (with id)
export { tournamentTeamSchema as responseTournamentTeamSchema };

// Create Tournament Teams Request
export const createTournamentTeamsRequestSchema = z.object({
  teams: z.array(teamSchema),
});

// Get Tournament Teams Response
export const getTournamentTeamsResponseSchema = z.object({
  data: z.array(tournamentTeamSchema).optional(),
  teams: z.array(tournamentTeamSchema).optional(),
});

// Add Members To Team Request
export const addMembersToTeamRequestSchema = z.object({
  members: z.array(uuidish),
});

// Remove Members From Team Request
export const removeMembersFromTeamRequestSchema = z.object({
  members: z.array(uuidish),
});

// Tournament Round Schema
export const tournamentRoundSchema = z.object({
  id: uuidish.optional(),
  round_number: z.number().int().positive().optional(),
  roundNumber: z.number().int().positive().optional(),
  name: z.string().optional(),
  roundId: uuidish.optional(),
  round_id: uuidish.optional(),
  roundName: z.string().optional(),
  round_name: z.string().optional(),
  roundDate: z.string().optional(),
  round_date: z.string().optional(),
  isFinalRound: z.boolean().optional(),
  is_final_round: z.boolean().optional(),
  isComplete: z.boolean().optional(),
  is_complete: z.boolean().optional(),
  game_format_id: uuidish.optional(),
  gameFormatId: uuidish.optional(),
  start_date: z.string().optional(),
  startDate: z.string().optional(),
  start_time: z.string().optional(),
  startTime: z.string().optional(),
  hole_type: z.enum(['full_18', 'front_9', 'back_9']).optional(),
  holeType: z.enum(['full_18', 'front_9', 'back_9']).optional(),
  starting_hole: z.number().int().positive().optional(),
  startingHole: z.number().int().positive().optional(),
  end_date: z.string().optional(),
  endDate: z.string().optional(),
  notes: z.string().optional().nullable(),
  tournament_id: uuidish.optional(),
  tournamentId: uuidish.optional(),
}).passthrough();

// Create Tournament Round Request
export const createTournamentRoundRequestSchema = z.object({
  round_number: z.number().int().positive().optional(),
  roundNumber: z.number().int().positive().optional(),
  name: z.string().min(1),
  game_format_id: uuidish.optional(),
  gameFormatId: uuidish.optional(),
  start_date: z.string().optional(),
  startDate: z.string().optional(),
  start_time: z.string().optional(),
  startTime: z.string().optional(),
  hole_type: z.enum(['full_18', 'front_9', 'back_9']),
  holeType: z.enum(['full_18', 'front_9', 'back_9']).optional(),
  starting_hole: z.number().int().positive().optional(),
  startingHole: z.number().int().positive().optional(),
  end_date: z.string().optional(),
  endDate: z.string().optional(),
  notes: z.string().optional(),
});

// Get Tournament Rounds Response
export const getTournamentRoundsResponseSchema = z.object({
  data: z.array(tournamentRoundSchema).optional(),
  rounds: z.array(tournamentRoundSchema).optional(),
});

// Create Tournament Round Response (management endpoint)
// Backend responses vary:
// - { status_code, message, data: { ...round } }
// - { data: { status_code, message, data: { ...round } } }
// - { ...round } (rare)
const createTournamentRoundEnvelopeSchema = z
  .object({
    status_code: z.union([z.number(), z.string()]).optional(),
    statusCode: z.union([z.number(), z.string()]).optional(),
    message: z.string().optional(),
    data: tournamentRoundSchema.optional(),
  })
  .passthrough();

export const createTournamentRoundResponseSchema = z
  .union([
    createTournamentRoundEnvelopeSchema,
    z
      .object({ data: createTournamentRoundEnvelopeSchema })
      .passthrough()
      .transform((value) => value.data),
    tournamentRoundSchema.transform((round) => ({ data: round })),
  ])
  .transform((value) => {
    if (!value || typeof value !== "object") return value;
    const record: Record<string, unknown> = { ...(value as Record<string, unknown>) };

    // Normalize status_code into a number when provided as string.
    const statusCodeRaw = record.status_code ?? record.statusCode ?? null;
    const statusCodeParsed = typeof statusCodeRaw === "string" ? Number(statusCodeRaw) : statusCodeRaw;
    if (typeof statusCodeParsed === "number" && Number.isFinite(statusCodeParsed)) {
      record.status_code = statusCodeParsed;
    }

    return record;
  });

// Tournament Leaderboard Entry Schema
export const leaderboardEntrySchema = z.object({
  position: z.number().int().optional(),
  account_id: uuidish.optional(),
  accountId: uuidish.optional(),
  team_id: uuidish.optional(),
  teamId: uuidish.optional(),
  team_name: z.string().optional(),
  teamName: z.string().optional(),
  total_score: z.number().optional(),
  totalScore: z.number().optional(),
  round_scores: z.array(z.number()).optional(),
});

// Get Tournament Leaderboard Query Params
export const getTournamentLeaderboardParamsSchema = z.object({
  groupBy: z.enum(['team', 'round']).optional(),
  group_by: z.enum(['team', 'round']).optional(),
});

// Get Tournament Leaderboard Response
export const getTournamentLeaderboardResponseSchema = z.object({
  data: z.array(leaderboardEntrySchema).optional(),
  leaderboard: z.array(leaderboardEntrySchema).optional(),
});

export const confirmTournamentPaymentRequestSchema = z.object({
  paymentReference: z.string().min(1),
  tournamentId: uuidish.optional(),
  registrationId: uuidish.optional(),
});

export const confirmTournamentPaymentResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .object({
      id: uuidish.optional(),
      registrationId: uuidish.optional(),
      paymentStatus: z.string().optional(),
    })
    .optional(),
});

export const addTournamentParticipantsRequestSchema = z.object({
  approve: z.boolean().optional(),
  participants: z.array(tournamentParticipantInputSchema).min(1),
});

export const addTournamentParticipantsResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z.array(tournamentRegistrationSchema).optional(),
  registrations: z.array(tournamentRegistrationSchema).optional(),
  participants: z.array(tournamentRegistrationSchema).optional(),
});

export const registerForTournamentRequestSchema = z.object({
  provider: z.string().optional(),
  callbackUrl: z.string().optional(),
  callback_url: z.string().optional(),
  registrationRole: z.enum(['player', 'marshal', 'official', 'spectator']).optional(),
  registration_role: z.enum(['player', 'marshal', 'official', 'spectator']).optional(),
  requestedScopes: z.array(scoringScopeSchema).optional(),
  requested_scopes: z.array(scoringScopeSchema).optional(),
  registrationMetadata: jsonObjectSchema.optional(),
  registration_metadata: jsonObjectSchema.optional(),
  accountAllocations: z.array(jsonObjectSchema).optional(),
  account_allocations: z.array(jsonObjectSchema).optional(),
});

export const registerForTournamentResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: tournamentRegistrationSchema.optional().nullable(),
  registration: tournamentRegistrationSchema.optional().nullable(),
  payment: jsonObjectSchema.optional().nullable(),
});

export const updateScoringPermissionsRequestSchema = z.object({
  scopes: z.array(scoringScopeSchema),
});

export const updateScoringPermissionsResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .union([
      tournamentRegistrationSchema,
      z.object({
        registrationId: uuidish.optional(),
        registration_id: uuidish.optional(),
        accountId: uuidish.optional(),
        account_id: uuidish.optional(),
        scopes: z.array(scoringScopeSchema).optional(),
      }),
    ])
    .optional()
    .nullable(),
  registration: tournamentRegistrationSchema.optional().nullable(),
  scopes: z.array(scoringScopeSchema).optional(),
});

const tournamentScoreInputSchema = z.object({
  accountId: uuidish.optional(),
  account_id: uuidish.optional(),
  holeNumber: z.number().int().positive().optional(),
  hole_number: z.number().int().positive().optional(),
  strokes: z.number().int().nonnegative(),
  expectedScoreVersion: z.number().int().nonnegative().optional(),
  expected_score_version: z.number().int().nonnegative().optional(),
  reason: z.string().optional(),
  notes: z.string().optional().nullable(),
});

export const submitTournamentScoresRequestSchema = z.object({
  scores: z.array(tournamentScoreInputSchema).min(1),
  overrideLock: z.boolean().optional(),
  override_lock: z.boolean().optional(),
  rateLimitOverride: z.number().int().positive().optional(),
  rate_limit_override: z.number().int().positive().optional(),
});

const tournamentScoreResponseSchema = z
  .object({
    id: uuidish.optional().nullable(),
    roundId: uuidish.optional().nullable(),
    round_id: uuidish.optional().nullable(),
    accountId: uuidish.optional().nullable(),
    account_id: uuidish.optional().nullable(),
    holeNumber: nullableNumberInput.optional(),
    hole_number: nullableNumberInput.optional(),
    strokes: nullableNumberInput.optional(),
    par: nullableNumberInput.optional(),
    hcp: nullableNumberInput.optional(),
    net: nullableNumberInput.optional(),
    version: nullableNumberInput.optional(),
    scoreVersion: nullableNumberInput.optional(),
    score_version: nullableNumberInput.optional(),
    notes: z.string().optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
    updatedAt: z.string().optional().nullable(),
    updated_at: z.string().optional().nullable(),
  })
  .passthrough()
  .transform((score) => ({
    ...score,
    roundId: score.roundId ?? score.round_id ?? null,
    accountId: score.accountId ?? score.account_id ?? null,
    holeNumber: score.holeNumber ?? score.hole_number ?? null,
    scoreVersion: score.scoreVersion ?? score.score_version ?? score.version ?? null,
    createdAt: score.createdAt ?? score.created_at ?? null,
    updatedAt: score.updatedAt ?? score.updated_at ?? null,
  }));

export const submitTournamentScoresResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: z
    .union([
      z.array(tournamentScoreResponseSchema),
      z
        .object({
          saved: z.array(tournamentScoreResponseSchema).optional(),
          count: nullableNumberInput.optional(),
          sequence: nullableNumberInput.optional(),
        })
        .passthrough(),
    ])
    .optional(),
  scores: z.array(tournamentScoreResponseSchema).optional(),
  saved: z.array(tournamentScoreResponseSchema).optional(),
});

export const scoreEventParamsSchema = z.object({
  since_seq: z.number().int().nonnegative().optional(),
  sinceSeq: z.number().int().nonnegative().optional(),
  limit: z.number().int().positive().optional(),
});

export const scoreEventSchema = z
  .object({
    seq: nullableNumberInput.optional(),
    sequence: nullableNumberInput.optional(),
    eventType: normalizedText.optional(),
    event_type: normalizedText.optional(),
    tournamentId: uuidish.optional().nullable(),
    tournament_id: uuidish.optional().nullable(),
    roundId: uuidish.optional().nullable(),
    round_id: uuidish.optional().nullable(),
    accountId: uuidish.optional().nullable(),
    account_id: uuidish.optional().nullable(),
    payload: jsonObjectSchema.optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
  })
  .passthrough()
  .transform((event) => ({
    ...event,
    seq: event.seq ?? event.sequence ?? null,
    eventType: event.eventType ?? event.event_type ?? null,
    tournamentId: event.tournamentId ?? event.tournament_id ?? null,
    roundId: event.roundId ?? event.round_id ?? null,
    accountId: event.accountId ?? event.account_id ?? null,
    createdAt: event.createdAt ?? event.created_at ?? null,
  }));

export const scoreEventsResponseSchema = z.object({
  data: z.array(scoreEventSchema).optional(),
  events: z.array(scoreEventSchema).optional(),
  scoreEvents: z.array(scoreEventSchema).optional(),
  score_events: z.array(scoreEventSchema).optional(),
  nextSeq: nullableNumberInput.optional(),
  next_seq: nullableNumberInput.optional(),
});

export const tournamentScoreboardPlayerSchema = z
  .object({
    accountId: uuidish.optional().nullable(),
    account_id: uuidish.optional().nullable(),
    firstName: z.string().optional().nullable(),
    first_name: z.string().optional().nullable(),
    lastName: z.string().optional().nullable(),
    last_name: z.string().optional().nullable(),
    username: z.string().optional().nullable(),
    tybid: z.string().optional().nullable(),
    profileImageUrl: z.string().optional().nullable(),
    profile_image_url: z.string().optional().nullable(),
    handicap: nullableNumberInput.optional(),
  })
  .passthrough()
  .transform((player) => ({
    ...player,
    accountId: player.accountId ?? player.account_id ?? null,
    firstName: player.firstName ?? player.first_name ?? null,
    lastName: player.lastName ?? player.last_name ?? null,
    profileImageUrl: player.profileImageUrl ?? player.profile_image_url ?? null,
  }));

export const tournamentScoreboardRowSchema = z
  .object({
    position: nullableNumberInput.optional(),
    positionLabel: z.string().optional().nullable(),
    position_label: z.string().optional().nullable(),
    player: tournamentScoreboardPlayerSchema.optional().nullable(),
    accountId: uuidish.optional().nullable(),
    account_id: uuidish.optional().nullable(),
    firstName: z.string().optional().nullable(),
    first_name: z.string().optional().nullable(),
    lastName: z.string().optional().nullable(),
    last_name: z.string().optional().nullable(),
    username: z.string().optional().nullable(),
    toPar: nullableNumberInput.optional(),
    to_par: nullableNumberInput.optional(),
    toParLabel: z.string().optional().nullable(),
    to_par_label: z.string().optional().nullable(),
    today: nullableNumberInput.optional(),
    todayLabel: z.string().optional().nullable(),
    today_label: z.string().optional().nullable(),
    thru: z.union([z.string(), z.number()]).optional().nullable(),
    totalStrokes: nullableNumberInput.optional(),
    total_strokes: nullableNumberInput.optional(),
    parPlayed: nullableNumberInput.optional(),
    par_played: nullableNumberInput.optional(),
    holesPlayed: nullableNumberInput.optional(),
    holes_played: nullableNumberInput.optional(),
    rounds: z.array(jsonObjectSchema).optional().nullable(),
  })
  .passthrough()
  .transform((row) => ({
    ...row,
    positionLabel: row.positionLabel ?? row.position_label ?? null,
    accountId: row.accountId ?? row.account_id ?? row.player?.accountId ?? null,
    firstName: row.firstName ?? row.first_name ?? row.player?.firstName ?? null,
    lastName: row.lastName ?? row.last_name ?? row.player?.lastName ?? null,
    username: row.username ?? row.player?.username ?? null,
    toPar: row.toPar ?? row.to_par ?? null,
    toParLabel: row.toParLabel ?? row.to_par_label ?? null,
    todayLabel: row.todayLabel ?? row.today_label ?? null,
    totalStrokes: row.totalStrokes ?? row.total_strokes ?? null,
    parPlayed: row.parPlayed ?? row.par_played ?? null,
    holesPlayed: row.holesPlayed ?? row.holes_played ?? null,
  }));

export const tournamentScoreboardResponseSchema = z.object({
  // Live `GET /tournaments/{id}/scoreboard/` nests rows under
  // `data.entries` (alongside `tournament`/`rounds`/`cutline`), not a bare
  // array — accept both shapes rather than assuming one.
  data: z
    .union([
      z.array(tournamentScoreboardRowSchema),
      z
        .object({
          entries: z.array(tournamentScoreboardRowSchema).optional(),
          tournament: jsonObjectSchema.optional(),
          rounds: z.array(jsonObjectSchema).optional(),
          cutline: jsonObjectSchema.optional(),
        })
        .passthrough(),
    ])
    .optional(),
  rows: z.array(tournamentScoreboardRowSchema).optional(),
  scoreboard: z.array(tournamentScoreboardRowSchema).optional(),
  entries: z.array(tournamentScoreboardRowSchema).optional(),
  updatedAt: z.string().optional().nullable(),
  updated_at: z.string().optional().nullable(),
});

// Tournament Scoreboard Schema (best-effort passthrough; backend may evolve shape)
export const tournamentScoreboardSchemaResponseSchema = z
  .object({
    status_code: z.number().optional(),
    message: z.string().optional(),
    data: z.any().optional(),
  })
  .passthrough();

export const scoringDashboardResponseSchema = z
  .object({
    data: jsonObjectSchema.optional(),
    tournament: tournamentSchema.optional().nullable(),
    permissions: z.array(scoringScopeSchema).optional(),
    rounds: z.array(tournamentRoundSchema).optional(),
    registrations: z.array(tournamentRegistrationSchema).optional(),
    participants: z.array(tournamentRegistrationSchema).optional(),
    scoreboard: z.array(tournamentScoreboardRowSchema).optional(),
  })
  .passthrough();

export const myScoringPermissionsResponseSchema = z.object({
  data: z.array(scoringScopeSchema).optional(),
  permissions: z.array(scoringScopeSchema).optional(),
  scopes: z.array(scoringScopeSchema).optional(),
});

// Export types
export type Prize = z.infer<typeof prizeSchema>;
export type TeamMember = z.infer<typeof teamMemberSchema>;
export type Team = z.infer<typeof teamSchema>;
export type Tournament = z.infer<typeof tournamentSchema>;
export type CreateTournamentRequest = z.infer<typeof createTournamentRequestSchema>;
export type UpdateTournamentRequest = z.infer<typeof updateTournamentRequestSchema>;
export type GetTournamentsParams = z.infer<typeof getTournamentsParamsSchema>;
export type GetTournamentsResponse = z.infer<typeof getTournamentsResponseSchema>;
export type GetTournamentResponse = z.infer<typeof getTournamentResponseSchema>;
export type CreateTournamentResponse = z.infer<typeof createTournamentResponseSchema>;
export type TournamentRegistration = z.infer<typeof tournamentRegistrationSchema>;
export type GetTournamentRegistrationsResponse = z.infer<typeof getTournamentRegistrationsResponseSchema>;
export type UpdateRegistrationStatusRequest = z.infer<typeof updateRegistrationStatusRequestSchema>;
export type UpdateRegistrationStatusResponse = z.infer<typeof updateRegistrationStatusResponseSchema>;
export type TournamentTeam = z.infer<typeof tournamentTeamSchema>;
export type CreateTournamentTeamsRequest = z.infer<typeof createTournamentTeamsRequestSchema>;
export type GetTournamentTeamsResponse = z.infer<typeof getTournamentTeamsResponseSchema>;
export type AddMembersToTeamRequest = z.infer<typeof addMembersToTeamRequestSchema>;
export type RemoveMembersFromTeamRequest = z.infer<typeof removeMembersFromTeamRequestSchema>;
export type TournamentRound = z.infer<typeof tournamentRoundSchema>;
export type CreateTournamentRoundRequest = z.infer<typeof createTournamentRoundRequestSchema>;
export type CreateTournamentRoundResponse = z.infer<typeof createTournamentRoundResponseSchema>;
export type GetTournamentRoundsResponse = z.infer<typeof getTournamentRoundsResponseSchema>;
export type LeaderboardEntry = z.infer<typeof leaderboardEntrySchema>;
export type GetTournamentLeaderboardParams = z.infer<typeof getTournamentLeaderboardParamsSchema>;
export type GetTournamentLeaderboardResponse = z.infer<typeof getTournamentLeaderboardResponseSchema>;
export type ConfirmTournamentPaymentRequest = z.infer<typeof confirmTournamentPaymentRequestSchema>;
export type ConfirmTournamentPaymentResponse = z.infer<typeof confirmTournamentPaymentResponseSchema>;
export type ScoringScope = z.infer<typeof scoringScopeSchema>;
export type TournamentParticipantInput = z.infer<typeof tournamentParticipantInputSchema>;
export type AddTournamentParticipantsRequest = z.infer<typeof addTournamentParticipantsRequestSchema>;
export type AddTournamentParticipantsResponse = z.infer<typeof addTournamentParticipantsResponseSchema>;
export type RegisterForTournamentRequest = z.infer<typeof registerForTournamentRequestSchema>;
export type RegisterForTournamentResponse = z.infer<typeof registerForTournamentResponseSchema>;
export type UpdateScoringPermissionsRequest = z.infer<typeof updateScoringPermissionsRequestSchema>;
export type UpdateScoringPermissionsResponse = z.infer<typeof updateScoringPermissionsResponseSchema>;
export type SubmitTournamentScoresRequest = z.infer<typeof submitTournamentScoresRequestSchema>;
export type SubmitTournamentScoresResponse = z.infer<typeof submitTournamentScoresResponseSchema>;
export type TournamentScore = z.infer<typeof tournamentScoreResponseSchema>;
export type ScoreEventParams = z.infer<typeof scoreEventParamsSchema>;
export type ScoreEvent = z.infer<typeof scoreEventSchema>;
export type ScoreEventsResponse = z.infer<typeof scoreEventsResponseSchema>;
export type TournamentScoreboardRow = z.infer<typeof tournamentScoreboardRowSchema>;
export type TournamentScoreboardResponse = z.infer<typeof tournamentScoreboardResponseSchema>;
export type TournamentScoreboardSchemaResponse = z.infer<
  typeof tournamentScoreboardSchemaResponseSchema
>;
export type TournamentScoringDashboardResponse = z.infer<typeof scoringDashboardResponseSchema>;
export type MyScoringPermissionsResponse = z.infer<typeof myScoringPermissionsResponseSchema>;

// Account tournament registrations (admin account-detail view) -- same
// shape GET /tournaments/my-registrations/ returns for the caller's own
// account, just for an arbitrary account_id.
const accountTournamentRegistrationSchema = z
  .object({
    tournament_id: z.string().nullable().optional(),
    tournamentId: z.string().nullable().optional(),
    tournament_name: z.string().nullable().optional(),
    tournamentName: z.string().nullable().optional(),
    tournament_status: z.string().nullable().optional(),
    tournamentStatus: z.string().nullable().optional(),
    start_date: z.string().nullable().optional(),
    startDate: z.string().nullable().optional(),
    end_date: z.string().nullable().optional(),
    endDate: z.string().nullable().optional(),
    registration_role: z.string().nullable().optional(),
    registrationRole: z.string().nullable().optional(),
    roles: z.array(z.string()).nullable().optional(),
    registration_status: z.string().nullable().optional(),
    registrationStatus: z.string().nullable().optional(),
    venue_name: z.string().nullable().optional(),
    venueName: z.string().nullable().optional(),
    course_name: z.string().nullable().optional(),
    courseName: z.string().nullable().optional(),
  })
  .transform((data) => ({
    tournamentId: data.tournamentId ?? data.tournament_id ?? "",
    tournamentName: data.tournamentName ?? data.tournament_name ?? "",
    tournamentStatus: data.tournamentStatus ?? data.tournament_status ?? null,
    startDate: data.startDate ?? data.start_date ?? null,
    endDate: data.endDate ?? data.end_date ?? null,
    registrationRole: data.registrationRole ?? data.registration_role ?? "player",
    roles: data.roles ?? [],
    registrationStatus: data.registrationStatus ?? data.registration_status ?? null,
    venueName: data.venueName ?? data.venue_name ?? null,
    courseName: data.courseName ?? data.course_name ?? null,
  }));

export type AccountTournamentRegistration = z.infer<typeof accountTournamentRegistrationSchema>;

export const getAccountTournamentRegistrationsResponseSchema = z.object({
  data: z.array(accountTournamentRegistrationSchema).optional(),
});
