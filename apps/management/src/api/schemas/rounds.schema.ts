import { z } from "zod";

const toNumber = (value: unknown): number | null => {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim().length > 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
};

const jsonSchema = z.record(z.string(), z.unknown());

const jsonOrStringSchema = z.union([z.string(), jsonSchema]);

const parseJsonString = (value: string): Record<string, unknown> | null => {
  try {
    const parsed = JSON.parse(value) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
    return parsed as Record<string, unknown>;
  } catch {
    return null;
  }
};

const accountInfoSchema = z.object({
  id: z.string().uuid().optional().nullable(),
  email: z.string().email().optional().nullable(),
  username: z.string().optional().nullable(),
  firstName: z.string().optional().nullable(),
  first_name: z.string().optional().nullable(),
  lastName: z.string().optional().nullable(),
  last_name: z.string().optional().nullable(),
  profileImageUrl: z.string().optional().nullable(),
  profile_image_url: z.string().optional().nullable(),
  accountType: z.string().optional().nullable(),
  account_type: z.string().optional().nullable(),
  isActive: z.boolean().optional().nullable(),
  is_active: z.boolean().optional().nullable(),
  isVerified: z.boolean().optional().nullable(),
  is_verified: z.boolean().optional().nullable(),
}).passthrough();

const roundScoreRawSchema = z.object({
  id: z.string().uuid().optional(),
  roundId: z.string().uuid().optional().nullable(),
  round_id: z.string().uuid().optional().nullable(),
  accountId: z.string().uuid().optional().nullable(),
  account_id: z.string().uuid().optional().nullable(),
  holeNumber: z.union([z.number(), z.string()]).optional().nullable(),
  hole_number: z.union([z.number(), z.string()]).optional().nullable(),
  strokes: z.union([z.number(), z.string()]).optional().nullable(),
  par: z.union([z.number(), z.string()]).optional().nullable(),
  hcp: z.union([z.number(), z.string()]).optional().nullable(),
  net: z.union([z.number(), z.string()]).optional().nullable(),
  notes: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  created_at: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  updated_at: z.string().optional().nullable(),
  enteredBy: z.string().uuid().optional().nullable(),
  entered_by: z.string().uuid().optional().nullable(),
  scoreVersion: z.union([z.number(), z.string()]).optional().nullable(),
  score_version: z.union([z.number(), z.string()]).optional().nullable(),
  strokeIndex: z.union([z.number(), z.string()]).optional().nullable(),
  stroke_index: z.union([z.number(), z.string()]).optional().nullable(),
  metresGents: z.union([z.number(), z.string()]).optional().nullable(),
  metres_gents: z.union([z.number(), z.string()]).optional().nullable(),
  metresLadies: z.union([z.number(), z.string()]).optional().nullable(),
  metres_ladies: z.union([z.number(), z.string()]).optional().nullable(),
  account: accountInfoSchema.optional().nullable(),
}).passthrough();

export const roundScoreSchema = roundScoreRawSchema.transform((score) => ({
  id: score.id ?? null,
  roundId: score.roundId ?? score.round_id ?? null,
  accountId: score.accountId ?? score.account_id ?? null,
  holeNumber: toNumber(score.holeNumber ?? score.hole_number),
  strokes: toNumber(score.strokes),
  par: toNumber(score.par),
  hcp: toNumber(score.hcp),
  net: toNumber(score.net),
  notes: score.notes ?? null,
  createdAt: score.createdAt ?? score.created_at ?? null,
  updatedAt: score.updatedAt ?? score.updated_at ?? null,
  enteredBy: score.enteredBy ?? score.entered_by ?? null,
  scoreVersion: toNumber(score.scoreVersion ?? score.score_version),
  strokeIndex: toNumber(score.strokeIndex ?? score.stroke_index),
  metresGents: toNumber(score.metresGents ?? score.metres_gents),
  metresLadies: toNumber(score.metresLadies ?? score.metres_ladies),
  account: score.account ? {
    id: score.account.id ?? null,
    email: score.account.email ?? null,
    username: score.account.username ?? null,
    firstName: score.account.firstName ?? score.account.first_name ?? null,
    lastName: score.account.lastName ?? score.account.last_name ?? null,
    profileImageUrl: score.account.profileImageUrl ?? score.account.profile_image_url ?? null,
    accountType: score.account.accountType ?? score.account.account_type ?? null,
    isActive: score.account.isActive ?? score.account.is_active ?? null,
    isVerified: score.account.isVerified ?? score.account.is_verified ?? null,
  } : null,
}));

const roundParticipantRawSchema = z.object({
  id: z.string().optional().nullable(),
  accountId: z.string().uuid().optional().nullable(),
  account_id: z.string().uuid().optional().nullable(),
  account: accountInfoSchema.optional().nullable(),
  role: z.string().optional().nullable(),
  status: z.string().optional().nullable(),
  joinedAt: z.string().optional().nullable(),
  joined_at: z.string().optional().nullable(),
  firstName: z.string().optional().nullable(),
  first_name: z.string().optional().nullable(),
  lastName: z.string().optional().nullable(),
  last_name: z.string().optional().nullable(),
  username: z.string().optional().nullable(),
  profileImageUrl: z.string().optional().nullable(),
  profile_image_url: z.string().optional().nullable(),
  handicap: z.union([z.number(), z.string()]).optional().nullable(),
  playingHcp: z.union([z.number(), z.string()]).optional().nullable(),
  playing_hcp: z.union([z.number(), z.string()]).optional().nullable(),
  totalStrokes: z.union([z.number(), z.string()]).optional().nullable(),
  total_strokes: z.union([z.number(), z.string()]).optional().nullable(),
  holesCompleted: z.union([z.number(), z.string()]).optional().nullable(),
  holes_completed: z.union([z.number(), z.string()]).optional().nullable(),
  scoreToPar: z.union([z.number(), z.string()]).optional().nullable(),
  score_to_par: z.union([z.number(), z.string()]).optional().nullable(),
  position: z.union([z.number(), z.string()]).optional().nullable(),
  gross: z.union([z.number(), z.string()]).optional().nullable(),
  net: z.union([z.number(), z.string()]).optional().nullable(),
  scores: z.array(roundScoreRawSchema).optional(),
}).passthrough();

export const roundParticipantSchema = roundParticipantRawSchema.transform((participant) => {
  const account = participant.account;
  return {
    id: participant.id ?? participant.account_id ?? participant.accountId ?? null,
    accountId: participant.accountId ?? participant.account_id ?? null,
    account: account ? {
      id: account.id ?? null,
      email: account.email ?? account.email ?? null,
      username: account.username ?? null,
      firstName: account.firstName ?? account.first_name ?? null,
      lastName: account.lastName ?? account.last_name ?? null,
      profileImageUrl: account.profileImageUrl ?? account.profile_image_url ?? null,
      accountType: account.accountType ?? account.account_type ?? null,
      isActive: account.isActive ?? account.is_active ?? null,
      isVerified: account.isVerified ?? account.is_verified ?? null,
    } : null,
    role: participant.role ?? null,
    status: participant.status ?? null,
    joinedAt: participant.joinedAt ?? participant.joined_at ?? null,
    firstName: participant.firstName ?? participant.first_name ?? null,
    lastName: participant.lastName ?? participant.last_name ?? null,
    username: participant.username ?? null,
    profileImageUrl: participant.profileImageUrl ?? participant.profile_image_url ?? null,
    handicap: toNumber(participant.handicap),
    playingHcp: toNumber(participant.playingHcp ?? participant.playing_hcp),
    totalStrokes: toNumber(participant.totalStrokes ?? participant.total_strokes),
    holesCompleted: toNumber(participant.holesCompleted ?? participant.holes_completed),
    scoreToPar: toNumber(participant.scoreToPar ?? participant.score_to_par),
    position: toNumber(participant.position),
    gross: toNumber(participant.gross),
    net: toNumber(participant.net),
    scores: participant.scores
      ? participant.scores.map((score) => roundScoreSchema.parse(score))
      : [],
  };
});

const roundScorecardHoleRawSchema = z.object({
  id: z.string().uuid().optional(),
  holeNumber: z.union([z.number(), z.string()]).optional().nullable(),
  hole_number: z.union([z.number(), z.string()]).optional().nullable(),
  par: z.union([z.number(), z.string()]).optional().nullable(),
  strokeIndex: z.union([z.number(), z.string()]).optional().nullable(),
  stroke_index: z.union([z.number(), z.string()]).optional().nullable(),
  yardage: z.union([z.number(), z.string()]).optional().nullable(),
});

const roundScorecardRawSchema = z.object({
  id: z.string().uuid().optional(),
  name: z.string().optional().nullable(),
  holeType: z.string().optional().nullable(),
  hole_type: z.string().optional().nullable(),
  holeCount: z.union([z.number(), z.string()]).optional().nullable(),
  hole_count: z.union([z.number(), z.string()]).optional().nullable(),
  holes: z.array(roundScorecardHoleRawSchema).optional(),
});

export const roundScorecardSchema = roundScorecardRawSchema
  .transform((card) => ({
    id: card.id ?? null,
    name: card.name ?? null,
    holeType: card.holeType ?? card.hole_type ?? null,
    holeCount: toNumber(card.holeCount ?? card.hole_count),
    holes: card.holes
      ? card.holes.map((hole) => ({
          id: hole.id ?? null,
          holeNumber: toNumber(hole.holeNumber ?? hole.hole_number),
          par: toNumber(hole.par),
          strokeIndex: toNumber(hole.strokeIndex ?? hole.stroke_index),
          yardage: toNumber(hole.yardage),
        }))
      : [],
  }))
  .optional();

const roundRawSchema = z.object({
  id: z.string().uuid(),
  name: z.string().optional().nullable(),
  roundName: z.string().optional().nullable(),
  type: z.string().optional().nullable(),
  roundType: z.string().optional().nullable(),
  status: z.string().optional().nullable(),
  tournamentId: z.string().uuid().optional().nullable(),
  tournament_id: z.string().uuid().optional().nullable(),
  tournamentName: z.string().optional().nullable(),
  tournament_name: z.string().optional().nullable(),
  tournamentStatus: z.string().optional().nullable(),
  tournament_status: z.string().optional().nullable(),
  gameFormatId: z.string().uuid().optional().nullable(),
  game_format_id: z.string().uuid().optional().nullable(),
  scorecardId: z.string().uuid().optional().nullable(),
  scorecard_id: z.string().uuid().optional().nullable(),
  code: z.string().optional().nullable(),
  holeType: z.string().optional().nullable(),
  hole_type: z.string().optional().nullable(),
  holeCount: z.union([z.number(), z.string()]).optional().nullable(),
  hole_count: z.union([z.number(), z.string()]).optional().nullable(),
  startingHole: z.union([z.number(), z.string()]).optional().nullable(),
  starting_hole: z.union([z.number(), z.string()]).optional().nullable(),
  playerCount: z.union([z.number(), z.string()]).optional().nullable(),
  player_count: z.union([z.number(), z.string()]).optional().nullable(),
  startDate: z.string().optional().nullable(),
  start_date: z.string().optional().nullable(),
  startTime: z.string().optional().nullable(),
  start_time: z.string().optional().nullable(),
  endDate: z.string().optional().nullable(),
  end_date: z.string().optional().nullable(),
  createdAt: z.string().optional().nullable(),
  created_at: z.string().optional().nullable(),
  updatedAt: z.string().optional().nullable(),
  updated_at: z.string().optional().nullable(),
  notes: z.string().optional().nullable(),
  isComplete: z.boolean().optional().nullable(),
  is_complete: z.union([z.boolean(), z.number(), z.string()]).optional().nullable(),
  createdBy: z.string().uuid().optional().nullable(),
  created_by: z.string().uuid().optional().nullable(),
  roundSettings: jsonSchema.optional().nullable(),
  round_settings: jsonSchema.optional().nullable(),
  settings: jsonOrStringSchema.optional().nullable(),
  participants: z.array(roundParticipantRawSchema).optional(),
});

export const roundSchema = roundRawSchema.transform((round) => ({
  id: round.id,
  name: round.name ?? round.roundName ?? null,
  type: round.type ?? round.roundType ?? null,
  status: round.status ?? null,
  tournamentId: round.tournamentId ?? round.tournament_id ?? null,
  tournamentName: round.tournamentName ?? round.tournament_name ?? null,
  tournamentStatus: round.tournamentStatus ?? round.tournament_status ?? null,
  gameFormatId: round.gameFormatId ?? round.game_format_id ?? null,
  scorecardId: round.scorecardId ?? round.scorecard_id ?? null,
  code: round.code ?? null,
  holeType: round.holeType ?? round.hole_type ?? null,
  holeCount: toNumber(round.holeCount ?? round.hole_count),
  startingHole: toNumber(round.startingHole ?? round.starting_hole),
  playerCount: toNumber(round.playerCount ?? round.player_count),
  startDate: round.startDate ?? round.start_date ?? null,
  startTime: round.startTime ?? round.start_time ?? null,
  endDate: round.endDate ?? round.end_date ?? null,
  notes: round.notes ?? null,
  createdAt: round.createdAt ?? round.created_at ?? null,
  updatedAt: round.updatedAt ?? round.updated_at ?? null,
  isComplete:
    typeof round.isComplete === "boolean"
      ? round.isComplete
      : typeof round.is_complete === "boolean"
      ? round.is_complete
      : typeof round.is_complete === "number"
      ? round.is_complete === 1
      : round.is_complete === "true",
  createdBy: round.createdBy ?? round.created_by ?? null,
  roundSettings: round.roundSettings ?? round.round_settings ?? undefined,
  settings:
    typeof round.settings === "string"
      ? parseJsonString(round.settings) ?? round.settings
      : (round.settings ?? null),
  participants: round.participants
    ? round.participants.map((participant) => roundParticipantSchema.parse(participant))
    : [],
}));

const paginationMetaSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  })
  .optional();

export const getRoundsParamsSchema = z.object({
  scope: z.literal("all").optional(),
  appOnly: z.boolean().optional(),
  search: z.string().optional(),
  type: z.string().optional(),
  isComplete: z.union([z.boolean(), z.string()]).optional(),
  page: z.number().int().positive().optional(),
  pageSize: z.number().int().positive().optional(),
  accountId: z.string().uuid().optional(),
  /** YYYY-MM-DD: only rounds played that day. */
  startDate: z.string().optional(),
});

const roundsListPayloadSchema = z.object({
  data: z.array(roundSchema).optional(),
  rounds: z.array(roundSchema).optional(),
  total: z.number().optional(),
  page: z.number().optional(),
  pageSize: z.number().optional(),
  meta: paginationMetaSchema,
});

export const getRoundsResponseSchema = z.union([
  roundsListPayloadSchema,
  z
    .object({ data: roundsListPayloadSchema })
    .passthrough()
    .transform((value) => value.data),
]);

const baseRoundRequestSchema = z.object({
  name: z.string().min(1),
  type: z.string().optional(),
  gameFormatId: z.string().uuid().optional(),
  game_format_id: z.string().uuid().optional(),
  holeType: z.string().optional(),
  hole_type: z.string().optional(),
  holeCount: z.number().int().positive().optional(),
  hole_count: z.number().int().positive().optional(),
  startDate: z.string().optional(),
  start_date: z.string().optional(),
  startTime: z.string().optional(),
  start_time: z.string().optional(),
  endDate: z.string().optional(),
  end_date: z.string().optional(),
  notes: z.string().optional(),
  createdBy: z.string().uuid().optional(),
  created_by: z.string().uuid().optional(),
  roundSettings: jsonSchema.optional(),
  round_settings: jsonSchema.optional(),
  participants: z.array(z.string().uuid()).optional(),
});

type BaseRoundRequestInput = z.infer<typeof baseRoundRequestSchema>;
type PartialRoundRequestInput = Partial<BaseRoundRequestInput>;

const normalizeRoundRequest = (data: BaseRoundRequestInput | PartialRoundRequestInput) => {
  const payload: Record<string, unknown> = {};

  if (data.name) payload.name = data.name;

  if (data.type) payload.type = data.type;
  if (data.game_format_id ?? data.gameFormatId) {
    payload.game_format_id = data.game_format_id ?? data.gameFormatId;
  }
  if (data.hole_type ?? data.holeType) {
    payload.holeType = data.hole_type ?? data.holeType;
  }
  if (data.hole_count ?? data.holeCount) {
    payload.holeCount = data.hole_count ?? data.holeCount;
  }
  if (data.start_date ?? data.startDate) {
    payload.startDate = data.start_date ?? data.startDate;
  }
  if (data.start_time ?? data.startTime) {
    payload.startTime = data.start_time ?? data.startTime;
  }
  if (data.end_date ?? data.endDate) {
    payload.endDate = data.end_date ?? data.endDate;
  }
  if (data.notes) {
    payload.notes = data.notes;
  }
  if (data.created_by ?? data.createdBy) {
    payload.createdBy = data.created_by ?? data.createdBy;
  }
  if (data.round_settings ?? data.roundSettings) {
    payload.round_settings = data.round_settings ?? data.roundSettings;
  }
  if (data.participants?.length) {
    payload.participants = data.participants;
  }

  return payload;
};

export const createRoundRequestSchema = baseRoundRequestSchema.transform(normalizeRoundRequest);
export const updateRoundRequestSchema = baseRoundRequestSchema
  .partial()
  .transform(normalizeRoundRequest);

export const createRoundResponseSchema = z.object({
  data: roundSchema.optional(),
  message: z.string().optional(),
});

export const getRoundResponseSchema = z.object({
  data: roundSchema.optional(),
  round: roundSchema.optional(),
});

export const updateRoundResponseSchema = z.object({
  data: roundSchema.optional(),
  message: z.string().optional(),
});

export const addRoundParticipantsRequestSchema = z.object({
  participants: z.array(z.string().uuid()).min(1),
});

export const addRoundParticipantsResponseSchema = z.object({
  data: z.array(roundParticipantSchema).optional(),
  participants: z.array(roundParticipantSchema).optional(),
});

export const getRoundParticipantsResponseSchema = z.object({
  data: z.array(roundParticipantSchema).optional(),
  participants: z.array(roundParticipantSchema).optional(),
});

export const removeRoundParticipantResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
});

export const addRoundScoresRequestSchema = z
  .object({
    overrideLock: z.boolean().optional(),
    override_lock: z.boolean().optional(),
    scores: z
      .array(
        z.object({
          accountId: z.string().uuid(),
          holeNumber: z.number().int().positive(),
          strokes: z.number().int().nonnegative(),
          expectedScoreVersion: z.number().int().nonnegative().optional(),
          expected_score_version: z.number().int().nonnegative().optional(),
          reason: z.string().optional(),
          notes: z.string().optional().nullable(),
        }),
      )
      .min(1),
  })
  .transform(({ scores, overrideLock, override_lock }) => ({
    ...(overrideLock !== undefined || override_lock !== undefined
      ? { overrideLock: overrideLock ?? override_lock }
      : {}),
    scores: scores.map((score) => ({
      account_id: score.accountId,
      hole_number: score.holeNumber,
      strokes: score.strokes,
      expected_score_version: score.expectedScoreVersion ?? score.expected_score_version,
      reason: score.reason,
      notes: score.notes ?? undefined,
    })),
  }));

export const addRoundScoresResponseSchema = z.object({
  data: z.array(roundScoreSchema).optional(),
  scores: z.array(roundScoreSchema).optional(),
});

export const getRoundScoresResponseSchema = z.object({
  data: z.array(roundScoreSchema).optional(),
  scores: z.array(roundScoreSchema).optional(),
});

export const getRoundScorecardResponseSchema = z.object({
  data: roundScorecardSchema.optional(),
  scorecard: roundScorecardSchema.optional(),
});

export const completeRoundResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
});

export const inviteRoundGuestRequestSchema = z
  .object({
    email: z.string().email(),
    greenFeeAmount: z.number().nonnegative().optional(),
    green_fee_amount: z.number().nonnegative().optional(),
  })
  .transform((payload) => ({
    email: payload.email,
    green_fee_amount: payload.green_fee_amount ?? payload.greenFeeAmount,
  }));

export const roundInvitationSchema = z
  .object({
    id: z.string().optional().nullable(),
    roundId: z.string().uuid().optional().nullable(),
    round_id: z.string().uuid().optional().nullable(),
    roundName: z.string().optional().nullable(),
    round_name: z.string().optional().nullable(),
    email: z.string().optional().nullable(),
    invitationCode: z.string().optional().nullable(),
    invitation_code: z.string().optional().nullable(),
    status: z.string().optional().nullable(),
    greenFeeAmount: z.union([z.number(), z.string()]).optional().nullable(),
    green_fee_amount: z.union([z.number(), z.string()]).optional().nullable(),
    expiresAt: z.string().optional().nullable(),
    expires_at: z.string().optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
  })
  .passthrough()
  .transform((invitation) => ({
    ...invitation,
    roundId: invitation.roundId ?? invitation.round_id ?? null,
    roundName: invitation.roundName ?? invitation.round_name ?? null,
    invitationCode: invitation.invitationCode ?? invitation.invitation_code ?? null,
    greenFeeAmount: toNumber(invitation.greenFeeAmount ?? invitation.green_fee_amount),
    expiresAt: invitation.expiresAt ?? invitation.expires_at ?? null,
    createdAt: invitation.createdAt ?? invitation.created_at ?? null,
  }));

export const roundInvitationResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: roundInvitationSchema.optional().nullable(),
  invitation: roundInvitationSchema.optional().nullable(),
});

export const getRoundInvitationsResponseSchema = z.object({
  data: z.array(roundInvitationSchema).optional(),
  invitations: z.array(roundInvitationSchema).optional(),
});

export const roundInvitationActionResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: roundInvitationSchema.optional().nullable(),
});

export const roundGuestPaymentResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: jsonSchema.optional().nullable(),
  payment: jsonSchema.optional().nullable(),
});

const scoreEventSchema = z
  .object({
    seq: z.union([z.number(), z.string()]).optional().nullable(),
    sequence: z.union([z.number(), z.string()]).optional().nullable(),
    eventType: z.string().optional().nullable(),
    event_type: z.string().optional().nullable(),
    roundId: z.string().uuid().optional().nullable(),
    round_id: z.string().uuid().optional().nullable(),
    accountId: z.string().uuid().optional().nullable(),
    account_id: z.string().uuid().optional().nullable(),
    payload: jsonSchema.optional().nullable(),
    createdAt: z.string().optional().nullable(),
    created_at: z.string().optional().nullable(),
  })
  .passthrough()
  .transform((event) => ({
    ...event,
    seq: toNumber(event.seq ?? event.sequence),
    eventType: event.eventType ?? event.event_type ?? null,
    roundId: event.roundId ?? event.round_id ?? null,
    accountId: event.accountId ?? event.account_id ?? null,
    createdAt: event.createdAt ?? event.created_at ?? null,
  }));

export const getRoundScoreEventsParamsSchema = z.object({
  since_seq: z.number().int().nonnegative().optional(),
  sinceSeq: z.number().int().nonnegative().optional(),
  limit: z.number().int().positive().optional(),
});

export const getRoundScoreEventsResponseSchema = z.object({
  data: z.array(scoreEventSchema).optional(),
  events: z.array(scoreEventSchema).optional(),
  scoreEvents: z.array(scoreEventSchema).optional(),
  score_events: z.array(scoreEventSchema).optional(),
  nextSeq: z.union([z.number(), z.string()]).optional().nullable(),
  next_seq: z.union([z.number(), z.string()]).optional().nullable(),
});

export const starterParticipantSchema = z
  .object({
    accountId: z.string().optional().nullable(),
    account_id: z.string().optional().nullable(),
    firstName: z.string().optional().nullable(),
    first_name: z.string().optional().nullable(),
    lastName: z.string().optional().nullable(),
    last_name: z.string().optional().nullable(),
    email: z.string().optional().nullable(),
    phoneNumber: z.string().optional().nullable(),
    phone_number: z.string().optional().nullable(),
    handicap: z.number().optional().nullable(),
    tybid: z.string().optional().nullable(),
    startingHole: z.number().int().optional().nullable(),
    starting_hole: z.number().int().optional().nullable(),
    expectedStartingHole: z.number().int().optional().nullable(),
    expected_starting_hole: z.number().int().optional().nullable(),
    isStarterValidated: z.boolean().optional().nullable(),
    is_starter_validated: z.boolean().optional().nullable(),
    isValidated: z.boolean().optional().nullable(),
    is_validated: z.boolean().optional().nullable(),
    starterValidatedAt: z.string().optional().nullable(),
    starter_validated_at: z.string().optional().nullable(),
    validatedAt: z.string().optional().nullable(),
    validated_at: z.string().optional().nullable(),
    starterValidatedHole: z.number().int().optional().nullable(),
    starter_validated_hole: z.number().int().optional().nullable(),
    starterValidationNotes: z.string().optional().nullable(),
    starter_validation_notes: z.string().optional().nullable(),
    notes: z.string().optional().nullable(),
    status: z.string().optional().nullable(),
  })
  .passthrough()
  .transform((p) => ({
    accountId: p.accountId ?? p.account_id ?? null,
    firstName: p.firstName ?? p.first_name ?? null,
    lastName: p.lastName ?? p.last_name ?? null,
    email: p.email ?? null,
    phoneNumber: p.phoneNumber ?? p.phone_number ?? null,
    handicap: p.handicap ?? null,
    tybid: p.tybid ?? null,
    startingHole: p.startingHole ?? p.starting_hole ?? p.expectedStartingHole ?? p.expected_starting_hole ?? null,
    isValidated: p.isStarterValidated ?? p.is_starter_validated ?? p.isValidated ?? p.is_validated ?? false,
    validatedAt: p.starterValidatedAt ?? p.starter_validated_at ?? p.validatedAt ?? p.validated_at ?? null,
    validatedHole: p.starterValidatedHole ?? p.starter_validated_hole ?? null,
    validationNotes: p.starterValidationNotes ?? p.starter_validation_notes ?? null,
    notes: p.notes ?? null,
    status: p.status ?? null,
  }));

export const getStarterParticipantsParamsSchema = z.object({
  identifier: z.string().optional(),
  starting_hole: z
    .union([z.number().int(), z.string().transform((s) => Number(s))])
    .optional(),
});

export const getStarterParticipantsResponseSchema = z.object({
  data: z.array(starterParticipantSchema).optional(),
  participants: z.array(starterParticipantSchema).optional(),
  status_code: z.number().optional(),
  message: z.string().optional(),
});

export const validateStarterParticipantRequestSchema = z.object({
  startingHole: z.number().int().positive(),
  notes: z.string().optional(),
});

export const validateStarterParticipantResponseSchema = z.object({
  status_code: z.number().optional(),
  message: z.string().optional(),
  data: starterParticipantSchema.optional().nullable(),
});

export type Round = z.infer<typeof roundSchema>;
export type RoundParticipant = z.infer<typeof roundParticipantSchema>;
export type RoundScore = z.infer<typeof roundScoreSchema>;
export type RoundScorecard = z.infer<typeof roundScorecardSchema>;
export type GetRoundsParams = z.infer<typeof getRoundsParamsSchema>;
export type GetRoundsResponse = z.infer<typeof getRoundsResponseSchema>;
export type CreateRoundRequest = z.input<typeof createRoundRequestSchema>;
export type CreateRoundResponse = z.infer<typeof createRoundResponseSchema>;
export type UpdateRoundRequest = z.input<typeof updateRoundRequestSchema>;
export type UpdateRoundResponse = z.infer<typeof updateRoundResponseSchema>;
export type AddRoundParticipantsRequest = z.infer<typeof addRoundParticipantsRequestSchema>;
export type AddRoundParticipantsResponse = z.infer<typeof addRoundParticipantsResponseSchema>;
export type GetRoundParticipantsResponse = z.infer<typeof getRoundParticipantsResponseSchema>;
export type RemoveRoundParticipantResponse = z.infer<typeof removeRoundParticipantResponseSchema>;
export type AddRoundScoresRequest = z.input<typeof addRoundScoresRequestSchema>;
export type AddRoundScoresResponse = z.infer<typeof addRoundScoresResponseSchema>;
export type GetRoundScoresResponse = z.infer<typeof getRoundScoresResponseSchema>;
export type GetRoundScorecardResponse = z.infer<typeof getRoundScorecardResponseSchema>;
export type CompleteRoundResponse = z.infer<typeof completeRoundResponseSchema>;
export type InviteRoundGuestRequest = z.input<typeof inviteRoundGuestRequestSchema>;
export type RoundInvitation = z.infer<typeof roundInvitationSchema>;
export type RoundInvitationResponse = z.infer<typeof roundInvitationResponseSchema>;
export type GetRoundInvitationsResponse = z.infer<typeof getRoundInvitationsResponseSchema>;
export type RoundInvitationActionResponse = z.infer<typeof roundInvitationActionResponseSchema>;
export type RoundGuestPaymentResponse = z.infer<typeof roundGuestPaymentResponseSchema>;
export type RoundScoreEvent = z.infer<typeof scoreEventSchema>;
export type GetRoundScoreEventsParams = z.infer<typeof getRoundScoreEventsParamsSchema>;
export type StarterParticipant = z.infer<typeof starterParticipantSchema>;
export type GetStarterParticipantsParams = z.infer<typeof getStarterParticipantsParamsSchema>;
export type GetStarterParticipantsResponse = z.infer<typeof getStarterParticipantsResponseSchema>;
export type ValidateStarterParticipantRequest = z.infer<typeof validateStarterParticipantRequestSchema>;
export type ValidateStarterParticipantResponse = z.infer<typeof validateStarterParticipantResponseSchema>;
export type GetRoundScoreEventsResponse = z.infer<typeof getRoundScoreEventsResponseSchema>;
