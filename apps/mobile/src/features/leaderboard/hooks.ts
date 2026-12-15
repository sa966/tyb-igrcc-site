import { useEffect, useRef, useState } from "react";
import type { LeaderRow } from "./model";

/**
 * Places moved since the previous data refresh, keyed by row id (positive =
 * moved up). Arrows linger for `holdMs` then clear, so they read as "just
 * changed" rather than a permanent state.
 */
export function useMovement(rows: LeaderRow[], key: string, holdMs = 8000): Record<string, number> {
  const prev = useRef<{ key: string; positions: Map<string, number> } | null>(null);
  const [moves, setMoves] = useState<Record<string, number>>({});
  // Keyed on the positions themselves, not the array identity, so a
  // re-render with the same standings doesn't restart (and cancel) the
  // show/hide timers below.
  const signature = rows.map((r) => `${r.id}:${r.position ?? ""}`).join("|");

  useEffect(() => {
    const positions = new Map<string, number>();
    for (const part of signature ? signature.split("|") : []) {
      const [id, pos] = part.split(":");
      if (pos) positions.set(id, Number(pos));
    }
    const before = prev.current;
    prev.current = { key, positions };
    // Switching view (round / mode) isn't "movement".
    if (!before || before.key !== key) return;
    const next: Record<string, number> = {};
    positions.forEach((pos, id) => {
      const old = before.positions.get(id);
      if (old != null && old !== pos) next[id] = old - pos;
    });
    if (Object.keys(next).length === 0) return;
    const show = setTimeout(() => setMoves(next), 0);
    const hide = setTimeout(() => setMoves({}), holdMs);
    return () => {
      clearTimeout(show);
      clearTimeout(hide);
    };
  }, [signature, key, holdMs]);

  return moves;
}

/** "Updated just now" / "Updated 12s ago" / "Updated 3m ago", ticking. */
export function useUpdatedAgo(updatedAt: number | null): string {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (updatedAt == null) return;
    const t = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(t);
  }, [updatedAt]);
  if (updatedAt == null) return "";
  const s = Math.max(0, Math.round((now - updatedAt) / 1000));
  if (s < 5) return "Updated just now";
  if (s < 60) return `Updated ${s}s ago`;
  const m = Math.round(s / 60);
  if (m < 60) return `Updated ${m}m ago`;
  return `Updated ${Math.round(m / 60)}h ago`;
}
