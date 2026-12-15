import type { TournamentRound } from "@tyb/schema";

/**
 * In-memory selection of the tournament + round a marshal is actively scoring.
 *
 * Mirrors `features/marshal/store.ts` for casual rounds: the authoritative
 * state (tournament, rounds, permitted golfers, existing scores) always comes
 * from the backend. This only carries the user's navigation choice between the
 * tournaments list → rounds → scoring screens so the scoring screen can render
 * immediately without a round-picker.
 */
export interface MarshalTournamentSelection {
  tournamentId: string;
  tournamentName: string;
  /** `TournamentRound.id`; score entry posts against `round_id`. */
  round: TournamentRound;
}

let active: MarshalTournamentSelection | null = null;

export function setMarshalTournament(
  selection: MarshalTournamentSelection | null,
) {
  active = selection;
}

export function getMarshalTournament(): MarshalTournamentSelection | null {
  return active;
}

export function clearMarshalTournament() {
  active = null;
}