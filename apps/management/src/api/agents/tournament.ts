import { apiClient } from '../client';
import { toCamelCaseDeep } from '@/lib/case';
import {
  createTournamentRequestSchema,
  createTournamentResponseSchema,
  updateTournamentRequestSchema,
  getTournamentsParamsSchema,
  getTournamentsResponseSchema,
  getTournamentResponseSchema,
  getTournamentRegistrationsResponseSchema,
  updateRegistrationStatusRequestSchema,
  updateRegistrationStatusResponseSchema,
  createTournamentTeamsRequestSchema,
  getTournamentTeamsResponseSchema,
  addMembersToTeamRequestSchema,
  removeMembersFromTeamRequestSchema,
  createTournamentRoundRequestSchema,
  createTournamentRoundResponseSchema,
  getTournamentRoundsResponseSchema,
  getTournamentLeaderboardParamsSchema,
  getTournamentLeaderboardResponseSchema,
  addTournamentParticipantsRequestSchema,
  addTournamentParticipantsResponseSchema,
  registerForTournamentRequestSchema,
  registerForTournamentResponseSchema,
  updateScoringPermissionsRequestSchema,
  updateScoringPermissionsResponseSchema,
  submitTournamentScoresRequestSchema,
  submitTournamentScoresResponseSchema,
  scoreEventParamsSchema,
  scoreEventsResponseSchema,
  tournamentScoreboardResponseSchema,
  scoringDashboardResponseSchema,
  myScoringPermissionsResponseSchema,
  type CreateTournamentRequest,
  type CreateTournamentResponse,
  type UpdateTournamentRequest,
  type GetTournamentsParams,
  type GetTournamentsResponse,
  type GetTournamentResponse,
  type GetTournamentRegistrationsResponse,
  type UpdateRegistrationStatusRequest,
  type UpdateRegistrationStatusResponse,
  type CreateTournamentTeamsRequest,
  type GetTournamentTeamsResponse,
  type AddMembersToTeamRequest,
  type RemoveMembersFromTeamRequest,
  type CreateTournamentRoundRequest,
  type CreateTournamentRoundResponse,
  type GetTournamentRoundsResponse,
  type GetTournamentLeaderboardParams,
  type GetTournamentLeaderboardResponse,
  type Tournament,
  type AddTournamentParticipantsRequest,
  type AddTournamentParticipantsResponse,
  type RegisterForTournamentRequest,
  type RegisterForTournamentResponse,
  type UpdateScoringPermissionsRequest,
  type UpdateScoringPermissionsResponse,
  type SubmitTournamentScoresRequest,
  type SubmitTournamentScoresResponse,
  type ScoreEventParams,
  type ScoreEventsResponse,
  type TournamentScoreboardResponse,
  type TournamentScoringDashboardResponse,
  type MyScoringPermissionsResponse,
  confirmTournamentPaymentRequestSchema,
  confirmTournamentPaymentResponseSchema,
  type ConfirmTournamentPaymentRequest,
  type ConfirmTournamentPaymentResponse,
  getAccountTournamentRegistrationsResponseSchema,
  type AccountTournamentRegistration,
} from '../schemas/tournament.schema';

export type TournamentsListResult = {
  items: Tournament[];
  total: number;
  page: number;
  pageSize: number;
  meta?: GetTournamentsResponse['meta'];
  raw: GetTournamentsResponse;
};

const appendQueryParams = (queryParams: URLSearchParams, params: Record<string, unknown>) => {
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      queryParams.append(key, String(value));
    }
  });
};

/**
 * Create tournament (management endpoint)
 */
export const createTournament = async (data: CreateTournamentRequest): Promise<CreateTournamentResponse> => {
  const validatedData = createTournamentRequestSchema.parse(data);
  const response = await apiClient.post<CreateTournamentResponse>('/tournaments', validatedData);
  return createTournamentResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Update tournament by ID (management endpoint)
 */
export const updateTournament = async (id: string, data: UpdateTournamentRequest): Promise<CreateTournamentResponse> => {
  const validatedData = updateTournamentRequestSchema.parse(data);
  const response = await apiClient.patch<CreateTournamentResponse>(`/tournaments/${id}/`, validatedData);
  return createTournamentResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Get tournaments with filters (management endpoint)
 */
export const getTournaments = async (params?: GetTournamentsParams): Promise<TournamentsListResult> => {
  const validatedParams = params ? getTournamentsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();
  appendQueryParams(queryParams, validatedParams);
  
  const url = `/tournaments${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetTournamentsResponse>(url);
  const parsed = getTournamentsResponseSchema.parse(toCamelCaseDeep(response.data));
  const items = Array.isArray(parsed.tournaments)
    ? parsed.tournaments
    : Array.isArray(parsed.data)
    ? parsed.data
    : [];

  return {
    items,
    total: parsed.meta?.total ?? parsed.total ?? items.length,
    page: parsed.meta?.page ?? validatedParams.page ?? 1,
    pageSize: parsed.meta?.pageSize ?? validatedParams.pageSize ?? (items.length || 25),
    meta: parsed.meta,
    raw: parsed,
  };
};

/**
 * Get single tournament by ID (management endpoint)
 */
export const getTournament = async (id: string): Promise<GetTournamentResponse> => {
  const response = await apiClient.get<GetTournamentResponse>(`/tournaments/${id}`);
  return getTournamentResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Get tournament registrations (management endpoint)
 */
export const getTournamentRegistrations = async (tournamentId: string): Promise<GetTournamentRegistrationsResponse> => {
  const response = await apiClient.get<GetTournamentRegistrationsResponse>(
    `/tournaments/${tournamentId}/registrations`
  );
  return getTournamentRegistrationsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Register current user for a tournament.
 */
export const registerForTournament = async (
  tournamentId: string,
  data: RegisterForTournamentRequest
): Promise<RegisterForTournamentResponse> => {
  const validatedData = registerForTournamentRequestSchema.parse(data);
  const response = await apiClient.post<RegisterForTournamentResponse>(
    `/tournaments/${tournamentId}/register`,
    validatedData
  );
  return registerForTournamentResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Admin direct participant onboarding.
 */
export const addTournamentParticipants = async (
  tournamentId: string,
  data: AddTournamentParticipantsRequest
): Promise<AddTournamentParticipantsResponse> => {
  const validatedData = addTournamentParticipantsRequestSchema.parse(data);
  const response = await apiClient.post<AddTournamentParticipantsResponse>(
    `/tournaments/${tournamentId}/participants`,
    validatedData
  );
  return addTournamentParticipantsResponseSchema.parse(toCamelCaseDeep(response.data));
};

export type NotifyRegistrantsResult = {
  playersNotified: number;
  marshalsNotified: number;
  skipped: number;
};

/**
 * Send each confirmed registrant their schedule notification: players get their
 * tee-off time + tee, marshals get their assigned hole(s). Triggered on demand.
 */
export const notifyTournamentRegistrants = async (
  tournamentId: string,
  sendEmail = false
): Promise<NotifyRegistrantsResult> => {
  const response = await apiClient.post(
    `/tournaments/${tournamentId}/notify-registrants`,
    { send_email: sendEmail }
  );
  const body = toCamelCaseDeep(response.data) as {
    data?: Partial<NotifyRegistrantsResult>;
  } & Partial<NotifyRegistrantsResult>;
  const result = body.data ?? body;
  return {
    playersNotified: Number(result.playersNotified ?? 0),
    marshalsNotified: Number(result.marshalsNotified ?? 0),
    skipped: Number(result.skipped ?? 0),
  };
};

/**
 * Update registration status (management endpoint)
 */
export const updateRegistrationStatus = async (
  registrationId: string,
  data: UpdateRegistrationStatusRequest
): Promise<UpdateRegistrationStatusResponse> => {
  const validatedData = updateRegistrationStatusRequestSchema.parse(data);
  const response = await apiClient.patch<UpdateRegistrationStatusResponse>(
    `/tournaments/registrations/${registrationId}/status`,
    validatedData
  );
  return updateRegistrationStatusResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Remove someone from a tournament (deletes the registration; not a cancellation).
 * A person with recorded scores needs `force`.
 */
export const removeRegistration = async (registrationId: string, force = false): Promise<void> => {
  await apiClient.delete(`/tournaments/registrations/${registrationId}/`, {
    params: force ? { force: true } : undefined,
  });
};

/** Replace a registration's roles (player / marshal / official / spectator). */
export const updateRegistrationRoles = async (registrationId: string, roles: string[]): Promise<void> => {
  await apiClient.patch(`/tournaments/registrations/${registrationId}/role/`, { roles });
};

export type RegistrationDetailsUpdate = {
  first_name?: string;
  last_name?: string;
  handicap_index?: number | null;
  playing_handicap?: number | null;
  tee_time?: string | null;
  position?: number | null;
  entry_status?: string;
};

/** Edit a player's details from the registrations table (name, handicaps, tee time, position). */
export const updateRegistrationDetails = async (
  registrationId: string,
  payload: RegistrationDetailsUpdate,
): Promise<void> => {
  await apiClient.patch(`/tournaments/registrations/${registrationId}/details/`, payload);
};

/** Set a player's playing handicap by hand; `null` goes back to index x allowance. */
export const setRegistrationPlayingHandicap = async (
  registrationId: string,
  playingHandicap: number | null,
): Promise<void> => {
  await apiClient.patch(`/tournaments/registrations/${registrationId}/playing-handicap/`, {
    playing_handicap: playingHandicap,
  });
};

/**
 * Admin assign marshal/official scoring permissions.
 */
export const updateRegistrationScoringPermissions = async (
  registrationId: string,
  data: UpdateScoringPermissionsRequest
): Promise<UpdateScoringPermissionsResponse> => {
  const validatedData = updateScoringPermissionsRequestSchema.parse(data);
  const response = await apiClient.patch<UpdateScoringPermissionsResponse>(
    `/tournaments/registrations/${registrationId}/scoring-permissions/`,
    validatedData
  );
  return updateScoringPermissionsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Create tournament teams (management endpoint)
 */
export const createTournamentTeams = async (
  tournamentId: string,
  data: CreateTournamentTeamsRequest
): Promise<GetTournamentTeamsResponse> => {
  const validatedData = createTournamentTeamsRequestSchema.parse(data);
  const response = await apiClient.post<GetTournamentTeamsResponse>(
    `/tournaments/${tournamentId}/teams`,
    validatedData
  );
  return getTournamentTeamsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Get tournament teams (management endpoint)
 */
export const getTournamentTeams = async (tournamentId: string): Promise<GetTournamentTeamsResponse> => {
  const response = await apiClient.get<GetTournamentTeamsResponse>(`/tournaments/${tournamentId}/teams`);
  return getTournamentTeamsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Add members to team (management endpoint)
 */
export const addMembersToTeam = async (
  tournamentId: string,
  teamId: string,
  data: AddMembersToTeamRequest
): Promise<GetTournamentTeamsResponse> => {
  const validatedData = addMembersToTeamRequestSchema.parse(data);
  const response = await apiClient.post<GetTournamentTeamsResponse>(
    `/tournaments/${tournamentId}/teams/${teamId}/members`,
    validatedData
  );
  return getTournamentTeamsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Permanently delete a tournament with its entries, rounds and scores
 * (management endpoint; admin/staff only).
 */
export const deleteTournament = async (tournamentId: string): Promise<void> => {
  await apiClient.delete(`/tournaments/${tournamentId}/`);
};

/**
 * Remove members from team (management endpoint)
 */
export const removeMembersFromTeam = async (
  tournamentId: string,
  teamId: string,
  data: RemoveMembersFromTeamRequest
): Promise<void> => {
  const validatedData = removeMembersFromTeamRequestSchema.parse(data);
  await apiClient.delete(`/tournaments/${tournamentId}/teams/${teamId}/members`, { data: validatedData });
};

/**
 * Create tournament round (management endpoint)
 */
export const createTournamentRound = async (
  tournamentId: string,
  data: CreateTournamentRoundRequest
): Promise<CreateTournamentRoundResponse> => {
  const validatedData = createTournamentRoundRequestSchema.parse(data);
  const response = await apiClient.post<CreateTournamentRoundResponse>(
    `/tournaments/${tournamentId}/rounds`,
    validatedData
  );
  return createTournamentRoundResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Get tournament rounds (management endpoint)
 */
export const getTournamentRounds = async (tournamentId: string): Promise<GetTournamentRoundsResponse> => {
  const response = await apiClient.get<GetTournamentRoundsResponse>(`/tournaments/${tournamentId}/rounds`);
  return getTournamentRoundsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Get tournament leaderboard (management endpoint)
 */
export const getTournamentLeaderboard = async (
  tournamentId: string,
  params?: GetTournamentLeaderboardParams
): Promise<GetTournamentLeaderboardResponse> => {
  const validatedParams = params ? getTournamentLeaderboardParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();
  appendQueryParams(queryParams, {
    ...validatedParams,
    group_by: validatedParams.group_by ?? validatedParams.groupBy,
  });
  queryParams.delete('groupBy');
  
  const url = `/tournaments/${tournamentId}/leaderboard${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetTournamentLeaderboardResponse>(url);
  return getTournamentLeaderboardResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Admin submit tournament round scores.
 */
export const submitTournamentRoundScores = async (
  tournamentId: string,
  roundId: string,
  data: SubmitTournamentScoresRequest
): Promise<SubmitTournamentScoresResponse> => {
  const validatedData = submitTournamentScoresRequestSchema.parse(data);
  const response = await apiClient.post<SubmitTournamentScoresResponse>(
    `/tournaments/${tournamentId}/rounds/${roundId}/scores`,
    validatedData
  );
  return submitTournamentScoresResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Scoped marshal/official/admin score entry.
 */
export const submitTournamentScoreEntry = async (
  tournamentId: string,
  roundId: string,
  data: SubmitTournamentScoresRequest
): Promise<SubmitTournamentScoresResponse> => {
  const validatedData = submitTournamentScoresRequestSchema.parse(data);
  const response = await apiClient.post<SubmitTournamentScoresResponse>(
    `/tournaments/${tournamentId}/rounds/${roundId}/scores/entry/`,
    validatedData
  );
  return submitTournamentScoresResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Fetch replayable tournament score events.
 */
export const getTournamentScoreEvents = async (
  tournamentId: string,
  params?: ScoreEventParams
): Promise<ScoreEventsResponse> => {
  const validatedParams = params ? scoreEventParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();
  appendQueryParams(queryParams, {
    since_seq: validatedParams.since_seq ?? validatedParams.sinceSeq,
    limit: validatedParams.limit,
  });

  const url = `/tournaments/${tournamentId}/score-events/${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<ScoreEventsResponse>(url);
  return scoreEventsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Fetch authoritative tournament scoreboard snapshot.
 */
export const getTournamentScoreboard = async (
  tournamentId: string
): Promise<TournamentScoreboardResponse> => {
  const response = await apiClient.get<TournamentScoreboardResponse>(
    `/tournaments/${tournamentId}/scoreboard`
  );
  return tournamentScoreboardResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Fetch scoring dashboard scoped to the current user/admin.
 */
export const getTournamentScoringDashboard = async (
  tournamentId: string
): Promise<TournamentScoringDashboardResponse> => {
  const response = await apiClient.get<TournamentScoringDashboardResponse>(
    `/tournaments/${tournamentId}/scoring-dashboard/`
  );
  return scoringDashboardResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Fetch current user's marshal/official scoring permissions.
 */
export const getMyTournamentScoringPermissions = async (
  tournamentId: string
): Promise<MyScoringPermissionsResponse> => {
  const response = await apiClient.get<MyScoringPermissionsResponse>(
    `/tournaments/${tournamentId}/my-scoring-permissions/`
  );
  return myScoringPermissionsResponseSchema.parse(toCamelCaseDeep(response.data));
};

/**
 * Get any account's tournament registrations (Admin/Staff only) -- the
 * account-detail page's tournaments section.
 */
export const getAccountTournamentRegistrations = async (
  accountId: string,
): Promise<AccountTournamentRegistration[]> => {
  const response = await apiClient.get(`/tournaments/account/${accountId}/registrations/`);
  const parsed = getAccountTournamentRegistrationsResponseSchema.parse(
    toCamelCaseDeep(response.data),
  );
  return parsed.data ?? [];
};

/**
 * Confirm tournament payment (management endpoint)
 */
export const confirmTournamentPayment = async (
  data: ConfirmTournamentPaymentRequest
): Promise<ConfirmTournamentPaymentResponse> => {
  const validatedData = confirmTournamentPaymentRequestSchema.parse(data);
  const response = await apiClient.post<ConfirmTournamentPaymentResponse>(
    '/tournaments/confirm-payment',
    validatedData
  );
  return confirmTournamentPaymentResponseSchema.parse(toCamelCaseDeep(response.data));
};

export type HandicapChartMeta = { name?: string; entries?: number; uploaded_at?: string; course_rating?: number | null; slope_rating?: number | null; course_par?: number | null } | null;
/** Every handicap switch is a boolean key; add a key here and in the card's SWITCHES list to add a setting. */
export type HandicapSwitches = {
  use_chart: boolean;
  apply_allowance: boolean;
  show_on_scoreboard: boolean;
  show_gross_net: boolean;
  sort_by_holes_first: boolean;
};
export type HandicapConfig = HandicapSwitches & { chart: HandicapChartMeta };
export type HandicapApplied = { updated: number; unchanged: number; no_index: number; manual: number; not_in_chart: number };

export const getHandicapConfig = async (tournamentId: string): Promise<HandicapConfig> => {
  const response = await apiClient.get<{ data: HandicapConfig }>(`/tournaments/${tournamentId}/handicap-config/`);
  return response.data.data;
};

/** Switch the chart / scoreboard display; the API re-applies day handicaps straight away. */
export const updateHandicapConfig = async (
  tournamentId: string,
  body: Partial<HandicapSwitches>,
): Promise<HandicapConfig & { applied: HandicapApplied }> => {
  const response = await apiClient.put<{ data: HandicapConfig & { applied: HandicapApplied } }>(
    `/tournaments/${tournamentId}/handicap-config/`,
    body,
  );
  return response.data.data;
};

/** Upload the club handicap chart (PDF or CSV): it is read and applied to every player at once. */
export const uploadHandicapChart = async (
  tournamentId: string,
  file: File,
): Promise<HandicapConfig & { applied: HandicapApplied }> => {
  const form = new FormData();
  form.append('file', file);
  const response = await apiClient.post<{ data: HandicapConfig & { applied: HandicapApplied } }>(
    `/tournaments/${tournamentId}/handicap-chart/`,
    form,
    { headers: { 'Content-Type': 'multipart/form-data' } },
  );
  return response.data.data;
};

/** Admin: remove one hole's score for a player (audited; the live scoreboard updates at once). */
export const removePlayerScore = async (
  tournamentId: string,
  roundId: string,
  accountId: string,
  holeNumber: number,
): Promise<void> => {
  await apiClient.delete(`/tournaments/${tournamentId}/rounds/${roundId}/scores/${accountId}/${holeNumber}/`);
};

export type MissingScore = {
  round_number: number;
  account_id: string;
  player: string;
  hole_number: number;
  par?: number | null;
  /** Marshals assigned to this hole; empty means any marshal may score it. */
  marshals: string[];
  any_marshal?: string[];
  last_recorded_by?: string | null;
};
export type MissingScoresReport = {
  missing: MissingScore[];
  missing_count: number;
  players_affected: number;
  /** Holes players have not reached yet (not a problem). */
  pending_count: number;
  by_hole: Array<{ hole_number: number; marshals: string[]; players: number }>;
};

/** Admin: holes skipped in a player's card, and the marshal responsible for each. */
export const getMissingScores = async (tournamentId: string): Promise<MissingScoresReport> => {
  const response = await apiClient.get<{ data: MissingScoresReport }>(`/tournaments/${tournamentId}/missing-scores/`);
  return response.data.data;
};

export type ResetScoreboardResult = {
  tournament_id: string;
  scores_deleted: number;
  events_deleted: number;
  audit_logs_deleted: number;
  rounds_affected: number;
};

/** Admin: wipe every score, event and audit log for a tournament. */
export const resetTournamentScoreboard = async (
  tournamentId: string,
): Promise<ResetScoreboardResult> => {
  const response = await apiClient.post<{ data: ResetScoreboardResult }>(
    `/tournaments/${tournamentId}/scoreboard/reset/`,
  );
  return response.data.data;
};
