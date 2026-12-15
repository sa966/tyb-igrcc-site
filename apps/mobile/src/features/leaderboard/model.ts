import { semantic } from "@tyb/tokens";

/**
 * Leaderboard data model shared by the casual-round scoreboard and the
 * tournament/event leaderboard, so both render with the same row and
 * scorecard components.
 *
 * Score colour convention (classic tour-board style, used everywhere):
 *   under par → red, even and over par → dark ink.
 * Hole marks on the scorecard: eagle or better = double circle, birdie =
 * circle, par = plain, bogey = square, double bogey or worse = double square.
 */

export interface HoleCell {
  hole_number: number;
  par: number | null;
  strokes: number | null;
  /** Stableford points on the hole (stableford boards only). */
  points?: number | null;
}

export interface LeaderRow {
  id: string;
  name: string;
  /** Second line: TYBID / handicap / tee etc. */
  sub?: string;
  avatarUrl?: string;
  position: number | null;
  positionLabel: string;
  /** Current round relative to par; null before teeing off. */
  today: number | null;
  /** "F" when finished, holes played, or "–" when not started. */
  thru: string;
  /** Total relative to par; null with no card posted. */
  total: number | null;
  strokes: number | null;
  holes: HoleCell[];
  isMe: boolean;
  isCut?: boolean;
  /** Stableford points total (stableford boards only); null with no card. */
  points?: number | null;
}

export type ScoreMode = "gross" | "net";

/** What the board ranks on: score to par (stroke play, lowest first) or
 *  Stableford points (highest first). Drives the columns shown. */
export type ScoringFormat = "stroke" | "stableford";

export function pointsLabel(n: number | null | undefined): string {
  return n == null ? "–" : String(n);
}

export function toParLabel(n: number | null | undefined): string {
  if (n == null) return "–";
  if (n === 0) return "E";
  return n > 0 ? `+${n}` : `${n}`;
}

export function toParColor(n: number | null | undefined): string {
  if (n == null) return semantic.colors.textMuted;
  return n < 0 ? semantic.colors.danger : semantic.colors.text;
}

export type HoleMark = "eagle" | "birdie" | "par" | "bogey" | "double" | "none";

export function holeMark(strokes: number | null, par: number | null): HoleMark {
  if (strokes == null || strokes <= 0 || par == null || par <= 0) return "none";
  const d = strokes - par;
  if (d <= -2) return "eagle";
  if (d === -1) return "birdie";
  if (d === 0) return "par";
  if (d === 1) return "bogey";
  return "double";
}

/** Tie-aware positions ("1", "T2", "T2", "4") for rows sorted best-first by
 *  `total`; rows without a score get no position. */
export function assignPositions<T extends { total: number | null; position: number | null; positionLabel: string }>(
  rows: T[],
): T[] {
  const scored = rows.filter((r) => r.total != null);
  const counts = new Map<number, number>();
  scored.forEach((r) => counts.set(r.total as number, (counts.get(r.total as number) ?? 0) + 1));
  let rank = 0;
  let prev: number | null = null;
  scored.forEach((r, i) => {
    if (r.total !== prev) {
      rank = i + 1;
      prev = r.total;
    }
    r.position = rank;
    r.positionLabel = (counts.get(r.total as number) ?? 0) > 1 ? `T${rank}` : String(rank);
  });
  rows.filter((r) => r.total == null).forEach((r) => {
    r.position = null;
    r.positionLabel = "–";
  });
  return rows;
}

/** Best first: scored before unscored, lower to-par, more holes played. */
export function sortRows(rows: LeaderRow[]): LeaderRow[] {
  const thruNum = (t: string) => (t === "F" ? 99 : Number(t) || 0);
  return [...rows].sort((a, b) => {
    if ((a.total == null) !== (b.total == null)) return a.total == null ? 1 : -1;
    if (a.total != null && b.total != null && a.total !== b.total) return a.total - b.total;
    return thruNum(b.thru) - thruNum(a.thru) || a.name.localeCompare(b.name);
  });
}

/** Stableford: tie-aware positions for rows sorted most points first; rows
 *  without a card get no position. */
export function rankByPoints(rows: LeaderRow[]): LeaderRow[] {
  const thruNum = (t: string) => (t === "F" ? 99 : Number(t) || 0);
  const sorted = [...rows].sort((a, b) => {
    if ((a.points == null) !== (b.points == null)) return a.points == null ? 1 : -1;
    if (a.points != null && b.points != null && a.points !== b.points) return b.points - a.points;
    return thruNum(b.thru) - thruNum(a.thru) || a.name.localeCompare(b.name);
  });
  // assignPositions ranks ascending on `total`, so feed it negated points.
  const keyed = sorted.map((r) => ({ row: r, total: r.points == null ? null : -r.points, position: null as number | null, positionLabel: "–" }));
  assignPositions(keyed);
  return keyed.map((k) => ({ ...k.row, position: k.position, positionLabel: k.positionLabel }));
}

export function thruLabel(played: number, holeCount: number, finished = false): string {
  if (played <= 0) return "–";
  if (finished || (holeCount > 0 && played >= holeCount)) return "F";
  return String(played);
}
