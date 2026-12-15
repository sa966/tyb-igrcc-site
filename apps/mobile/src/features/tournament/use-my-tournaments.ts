import type { MyTournamentRegistration } from "@tyb/schema";
import { qk, useMyRegistrations, useRefetchStaleOnFocus } from "../../lib/queries";
import { serverErrorMessage } from "../../lib/errors";

export interface UseMyTournamentsResult {
  /** Every tournament the account is registered in, upcoming first. */
  all: MyTournamentRegistration[];
  /** Registrations that are upcoming or in progress — what the card renders. */
  active: MyTournamentRegistration[];
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/** Registrations in a terminal state never belong on the home card. */
const CLOSED = new Set(["cancelled"]);

/** A tournament whose last round is in the past is finished; anything else with
 *  a start date in the future (or no dates at all) is still live for our
 *  purposes. */
function isUpcomingOrInPlay(r: MyTournamentRegistration): boolean {
  if (CLOSED.has((r.registration_status ?? "").toLowerCase())) return false;
  const status = (r.tournament_status ?? "").toLowerCase();
  if (status === "completed" || status === "cancelled") return false;
  const end = r.end_date ? Date.parse(r.end_date) : NaN;
  if (Number.isFinite(end)) return end >= Date.now() - 24 * 60 * 60 * 1000;
  const start = r.start_date ? Date.parse(r.start_date) : NaN;
  if (Number.isFinite(start)) return start >= Date.now() - 24 * 60 * 60 * 1000;
  return true;
}

/**
 * Tournaments the signed-in account belongs to, used to tell a player where and
 * when they are playing and who is marshalling.
 *
 * Backed by `GET /tournaments/my-registrations/`, which now carries venue,
 * rounds and marshal display names so the home card needs no extra round trip.
 */
export function useMyTournaments(enabled = true): UseMyTournamentsResult {
  const query = useMyRegistrations(undefined, enabled);
  useRefetchStaleOnFocus(qk.myRegistrations());
  const all = query.data ?? [];
  const error = query.isError && !query.data
    ? serverErrorMessage(query.error) ?? (query.error instanceof Error ? query.error.message : "Failed to load your tournaments")
    : null;
  const active = all
    .filter(isUpcomingOrInPlay)
    .sort((a, b) => {
      const at = Date.parse(a.start_date ?? "") || 0;
      const bt = Date.parse(b.start_date ?? "") || 0;
      // Soonest first, undated last.
      if (at && bt) return at - bt;
      if (at) return -1;
      if (bt) return 1;
      return 0;
    });

  return {
    all,
    active,
    // Only a first load with nothing cached counts as loading; refreshes are silent.
    loading: enabled && query.isPending,
    error,
    reload: () => void query.refetch(),
  };
}