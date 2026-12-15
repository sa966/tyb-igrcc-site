import { useEffect } from "react";
import { appConfig } from "@tyb/config";
import { createScoreSocket } from "../../lib/ws";
import { mergeBackendRoundIntoActive, setActiveRound, useActiveRound } from "./store";

/**
 * Live score sync for the player's own scoring screen.
 *
 * The backend broadcasts the full round payload on `round:<id>:scores`
 * after every score write (player, teammate, marshal, watch). This hook
 * subscribes the active round to that channel and merges remote strokes
 * into the round store, so the live-scoring screen reflects scores entered
 * on other devices within about a second — no manual refresh needed.
 *
 * Deliberately separate from the watch relay's socket: the player screen
 * must stay live even on devices with no watch bridge, and must not depend
 * on the watch lifecycle (boot/foreground) to open its connection. The
 * merge itself skips the hole currently being edited (see
 * `mergeBackendRoundIntoActive`), so an in-progress stepper entry is never
 * clobbered by a remote update.
 */
export function useRoundRealtime(): void {
  const round = useActiveRound();

  useEffect(() => {
    if (!round) return;
    let cancelled = false;
    let socket: ReturnType<typeof createScoreSocket> | null = null;

    void (async () => {
      if (cancelled) return;
      // The socket reads a fresh access token on every (re)connect and
      // refreshes it when the server rejects it (close code 1008).
      socket = createScoreSocket({
        url: appConfig.wsUrl,
        onEvent: (event) => {
          if (event.type !== "round_scores_update") return;
          const merged = mergeBackendRoundIntoActive((event.round as Record<string, unknown>) ?? {});
          if (merged) setActiveRound(merged);
        },
      });
      socket.open();
      socket.subscribe(`round:${round.id}:scores`);
    })();

    return () => {
      cancelled = true;
      socket?.close();
    };
    // Re-subscribe only when the active round changes — score merges emit
    // through the store but must not tear down and reopen the socket.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [round?.id]);
}