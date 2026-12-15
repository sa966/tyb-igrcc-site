import type { Round } from "@tyb/schema";

/**
 * In-memory selection of the round a marshal is actively scoring. The round
 * itself always comes from the backend rounds list; this store only carries
 * the reference across the Find → Rounds → Scoring flow.
 */
let active: Pick<Round, "id" | "name" | "code" | "hole_count" | "is_complete"> | null = null;

export function setMarshalRound(
  r: Pick<Round, "id" | "name" | "code" | "hole_count" | "is_complete"> | null,
) {
  active = r;
}

export function getMarshalRound() {
  return active;
}
