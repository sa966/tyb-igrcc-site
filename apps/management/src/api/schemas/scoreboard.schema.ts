import { z } from "zod";

const nullableNumberInput = z.union([z.number(), z.string()]).optional().nullable();

const tournamentSummarySchema = z
  .object({
    id: z.string().uuid().optional().nullable(),
    name: z.string().optional().nullable(),
    status: z.string().optional().nullable(),
    format: z.string().optional().nullable(),
    numberOfRounds: nullableNumberInput.optional(),
    number_of_rounds: nullableNumberInput.optional(),
    startDate: z.string().optional().nullable(),
    start_date: z.string().optional().nullable(),
    endDate: z.string().optional().nullable(),
    end_date: z.string().optional().nullable(),
    cutEnabled: z.boolean().optional().nullable(),
    cut_enabled: z.boolean().optional().nullable(),
  })
  .passthrough()
  .transform((tournament) => ({
    ...tournament,
    numberOfRounds:
      (typeof tournament.numberOfRounds === "number"
        ? tournament.numberOfRounds
        : typeof tournament.numberOfRounds === "string"
          ? Number(tournament.numberOfRounds)
          : undefined) ??
      (typeof tournament.number_of_rounds === "number"
        ? tournament.number_of_rounds
        : typeof tournament.number_of_rounds === "string"
          ? Number(tournament.number_of_rounds)
          : undefined) ??
      null,
    startDate: tournament.startDate ?? tournament.start_date ?? null,
    endDate: tournament.endDate ?? tournament.end_date ?? null,
    cutEnabled: tournament.cutEnabled ?? tournament.cut_enabled ?? null,
  }));

const roundSummarySchema = z
  .object({
    roundId: z.string().uuid().optional().nullable(),
    round_id: z.string().uuid().optional().nullable(),
    roundNumber: nullableNumberInput.optional(),
    round_number: nullableNumberInput.optional(),
    name: z.string().optional().nullable(),
    holeCount: nullableNumberInput.optional(),
    hole_count: nullableNumberInput.optional(),
    isComplete: z.boolean().optional().nullable(),
    is_complete: z.boolean().optional().nullable(),
  })
  .passthrough()
  .transform((round) => ({
    ...round,
    roundId: round.roundId ?? round.round_id ?? null,
    roundNumber:
      (typeof round.roundNumber === "number"
        ? round.roundNumber
        : typeof round.roundNumber === "string"
          ? Number(round.roundNumber)
          : undefined) ??
      (typeof round.round_number === "number"
        ? round.round_number
        : typeof round.round_number === "string"
          ? Number(round.round_number)
          : undefined) ??
      null,
    holeCount:
      (typeof round.holeCount === "number"
        ? round.holeCount
        : typeof round.holeCount === "string"
          ? Number(round.holeCount)
          : undefined) ??
      (typeof round.hole_count === "number"
        ? round.hole_count
        : typeof round.hole_count === "string"
          ? Number(round.hole_count)
          : undefined) ??
      null,
    isComplete: round.isComplete ?? round.is_complete ?? null,
  }));

const cutlineSchema = z
  .object({
    enabled: z.boolean().optional().nullable(),
    active: z.boolean().optional().nullable(),
    tiesAtCut: nullableNumberInput.optional(),
    ties_at_cut: nullableNumberInput.optional(),
    qualifiedCount: nullableNumberInput.optional(),
    qualified_count: nullableNumberInput.optional(),
  })
  .passthrough()
  .transform((cutline) => ({
    ...cutline,
    tiesAtCut:
      (typeof cutline.tiesAtCut === "number"
        ? cutline.tiesAtCut
        : typeof cutline.tiesAtCut === "string"
          ? Number(cutline.tiesAtCut)
          : undefined) ??
      (typeof cutline.ties_at_cut === "number"
        ? cutline.ties_at_cut
        : typeof cutline.ties_at_cut === "string"
          ? Number(cutline.ties_at_cut)
          : undefined) ??
      null,
    qualifiedCount:
      (typeof cutline.qualifiedCount === "number"
        ? cutline.qualifiedCount
        : typeof cutline.qualifiedCount === "string"
          ? Number(cutline.qualifiedCount)
          : undefined) ??
      (typeof cutline.qualified_count === "number"
        ? cutline.qualified_count
        : typeof cutline.qualified_count === "string"
          ? Number(cutline.qualified_count)
          : undefined) ??
      null,
  }));

const scoreboardPlayerSchema = z
  .object({
    firstName: z.string().optional().nullable(),
    first_name: z.string().optional().nullable(),
    lastName: z.string().optional().nullable(),
    last_name: z.string().optional().nullable(),
    displayName: z.string().optional().nullable(),
    display_name: z.string().optional().nullable(),
    username: z.string().optional().nullable(),
    tybid: z.string().optional().nullable(),
    profileImageUrl: z.string().optional().nullable(),
    profile_image_url: z.string().optional().nullable(),
    handicap: nullableNumberInput.optional(),
  })
  .passthrough()
  .transform((player) => ({
    ...player,
    firstName: player.firstName ?? player.first_name ?? null,
    lastName: player.lastName ?? player.last_name ?? null,
    displayName: player.displayName ?? player.display_name ?? null,
    profileImageUrl: player.profileImageUrl ?? player.profile_image_url ?? null,
    handicap:
      (typeof player.handicap === "number"
        ? player.handicap
        : typeof player.handicap === "string"
          ? Number(player.handicap)
          : undefined) ?? null,
  }));

const roundSplitSchema = z
  .object({
    strokes: nullableNumberInput.optional(),
    toPar: nullableNumberInput.optional(),
    to_par: nullableNumberInput.optional(),
    toParLabel: z.string().optional().nullable(),
    to_par_label: z.string().optional().nullable(),
    thru: z.union([z.string(), z.number()]).optional().nullable(),
    isComplete: z.boolean().optional().nullable(),
    is_complete: z.boolean().optional().nullable(),
  })
  .passthrough()
  .transform((split) => ({
    ...split,
    toPar:
      (typeof split.toPar === "number"
        ? split.toPar
        : typeof split.toPar === "string"
          ? Number(split.toPar)
          : undefined) ??
      (typeof split.to_par === "number"
        ? split.to_par
        : typeof split.to_par === "string"
          ? Number(split.to_par)
          : undefined) ??
      null,
    toParLabel: split.toParLabel ?? split.to_par_label ?? null,
    isComplete: split.isComplete ?? split.is_complete ?? null,
  }));

const scoreboardEntrySchema = z
  .object({
    accountId: z.string().uuid().optional().nullable(),
    account_id: z.string().uuid().optional().nullable(),
    player: scoreboardPlayerSchema.optional().nullable(),
    hasScore: z.boolean().optional().nullable(),
    has_score: z.boolean().optional().nullable(),
    totalStrokes: nullableNumberInput.optional(),
    total_strokes: nullableNumberInput.optional(),
    parPlayed: nullableNumberInput.optional(),
    par_played: nullableNumberInput.optional(),
    toPar: nullableNumberInput.optional(),
    to_par: nullableNumberInput.optional(),
    toParLabel: z.string().optional().nullable(),
    to_par_label: z.string().optional().nullable(),
    today: nullableNumberInput.optional(),
    todayLabel: z.string().optional().nullable(),
    today_label: z.string().optional().nullable(),
    thru: z.union([z.string(), z.number()]).optional().nullable(),
    holesPlayed: nullableNumberInput.optional(),
    holes_played: nullableNumberInput.optional(),
    rounds: z.array(z.record(z.string(), z.unknown())).optional().nullable(),
    roundSplits: z.record(z.string(), roundSplitSchema).optional().nullable(),
    round_splits: z.record(z.string(), roundSplitSchema).optional().nullable(),
    positionLabel: z.string().optional().nullable(),
    position_label: z.string().optional().nullable(),
    position: nullableNumberInput.optional(),
  })
  .passthrough()
  .transform((entry) => ({
    ...entry,
    accountId: entry.accountId ?? entry.account_id ?? null,
    hasScore: entry.hasScore ?? entry.has_score ?? null,
    totalStrokes:
      (typeof entry.totalStrokes === "number"
        ? entry.totalStrokes
        : typeof entry.totalStrokes === "string"
          ? Number(entry.totalStrokes)
          : undefined) ??
      (typeof entry.total_strokes === "number"
        ? entry.total_strokes
        : typeof entry.total_strokes === "string"
          ? Number(entry.total_strokes)
          : undefined) ??
      null,
    parPlayed:
      (typeof entry.parPlayed === "number"
        ? entry.parPlayed
        : typeof entry.parPlayed === "string"
          ? Number(entry.parPlayed)
          : undefined) ??
      (typeof entry.par_played === "number"
        ? entry.par_played
        : typeof entry.par_played === "string"
          ? Number(entry.par_played)
          : undefined) ??
      null,
    toPar:
      (typeof entry.toPar === "number"
        ? entry.toPar
        : typeof entry.toPar === "string"
          ? Number(entry.toPar)
          : undefined) ??
      (typeof entry.to_par === "number"
        ? entry.to_par
        : typeof entry.to_par === "string"
          ? Number(entry.to_par)
          : undefined) ??
      null,
    toParLabel: entry.toParLabel ?? entry.to_par_label ?? null,
    todayLabel: entry.todayLabel ?? entry.today_label ?? null,
    holesPlayed:
      (typeof entry.holesPlayed === "number"
        ? entry.holesPlayed
        : typeof entry.holesPlayed === "string"
          ? Number(entry.holesPlayed)
          : undefined) ??
      (typeof entry.holes_played === "number"
        ? entry.holes_played
        : typeof entry.holes_played === "string"
          ? Number(entry.holes_played)
          : undefined) ??
      null,
    roundSplits: entry.roundSplits ?? entry.round_splits ?? null,
    positionLabel: entry.positionLabel ?? entry.position_label ?? null,
    position:
      (typeof entry.position === "number"
        ? entry.position
        : typeof entry.position === "string"
          ? Number(entry.position)
          : undefined) ?? null,
  }));

export const tournamentScoreboardSnapshotSchema = z
  .object({
    tournament: tournamentSummarySchema.optional().nullable(),
    rounds: z.array(roundSummarySchema).optional().nullable(),
    cutline: cutlineSchema.optional().nullable(),
    entries: z.array(scoreboardEntrySchema).optional().nullable(),
  })
  .passthrough();

export const tournamentScoreboardEnvelopeSchema = z
  .object({
    status_code: z.number().optional().nullable(),
    message: z.string().optional().nullable(),
    data: tournamentScoreboardSnapshotSchema.optional().nullable(),
  })
  .passthrough();

export type TournamentScoreboardSnapshot = z.infer<typeof tournamentScoreboardSnapshotSchema>;
export type TournamentScoreboardEnvelope = z.infer<typeof tournamentScoreboardEnvelopeSchema>;

const paginationMetaSchema = z
  .object({
    page: z.number().optional(),
    pageSize: z.number().optional(),
    total: z.number().optional(),
    totalPages: z.number().optional(),
  })
  .optional();

export const publicScoreboardListItemSchema = z
  .object({
    tournamentId: z.string().uuid().optional().nullable(),
    tournament_id: z.string().uuid().optional().nullable(),
    name: z.string().optional().nullable(),
    status: z.string().optional().nullable(),
    format: z.string().optional().nullable(),
    startDate: z.string().optional().nullable(),
    start_date: z.string().optional().nullable(),
    endDate: z.string().optional().nullable(),
    end_date: z.string().optional().nullable(),
    numberOfRounds: nullableNumberInput.optional(),
    number_of_rounds: nullableNumberInput.optional(),
    isPublic: z.boolean().optional().nullable(),
    is_public: z.boolean().optional().nullable(),
    totalParticipants: nullableNumberInput.optional(),
    total_participants: nullableNumberInput.optional(),
    approvedParticipants: nullableNumberInput.optional(),
    approved_participants: nullableNumberInput.optional(),
    scoreboardUrl: z.string().optional().nullable(),
    scoreboard_url: z.string().optional().nullable(),
  })
  .passthrough()
  .transform((item) => ({
    ...item,
    tournamentId: item.tournamentId ?? item.tournament_id ?? null,
    startDate: item.startDate ?? item.start_date ?? null,
    endDate: item.endDate ?? item.end_date ?? null,
    numberOfRounds:
      (typeof item.numberOfRounds === "number"
        ? item.numberOfRounds
        : typeof item.numberOfRounds === "string"
          ? Number(item.numberOfRounds)
          : undefined) ??
      (typeof item.number_of_rounds === "number"
        ? item.number_of_rounds
        : typeof item.number_of_rounds === "string"
          ? Number(item.number_of_rounds)
          : undefined) ??
      null,
    isPublic: item.isPublic ?? item.is_public ?? null,
    totalParticipants:
      (typeof item.totalParticipants === "number"
        ? item.totalParticipants
        : typeof item.totalParticipants === "string"
          ? Number(item.totalParticipants)
          : undefined) ??
      (typeof item.total_participants === "number"
        ? item.total_participants
        : typeof item.total_participants === "string"
          ? Number(item.total_participants)
          : undefined) ??
      null,
    approvedParticipants:
      (typeof item.approvedParticipants === "number"
        ? item.approvedParticipants
        : typeof item.approvedParticipants === "string"
          ? Number(item.approvedParticipants)
          : undefined) ??
      (typeof item.approved_participants === "number"
        ? item.approved_participants
        : typeof item.approved_participants === "string"
          ? Number(item.approved_participants)
          : undefined) ??
      null,
    scoreboardUrl: item.scoreboardUrl ?? item.scoreboard_url ?? null,
  }));

export const publicScoreboardListEnvelopeSchema = z
  .object({
    status_code: z.number().optional().nullable(),
    message: z.string().optional().nullable(),
    data: z.array(publicScoreboardListItemSchema).optional().nullable(),
    meta: paginationMetaSchema,
  })
  .passthrough();

export type PublicScoreboardListItem = z.infer<typeof publicScoreboardListItemSchema>;
export type PublicScoreboardListEnvelope = z.infer<typeof publicScoreboardListEnvelopeSchema>;
