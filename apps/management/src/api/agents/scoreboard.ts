import { publicApiClient } from "../client";
import {
  tournamentScoreboardEnvelopeSchema,
  publicScoreboardListEnvelopeSchema,
  type TournamentScoreboardEnvelope,
  type PublicScoreboardListEnvelope,
} from "../schemas/scoreboard.schema";

export const getPublicTournamentScoreboard = async (
  tournamentId: string,
): Promise<TournamentScoreboardEnvelope> => {
  const response = await publicApiClient.get(`/tournaments/${tournamentId}/scoreboard/`);
  try {
    return tournamentScoreboardEnvelopeSchema.parse(response.data);
  } catch (error) {
    // Keep public scoreboard resilient to schema drift: render best-effort instead of failing closed.
    console.error("[Scoreboard] Failed to parse scoreboard payload", error);
    const payload = response.data as unknown as { status_code?: number; message?: string; data?: unknown };
    return {
      status_code: payload?.status_code ?? response.status,
      message: payload?.message ?? "OK",
      data: (payload?.data ?? response.data) as unknown,
    } as TournamentScoreboardEnvelope;
  }
};

export const listPublicScoreboardsAll = async (): Promise<PublicScoreboardListEnvelope> => {
  const response = await publicApiClient.get("/tournaments/scoreboards/all/");
  return publicScoreboardListEnvelopeSchema.parse(response.data);
};

export type PlayerScorecardHole = {
  hole_number: number;
  par?: number | null;
  stroke_index?: number | null;
  strokes?: number | null;
  strokes_received?: number;
  net?: number | null;
  recorded_at?: string | null;
  marshal?: string | null;
  status: "scored" | "pending";
  awaiting?: string[];
};
export type PlayerScorecardRound = {
  round_number: number;
  round_id: string;
  is_complete?: boolean;
  starting_hole: number;
  hole_total: number;
  holes: PlayerScorecardHole[];
  holes_played: number;
  pending_holes?: number[];
  next_hole?: number | null;
  any_marshal?: string[];
  gross_total?: number | null;
  net_total?: number | null;
  par_played?: number | null;
};
export type PlayerScorecard = {
  player: { account_id: string; display_name: string; handicap_index?: number | null; day_handicap?: number | null; has_handicap: boolean };
  rounds: PlayerScorecardRound[];
};

/** A player's hole-by-hole sheet (strokes, time, marshal, pending holes) for the scoreboard dialog. */
export const getPublicPlayerScorecard = async (tournamentId: string, accountId: string): Promise<PlayerScorecard> => {
  const response = await publicApiClient.get(`/tournaments/${tournamentId}/scoreboard/players/${accountId}/`);
  return response.data?.data as PlayerScorecard;
};
