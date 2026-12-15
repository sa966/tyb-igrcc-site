import { useEffect, useState } from "react";
import type { RoundScoringFormat, RoundWithScores } from "@tyb/schema";
import { client } from "../../lib/client";

/**
 * Stableford for casual rounds. The backend is the source of truth (it
 * returns `stableford_points` per hole and `stableford_total` per player and
 * ranks on them); this mirrors its formula so the live-scoring screen can
 * show points for the stroke being dialled in before it's saved.
 *
 *   strokes received = one per full 18 of playing handicap, plus one on the
 *                      holes whose stroke index <= the remainder (plus
 *                      handicaps give strokes back on the easiest holes)
 *   points           = max(0, 2 + par - (gross - strokes received))
 */

export function isStableford(format: string | null | undefined): boolean {
  return String(format ?? "").toLowerCase() === "stableford";
}

export function strokesReceived(playingHcp: number, strokeIndex: number | null | undefined): number {
  const hcp = Math.trunc(playingHcp || 0);
  const si = Math.trunc(strokeIndex ?? 0);
  let strokes = Math.floor(hcp / 18);
  const remainder = ((hcp % 18) + 18) % 18;
  if (si > 0 && remainder >= si) strokes += 1;
  return strokes;
}

export function stablefordPoints(
  gross: number | null | undefined,
  par: number | null | undefined,
  strokeIndex: number | null | undefined,
  playingHcp: number,
): number | null {
  if (gross == null || gross <= 0 || par == null || par <= 0) return null;
  const net = gross - strokesReceived(playingHcp, strokeIndex);
  return Math.max(0, 2 + par - net);
}

export interface StablefordContext {
  format: RoundScoringFormat;
  /** Stroke index per hole position in the live round (index 0 = hole 1). */
  strokeIndex: (number | null)[];
  /** Resolved playing handicap per account id (0 with handicaps off). */
  playingHcp: Record<string, number>;
}

export function stablefordContextFrom(board: RoundWithScores): StablefordContext {
  // Same slicing as the live round's par list (sliceHolesFor): the
  // scorecard is the whole course, a 9-hole round plays one half of it.
  let indexes = (board.scorecard?.holes ?? []).map((h) => h.stroke_index ?? null);
  if (indexes.length > 9) {
    const half = Math.floor(indexes.length / 2);
    if (board.hole_type === "front_9") indexes = indexes.slice(0, half);
    else if (board.hole_type === "back_9") indexes = indexes.slice(half);
  }
  const playingHcp: Record<string, number> = {};
  for (const p of board.participants ?? []) {
    playingHcp[p.account_id] = Number(p.playing_hcp ?? 0) || 0;
  }
  return {
    format: isStableford(board.scoring_format) ? "stableford" : "stroke",
    strokeIndex: indexes,
    playingHcp,
  };
}

const cache = new Map<string, StablefordContext>();

/**
 * The round's scoring format plus what the points maths needs (stroke
 * indexes, playing handicaps), fetched once per round and cached. `null`
 * until loaded or when offline — callers fall back to the stroke view.
 */
export function useStablefordContext(roundId: string | undefined): StablefordContext | null {
  const [loaded, setLoaded] = useState<{ id: string; ctx: StablefordContext } | null>(null);
  useEffect(() => {
    if (!roundId || cache.has(roundId)) return;
    let cancelled = false;
    client()
      .getRoundWithScores(roundId)
      .then((board) => {
        const next = stablefordContextFrom(board);
        cache.set(roundId, next);
        if (!cancelled) setLoaded({ id: roundId, ctx: next });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [roundId]);
  if (!roundId) return null;
  return cache.get(roundId) ?? (loaded?.id === roundId ? loaded.ctx : null);
}
