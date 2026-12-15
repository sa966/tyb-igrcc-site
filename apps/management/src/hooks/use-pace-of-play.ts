import { useEffect, useMemo, useRef, useState } from "react";
import { useQueries, useQueryClient } from "@tanstack/react-query";

import { getRound } from "@/api/agents/rounds";
import { roundSchema, type Round } from "@/api/schemas/rounds.schema";
import { RealtimeSocket, type ConnectionStatus } from "@/lib/ws";

// Must match the query key use-rounds.ts's useRound() uses -- writing live
// websocket updates into that exact cache entry means any other component
// rendering useRound(id) for the same round picks up live data too, with no
// separate state to keep in sync.
const MANAGEMENT_ROUNDS_KEY = ["management", "rounds"] as const;

const roundDetailKey = (roundId: string) => [...MANAGEMENT_ROUNDS_KEY, "detail", roundId];

export type PaceOfPlayRound = {
  round: Round;
  lastScoreAt: number | null;
  lastLiveEventAt: number | null;
};

const latestScoreTimestamp = (round: Round): number | null => {
  let latest: number | null = null;
  for (const participant of round.participants ?? []) {
    for (const score of participant.scores ?? []) {
      const raw = score.updatedAt ?? score.createdAt;
      if (!raw) continue;
      const ts = new Date(raw).getTime();
      if (Number.isFinite(ts) && (latest === null || ts > latest)) {
        latest = ts;
      }
    }
  }
  return latest;
};

/**
 * Live pace-of-play data for a set of active rounds: seeds each round from
 * the existing useRound() REST fetch, then subscribes to the same
 * `round:{id}:scores` websocket channel mobile score submissions already
 * broadcast to (src/modules/round/service.py add_scores/delete_score), and
 * merges each full-snapshot broadcast straight into the shared React Query
 * cache so it stays one source of truth.
 */
export function usePaceOfPlay(activeRoundIds: string[]) {
  const queryClient = useQueryClient();
  const ids = useMemo(
    () => Array.from(new Set(activeRoundIds)).sort(),
    [activeRoundIds],
  );
  const idsKey = ids.join(",");

  const roundQueries = useQueries({
    queries: ids.map((id) => ({
      queryKey: roundDetailKey(id),
      queryFn: () => getRound(id),
      staleTime: 30_000,
    })),
  });

  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("idle");
  const [liveEventsByRoundId, setLiveEventsByRoundId] = useState<Record<string, number>>({});
  const socketRef = useRef<RealtimeSocket | null>(null);
  const subscribedRef = useRef<Set<string>>(new Set());

  // Subscribe/unsubscribe as the active-round set changes; the socket itself
  // is opened once (lazily, on first need) and torn down only on unmount.
  useEffect(() => {
    if (ids.length === 0) {
      return;
    }

    if (!socketRef.current) {
      const socket = new RealtimeSocket();
      socketRef.current = socket;
      socket.onStatusChange(setConnectionStatus);
      socket.onMessage((message) => {
        if (message.type !== "round_scores_update") return;
        const roundId = String(message.roundId ?? "");
        if (!roundId) return;
        const parsed = roundSchema.safeParse(message.round);
        if (!parsed.success) return;
        queryClient.setQueryData(roundDetailKey(roundId), parsed.data);
        setLiveEventsByRoundId((prev) => ({ ...prev, [roundId]: Date.now() }));
      });
      socket.connect();
    }

    const socket = socketRef.current;
    const desired = new Set(ids);
    for (const id of desired) {
      if (!subscribedRef.current.has(id)) {
        socket.subscribe(`round:${id}:scores`);
        subscribedRef.current.add(id);
      }
    }
    for (const id of Array.from(subscribedRef.current)) {
      if (!desired.has(id)) {
        socket.unsubscribe(`round:${id}:scores`);
        subscribedRef.current.delete(id);
      }
    }
    // idsKey captures the same info as `ids` in a stable primitive for deps.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idsKey, queryClient]);

  useEffect(() => {
    return () => {
      socketRef.current?.close();
      socketRef.current = null;
      subscribedRef.current = new Set();
    };
  }, []);

  const roundsById = new Map<string, PaceOfPlayRound>();
  roundQueries.forEach((query, index) => {
    const id = ids[index];
    if (!id || !query.data) return;
    roundsById.set(id, {
      round: query.data,
      lastScoreAt: latestScoreTimestamp(query.data),
      lastLiveEventAt: liveEventsByRoundId[id] ?? null,
    });
  });

  return {
    roundsById,
    connectionStatus,
    isLoading: roundQueries.some((q) => q.isLoading),
  };
}
