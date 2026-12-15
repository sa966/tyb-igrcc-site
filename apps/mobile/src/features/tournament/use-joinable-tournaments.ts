import { useCallback, useState } from "react";
import { useFocusEffect } from "expo-router";
import type { JoinableTournament } from "@tyb/schema";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";

export interface UseJoinableTournamentsResult {
  /** Tournaments open for entry that this account has not already joined. */
  joinable: JoinableTournament[];
  loading: boolean;
  error: string | null;
  /** Tournament currently being joined, by id, so its button can show a spinner. */
  joiningId: string | null;
  /** Ids whose join attempt failed, mapped to the message to show. */
  joinErrors: Record<string, string>;
  join: (tournamentId: string) => Promise<void>;
  reload: () => void;
}

/**
 * Tournaments the account may enter, for the "Join tournament" list on the home
 * screen.
 *
 * The backend resolves membership eligibility, so a non-member is never offered
 * a members-only tournament and the join cannot bounce off a server-side 403.
 * The endpoint already drops full tournaments and flags ones we have joined, so
 * no extra filtering happens here beyond that flag.
 */
export function useJoinableTournaments(enabled = true): UseJoinableTournamentsResult {
  const [all, setAll] = useState<JoinableTournament[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [joiningId, setJoiningId] = useState<string | null>(null);
  const [joinErrors, setJoinErrors] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    if (!enabled) return;
    setPending(true);
    try {
      const rows = (await client().getJoinableTournaments()) ?? [];
      setAll(rows);
      setError(null);
    } catch (e) {
      setError(
        serverErrorMessage(e) ?? (e instanceof Error ? e.message : "Failed to load tournaments you can join"),
      );
    } finally {
      setPending(false);
    }
  }, [enabled]);

  // Re-read on every focus: registering from the tournaments screens changes this list.
  useFocusEffect(
    useCallback(() => {
      // Async wrapper keeps the state writes inside a promise continuation rather
      // than in the effect body itself.
      void (async () => {
        await load();
      })();
    }, [load]),
  );

  const join = useCallback(async (tournamentId: string) => {
    setJoiningId(tournamentId);
    // Clear any stale failure for this row so a retry does not show the old text.
    setJoinErrors((prev) => {
      if (!(tournamentId in prev)) return prev;
      const next = { ...prev };
      delete next[tournamentId];
      return next;
    });
    try {
      await client().joinTournament(tournamentId, "player");
      // Re-read rather than guessing: a successful join may be pending approval
      // rather than confirmed, and only the server knows which.
      await load();
    } catch (e) {
      setJoinErrors((prev) => ({
        ...prev,
        [tournamentId]:
          serverErrorMessage(e) ?? (e instanceof Error ? e.message : "Could not join this tournament"),
      }));
    } finally {
      setJoiningId(null);
    }
  }, [load]);

  const joinable = all.filter((t) => !t.already_registered);

  return {
    joinable,
    loading: enabled && pending,
    error,
    joiningId,
    joinErrors,
    join,
    reload: () => void load(),
  };
}