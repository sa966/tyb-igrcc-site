import type { Tournament } from "@tyb/schema";
import { useAllTournaments } from "../../lib/queries";
import { serverErrorMessage } from "../../lib/errors";

export interface UseLiveTournamentsResult {
  /** Tournaments currently in progress, most recently started first. */
  live: Tournament[];
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/**
 * Tournaments currently being played, used to surface the livescore on the
 * dashboard.
 *
 * Kept deliberately cheap: this runs on the home tab, so it only fetches the
 * tournament list (no scoreboard, no socket) and the caller opens the livescore
 * on demand.
 */
export function useLiveTournaments(enabled = true): UseLiveTournamentsResult {
  const query = useAllTournaments(enabled);
  // Backend stores the live status as "in_progress"; "active" is only a
  // legacy input alias. Accept both so live tournaments actually surface.
  const live = (query.data ?? [])
    .filter((t) => t.status === "in_progress" || t.status === "active")
    .sort((a, b) => (Date.parse(b.start_date ?? "") || 0) - (Date.parse(a.start_date ?? "") || 0));
  const error = query.isError && !query.data
    ? serverErrorMessage(query.error) ?? (query.error instanceof Error ? query.error.message : "Failed to load tournaments")
    : null;

  return {
    live,
    loading: enabled && query.isPending,
    error,
    reload: () => void query.refetch(),
  };
}
