import { useQuery } from "@tanstack/react-query"

import { getRoundStandings, type RoundStandings } from "@/api/agents/dashboard"

type UseRoundStandingsOptions = {
  roundId: string | null
  enabled?: boolean
}

export function useRoundStandings({ roundId, enabled = false }: UseRoundStandingsOptions) {
  return useQuery<RoundStandings>({
    queryKey: ["round", "standings", roundId],
    enabled: enabled && Boolean(roundId),
    queryFn: async () => {
      if (!roundId) {
        throw new Error("Round id is required to fetch standings")
      }
      return getRoundStandings(roundId)
    },
    staleTime: 30_000,
  })
}

