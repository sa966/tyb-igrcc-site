import { useCallback, useRef } from "react";
import { useFocusEffect } from "expo-router";
import { useQuery, type QueryKey } from "@tanstack/react-query";
import { client } from "./client";
import { queryClient, STALE_MS } from "./query-client";

/** One place for query keys, so a mutation can invalidate what it changed. */
export const qk = {
  tournaments: ["tournaments", "all"] as const,
  myRegistrations: (roles?: string[]) => ["tournaments", "mine", roles?.join(",") ?? "all"] as const,
  tournamentRounds: (tournamentId: string) => ["tournaments", "rounds", tournamentId] as const,
  myRounds: ["rounds", "mine"] as const,
};

/** Every tournament (shared by the tournaments list, the live ticker, the home card). */
export function useAllTournaments(enabled = true) {
  return useQuery({ queryKey: qk.tournaments, queryFn: () => client().getTournaments(), enabled });
}

/** Tournaments the signed-in account is registered in; pass roles to narrow (marshal hub). */
export function useMyRegistrations(roles?: string[], enabled = true) {
  return useQuery({
    queryKey: qk.myRegistrations(roles),
    queryFn: () => client().getMyTournamentRegistrations(roles),
    enabled,
  });
}

/** A tournament's rounds plus its planned round count / holes. */
export function useTournamentRounds(tournamentId: string) {
  return useQuery({
    queryKey: qk.tournamentRounds(tournamentId),
    queryFn: async () => {
      const [rounds, tournament] = await Promise.all([
        client().getTournamentRounds(tournamentId),
        client().getTournament(tournamentId).catch(() => null),
      ]);
      return { rounds: rounds ?? [], tournament };
    },
    enabled: Boolean(tournamentId),
    // Round progress changes while people score: keep this one fresher.
    staleTime: STALE_MS.live,
  });
}

/** The player's own rounds. */
export function useMyRounds() {
  return useQuery({ queryKey: qk.myRounds, queryFn: () => client().getRounds(1, 100) });
}

/**
 * When a screen comes back into view (back from a pushed screen, tab switch),
 * refetch its queries only if they have gone stale. Fresh data stays put, so
 * going back and forth never flashes a spinner or re-downloads a list.
 */
export function useRefetchStaleOnFocus(queryKey: QueryKey) {
  const seen = useRef(false);
  const keyHash = JSON.stringify(queryKey);
  useFocusEffect(
    useCallback(() => {
      if (seen.current) void queryClient.refetchQueries({ queryKey: JSON.parse(keyHash) as QueryKey, stale: true, type: "active" });
      seen.current = true;
    }, [keyHash]),
  );
}
