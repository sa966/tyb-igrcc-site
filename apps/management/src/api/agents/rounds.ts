import { isAxiosError } from "axios";

import { apiClient } from '../client';
import {
  addRoundParticipantsRequestSchema,
  addRoundParticipantsResponseSchema,
  addRoundScoresRequestSchema,
  addRoundScoresResponseSchema,
  completeRoundResponseSchema,
  createRoundRequestSchema,
  createRoundResponseSchema,
  getRoundParticipantsResponseSchema,
  getRoundResponseSchema,
  getRoundScorecardResponseSchema,
  getRoundScoresResponseSchema,
  getRoundScoreEventsParamsSchema,
  getRoundScoreEventsResponseSchema,
  getRoundInvitationsResponseSchema,
  getRoundsParamsSchema,
  getRoundsResponseSchema,
  inviteRoundGuestRequestSchema,
  roundGuestPaymentResponseSchema,
  roundInvitationActionResponseSchema,
  roundInvitationResponseSchema,
  removeRoundParticipantResponseSchema,
  updateRoundRequestSchema,
  updateRoundResponseSchema,
  getStarterParticipantsParamsSchema,
  getStarterParticipantsResponseSchema,
  validateStarterParticipantRequestSchema,
  validateStarterParticipantResponseSchema,
  type AddRoundParticipantsRequest,
  type AddRoundScoresRequest,
  type CompleteRoundResponse,
  type CreateRoundRequest,
  type GetRoundsParams,
  type GetRoundsResponse,
  type RemoveRoundParticipantResponse,
  type Round,
  type RoundParticipant,
  type RoundScore,
  type RoundScorecard,
  type RoundScoreEvent,
  type GetRoundScoreEventsParams,
  type GetRoundScoreEventsResponse,
  type GetRoundInvitationsResponse,
  type InviteRoundGuestRequest,
  type RoundGuestPaymentResponse,
  type RoundInvitation,
  type RoundInvitationActionResponse,
  type RoundInvitationResponse,
  type UpdateRoundRequest,
  type GetStarterParticipantsParams,
  type GetStarterParticipantsResponse,
  type ValidateStarterParticipantRequest,
  type ValidateStarterParticipantResponse,
} from '../schemas/rounds.schema';

export type RoundsListResult = {
  items: Round[];
  total: number;
  page: number;
  pageSize: number;
  raw: GetRoundsResponse;
};

const DEFAULT_PAGE_SIZE = 25;

/**
 * Get rounds (management endpoint)
 */
export const getRounds = async (params?: GetRoundsParams): Promise<RoundsListResult> => {
  const validatedParams = params ? getRoundsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();

  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      const queryKey = { isComplete: 'is_complete', appOnly: 'app_only' }[key] ?? key;
      queryParams.append(queryKey, String(value));
    }
  });

  const url = `/rounds${queryParams.toString() ? `?${queryParams.toString()}` : ''}`;
  const response = await apiClient.get<GetRoundsResponse>(url);
  const parsed = getRoundsResponseSchema.parse(response.data);
  const items = Array.isArray(parsed.rounds)
    ? parsed.rounds
    : Array.isArray(parsed.data)
    ? parsed.data
    : [];

  const total = parsed.total ?? parsed.meta?.total ?? items.length;
  const page = parsed.page ?? parsed.meta?.page ?? validatedParams.page ?? 1;
  const pageSize =
    parsed.pageSize ?? parsed.meta?.pageSize ?? validatedParams.pageSize ?? DEFAULT_PAGE_SIZE;

  return {
    items,
    total,
    page,
    pageSize,
    raw: parsed,
  };
};

/**
 * Create round (management endpoint)
 */
export const createRound = async (data: CreateRoundRequest): Promise<Round | null> => {
  const validatedData = createRoundRequestSchema.parse(data);
  const response = await apiClient.post('/rounds', validatedData);
  const parsed = createRoundResponseSchema.parse(response.data);
  return parsed.data ?? null;
};

/**
 * Get single round (management endpoint)
 */
export const getRound = async (roundId: string): Promise<Round | null> => {
  const response = await apiClient.get(`/rounds/${roundId}`);
  const parsed = getRoundResponseSchema.parse(response.data);
  return parsed.data ?? parsed.round ?? null;
};

/**
 * Update round (management endpoint)
 */
export const updateRound = async (
  roundId: string,
  data: UpdateRoundRequest
): Promise<Round | null> => {
  const validatedData = updateRoundRequestSchema.parse(data);
  const response = await apiClient.put(`/rounds/${roundId}`, validatedData);
  const parsed = updateRoundResponseSchema.parse(response.data);
  return parsed.data ?? null;
};

/**
 * Add round participants (management endpoint)
 */
export const addRoundParticipants = async (
  roundId: string,
  data: AddRoundParticipantsRequest
): Promise<RoundParticipant[]> => {
  const validatedData = addRoundParticipantsRequestSchema.parse(data);
  const response = await apiClient.post(
    `/rounds/${roundId}/participants`,
    validatedData
  );
  const parsed = addRoundParticipantsResponseSchema.parse(response.data);
  return parsed.participants ?? parsed.data ?? [];
};

/**
 * Get round participants (management endpoint)
 */
export const getRoundParticipants = async (
  roundId: string
): Promise<RoundParticipant[]> => {
  const response = await apiClient.get(`/rounds/${roundId}/participants`);
  const parsed = getRoundParticipantsResponseSchema.parse(response.data);
  return parsed.participants ?? parsed.data ?? [];
};

/**
 * Remove round participant (management endpoint)
 */
export const removeRoundParticipant = async (
  roundId: string,
  participantId: string,
  accountId?: string | null
): Promise<RemoveRoundParticipantResponse> => {
  const candidateIds = [participantId, accountId].filter(
    (value): value is string => Boolean(value && value.trim().length > 0),
  );

  if (!candidateIds.length) {
    throw new Error("Participant id is required");
  }

  let lastError: unknown;

  for (const candidateId of candidateIds) {
    try {
      const response = await apiClient.delete<RemoveRoundParticipantResponse>(
        `/rounds/${roundId}/participants/${candidateId}`
      );
      return removeRoundParticipantResponseSchema.parse(response.data);
    } catch (error) {
      lastError = error;
      if (!isAxiosError(error) || error.response?.status !== 404) {
        throw error;
      }
    }
  }

  throw lastError ?? new Error("Unable to remove participant");
};

/**
 * Get all scores for a round (management endpoint)
 */
export const getRoundScores = async (roundId: string): Promise<RoundScore[]> => {
  const response = await apiClient.get(`/rounds/${roundId}/scores`);
  const parsedScores = getRoundScoresResponseSchema.safeParse(response.data);
  if (parsedScores.success) {
    return parsedScores.data.scores ?? parsedScores.data.data ?? [];
  }

  // Some environments return the full round payload (including participants[].scores[])
  // wrapped in { status_code, message, data }.
  const parsedRound = getRoundResponseSchema.safeParse(response.data);
  if (parsedRound.success) {
    const round = parsedRound.data.data ?? parsedRound.data.round ?? null;
    if (!round) return [];
    return (round.participants ?? []).flatMap(
      (participant) => participant.scores ?? [],
    );
  }

  return getRoundScoresResponseSchema.parse(response.data).scores ?? [];
};

/**
 * Get replayable score events for a round.
 */
export const getRoundScoreEvents = async (
  roundId: string,
  params?: GetRoundScoreEventsParams
): Promise<RoundScoreEvent[]> => {
  const validatedParams = params ? getRoundScoreEventsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();

  const sinceSeq = validatedParams.since_seq ?? validatedParams.sinceSeq;
  if (sinceSeq !== undefined) {
    queryParams.set('since_seq', String(sinceSeq));
  }
  if (validatedParams.limit !== undefined) {
    queryParams.set('limit', String(validatedParams.limit));
  }

  const response = await apiClient.get<GetRoundScoreEventsResponse>(
    `/rounds/${roundId}/score-events/${queryParams.toString() ? `?${queryParams.toString()}` : ''}`
  );
  const parsed = getRoundScoreEventsResponseSchema.parse(response.data);
  return parsed.scoreEvents ?? parsed.score_events ?? parsed.events ?? parsed.data ?? [];
};

/**
 * Get round scorecard (management endpoint)
 */
export const getRoundScorecard = async (roundId: string): Promise<RoundScorecard | null> => {
  const response = await apiClient.get(`/rounds/${roundId}/scorecard`);
  const parsed = getRoundScorecardResponseSchema.parse(response.data);
  return parsed.scorecard ?? parsed.data ?? null;
};

/**
 * Get participant score for a round (management endpoint)
 */
export const getParticipantRoundScore = async (
  roundId: string,
  accountId: string
): Promise<RoundScore[]> => {
  const response = await apiClient.get(`/rounds/${roundId}/scores/${accountId}`);
  const parsed = getRoundScoresResponseSchema.parse(response.data);
  return parsed.scores ?? parsed.data ?? [];
};

/**
 * Add or update round scores (management endpoint)
 */
export const addRoundScores = async (
  roundId: string,
  data: AddRoundScoresRequest
): Promise<RoundScore[]> => {
  const validatedData = addRoundScoresRequestSchema.parse(data);
  const response = await apiClient.post(`/rounds/${roundId}/scores`, validatedData);
  const parsed = addRoundScoresResponseSchema.parse(response.data);
  return parsed.scores ?? parsed.data ?? [];
};

/**
 * Complete round (management endpoint)
 */
export const completeRound = async (roundId: string): Promise<CompleteRoundResponse> => {
  const response = await apiClient.post<CompleteRoundResponse>(`/rounds/${roundId}/complete`, {});
  return completeRoundResponseSchema.parse(response.data);
};

/**
 * Invite a guest to a round.
 */
export const inviteRoundGuest = async (
  roundId: string,
  data: InviteRoundGuestRequest
): Promise<RoundInvitationResponse> => {
  const validatedData = inviteRoundGuestRequestSchema.parse(data);
  const response = await apiClient.post<RoundInvitationResponse>(
    `/rounds/${roundId}/invite-guest/`,
    validatedData
  );
  return roundInvitationResponseSchema.parse(response.data);
};

/**
 * Get round invitations for the current account/admin view.
 */
export const getRoundInvitations = async (): Promise<RoundInvitation[]> => {
  const response = await apiClient.get<GetRoundInvitationsResponse>('/rounds/invitations');
  const parsed = getRoundInvitationsResponseSchema.parse(response.data);
  return parsed.invitations ?? parsed.data ?? [];
};

/**
 * Accept a round invitation.
 */
export const acceptRoundInvitation = async (
  roundId: string
): Promise<RoundInvitationActionResponse> => {
  const response = await apiClient.post<RoundInvitationActionResponse>(`/rounds/${roundId}/accept`, {});
  return roundInvitationActionResponseSchema.parse(response.data);
};

/**
 * Decline a round invitation.
 */
export const declineRoundInvitation = async (
  roundId: string
): Promise<RoundInvitationActionResponse> => {
  const response = await apiClient.post<RoundInvitationActionResponse>(`/rounds/${roundId}/decline`, {});
  return roundInvitationActionResponseSchema.parse(response.data);
};

/**
 * Get guest payment information for a round.
 */
export const getRoundGuestPayment = async (
  roundId: string
): Promise<RoundGuestPaymentResponse> => {
  const response = await apiClient.get<RoundGuestPaymentResponse>(`/rounds/${roundId}/guest-payment`);
  return roundGuestPaymentResponseSchema.parse(response.data);
};

/**
 * Get starter participants for a round (starter desk endpoint)
 */
export const getStarterParticipants = async (
  roundId: string,
  params?: GetStarterParticipantsParams,
): Promise<GetStarterParticipantsResponse> => {
  const validatedParams = params ? getStarterParticipantsParamsSchema.parse(params) : {};
  const queryParams = new URLSearchParams();

  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      queryParams.append(key, String(value));
    }
  });

  const queryStr = queryParams.toString();
  const url = `/rounds/${roundId}/starter/participants${queryStr ? `?${queryStr}` : ''}`;
  const response = await apiClient.get<GetStarterParticipantsResponse>(url);
  return getStarterParticipantsResponseSchema.parse(response.data);
};

/**
 * Validate a starter participant for a round (starter desk endpoint)
 */
export const validateStarterParticipant = async (
  roundId: string,
  accountId: string,
  data: ValidateStarterParticipantRequest,
): Promise<ValidateStarterParticipantResponse> => {
  const validatedData = validateStarterParticipantRequestSchema.parse(data);
  const response = await apiClient.post<ValidateStarterParticipantResponse>(
    `/rounds/${roundId}/starter/participants/${accountId}/validate`,
    validatedData,
  );
  return validateStarterParticipantResponseSchema.parse(response.data);
};
