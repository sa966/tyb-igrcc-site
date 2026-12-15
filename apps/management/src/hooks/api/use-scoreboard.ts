import { useQuery } from "@tanstack/react-query";

import { getPublicPlayerScorecard, getPublicTournamentScoreboard } from "@/api/agents/scoreboard";
import type { TournamentScoreboardEnvelope } from "@/api/schemas/scoreboard.schema";

const SCOREBOARD_QUERY_BASE = ["public", "scoreboard"] as const;

export const usePublicTournamentScoreboard = (tournamentId?: string) =>
  useQuery({
    queryKey: [...SCOREBOARD_QUERY_BASE, tournamentId],
    queryFn: () => getPublicTournamentScoreboard(tournamentId ?? ""),
    enabled: Boolean(tournamentId),
    select: (response: TournamentScoreboardEnvelope) => {
      // Be defensive: some environments may double-wrap as `{ data: { data: ... } }`.
      const possibleDouble = response as unknown as { data?: { data?: unknown } };
      return (response.data ?? possibleDouble.data?.data ?? null) as unknown;
    },
  });

/** The open player's score sheet; refreshes while the dialog is open so marshals' scores appear live. */
export const usePublicPlayerScorecard = (tournamentId?: string, accountId?: string) =>
  useQuery({
    queryKey: [...SCOREBOARD_QUERY_BASE, tournamentId, 'player', accountId],
    queryFn: () => getPublicPlayerScorecard(tournamentId ?? "", accountId ?? ""),
    enabled: Boolean(tournamentId && accountId),
    refetchInterval: 15_000,
  });
