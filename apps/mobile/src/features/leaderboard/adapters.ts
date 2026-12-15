import type { RoundWithScores, Scoreboard, ScoreboardEntry, ScoreboardRound } from "@tyb/schema";
import { playerLabel, playerSubLabel } from "../tournament/use-standings";
import {
  assignPositions,
  rankByPoints,
  sortRows,
  thruLabel,
  type HoleCell,
  type LeaderRow,
  type ScoreMode,
  type ScoringFormat,
} from "./model";

/** The round's scoring format as the leaderboard should present it. */
export function roundScoringFormat(board: RoundWithScores | null | undefined): ScoringFormat {
  return board?.scoring_format === "stableford" ? "stableford" : "stroke";
}

/* ------------------------------------------------------------------ */
/* Casual round (GET /rounds/{id}/scores/)                             */
/* ------------------------------------------------------------------ */

export function rowsFromRound(board: RoundWithScores, meId: string | undefined, mode: ScoreMode): LeaderRow[] {
  const holeCount = board.hole_count || board.scorecard?.holes?.length || 18;
  const pars = new Map<number, number>();
  for (const h of board.scorecard?.holes ?? []) {
    if (h.par != null) pars.set(h.hole_number, h.par);
  }
  const stableford = roundScoringFormat(board) === "stableford";
  const participants = board.participants ?? [];
  const rows = participants.map<LeaderRow>((p) => {
    const scores = (p.scores ?? []).filter((s) => (s.strokes ?? 0) > 0);
    let strokes = 0;
    let net = 0;
    let parPlayed = 0;
    let points = 0;
    const byHole = new Map<number, number>();
    const pointsByHole = new Map<number, number | null>();
    for (const s of scores) {
      const par = s.par ?? pars.get(s.hole_number) ?? null;
      strokes += s.strokes;
      net += s.net ?? s.strokes;
      parPlayed += par ?? 0;
      byHole.set(s.hole_number, s.strokes);
      pointsByHole.set(s.hole_number, s.stableford_points ?? null);
      points += s.stableford_points ?? 0;
    }
    const played = scores.length;
    const total = played > 0 ? (mode === "net" ? net : strokes) - parPlayed : null;
    const holes: HoleCell[] = Array.from({ length: holeCount }, (_, i) => {
      const n = (board.scorecard?.holes?.[i]?.hole_number as number | undefined) ?? i + 1;
      return {
        hole_number: n,
        par: pars.get(n) ?? null,
        strokes: byHole.get(n) ?? null,
        ...(stableford ? { points: pointsByHole.get(n) ?? null } : {}),
      };
    });
    const subBits = [
      p.playing_hcp != null ? `HCP ${p.playing_hcp}` : p.handicap != null ? `Index ${p.handicap.toFixed(1)}` : "",
      p.tee_box_name ? `${p.tee_box_name} tees` : "",
    ].filter(Boolean);
    return {
      id: p.account_id,
      name: p.name || [p.first_name, p.last_name].filter(Boolean).join(" ") || "Player",
      sub: subBits.join(" · ") || undefined,
      avatarUrl: p.profile_image_url ?? p.avatar_url,
      position: null,
      positionLabel: "–",
      today: total,
      thru: thruLabel(played, holeCount, Boolean(board.is_complete) || p.status === "completed"),
      total,
      strokes: played > 0 ? (mode === "net" ? net : strokes) : null,
      holes,
      isMe: Boolean(meId) && p.account_id === meId,
      ...(stableford ? { points: played > 0 ? (p.stableford_total ?? points) : null } : {}),
    };
  });
  // Stableford: the backend ranks on points (most first, countback on
  // points) -- use its order and labels; re-rank locally only if absent.
  // The gross/net view toggle doesn't apply to a points board.
  const apiLabelled = participants.some((p) => p.position_label != null || p.position_display != null);
  if (stableford) {
    if (!apiLabelled) return rankByPoints(rows);
    rows.forEach((r, i) => {
      const p = participants[i];
      const label = p.position_label ?? p.position_display;
      r.position = p.position ?? null;
      r.positionLabel = !label || label === "-" ? "–" : label;
    });
    return rows;
  }
  // The backend ranks the board in the round's own scoring mode, with ties
  // split on countback once both players have finished ("T3" while either
  // is still out) and WD / DNF listed last -- use its order and labels as
  // is. Only the other mode's view is re-ranked here.
  const apiMode: ScoreMode = board.scoring_mode === "net" ? "net" : "gross";
  const apiRanked = participants.some((p) => p.position_label != null || p.position_display != null);
  if (mode === apiMode && apiRanked) {
    rows.forEach((r, i) => {
      const p = participants[i];
      const label = p.position_label ?? p.position_display;
      r.position = p.position ?? null;
      r.positionLabel = !label || label === "-" ? "–" : label;
    });
    return rows;
  }
  return assignPositions(sortRows(rows));
}

/* ------------------------------------------------------------------ */
/* Tournament / event (GET /tournaments/{id}/scoreboard/)              */
/* ------------------------------------------------------------------ */

function splitOf(e: ScoreboardEntry, round: number) {
  return (e.round_splits?.[`r${round}`] ?? null) as
    | { strokes?: number | null; to_par?: number | null; thru?: string | number | null; is_complete?: boolean }
    | null;
}

function normThru(t: string | number | null | undefined): string {
  if (t == null || t === "" || t === "-" || t === 0 || t === "0") return "–";
  return String(t);
}

export interface EventRowsOptions {
  board: Scoreboard;
  entries: ScoreboardEntry[];
  /** null = overall; n = that round only. */
  roundNumber: number | null;
  mode: ScoreMode;
  meId?: string;
  cutIds?: Set<string> | null;
}

export function rowsFromScoreboard({ board, entries, roundNumber, mode, meId, cutIds }: EventRowsOptions): LeaderRow[] {
  const boardMode: ScoreMode = (entries[0]?.scoring_mode as ScoreMode) === "net" ? "net" : "gross";
  const rounds: ScoreboardRound[] = board.rounds ?? [];
  const holeCountFor = (roundId?: string | null) =>
    rounds.find((r) => r.round_id === roundId)?.hole_count ?? rounds[0]?.hole_count ?? 18;

  const rows = entries.map<LeaderRow>((e) => {
    const todayHoles = e.today_holes ?? [];
    const todayRound = rounds.find((r) => r.round_id === e.today_round_id);
    const showCard = roundNumber == null || todayRound?.round_number === roundNumber;
    const holeCount = holeCountFor(e.today_round_id);
    const byHole = new Map(todayHoles.map((h) => [h.hole_number, h]));
    const holes: HoleCell[] = showCard
      ? Array.from({ length: holeCount }, (_, i) => {
          const h = byHole.get(i + 1);
          return { hole_number: i + 1, par: h?.par ?? null, strokes: h?.strokes ?? null };
        })
      : [];

    // Today (current round) in the selected mode, from the hole card when we
    // have it, so the Gross/Net toggle is honest.
    const todayFromHoles =
      todayHoles.length > 0
        ? todayHoles.reduce((t, h) => t + ((mode === "net" ? h.net ?? h.strokes : h.strokes) - h.par), 0)
        : null;

    const parPlayed = e.par_played ?? null;
    const overall =
      !e.has_score
        ? null
        : mode === boardMode
          ? e.to_par ?? null
          : parPlayed != null
            ? (mode === "net" ? e.total_net_strokes : e.total_gross_strokes) != null
              ? ((mode === "net" ? e.total_net_strokes : e.total_gross_strokes) as number) - parPlayed
              : e.to_par ?? null
            : e.to_par ?? null;

    let today: number | null;
    let thru: string;
    let strokes: number | null;
    if (roundNumber != null) {
      const split = splitOf(e, roundNumber);
      today = split?.strokes ? (mode === boardMode ? split.to_par ?? null : showCard ? todayFromHoles : split.to_par ?? null) : null;
      thru = split?.is_complete ? "F" : normThru(split?.thru);
      strokes = split?.strokes && split.strokes > 0 ? split.strokes : null;
    } else {
      today = e.has_score ? (mode === boardMode ? e.today ?? todayFromHoles : todayFromHoles ?? e.today) : null;
      thru = normThru(e.thru);
      strokes = e.has_score
        ? (mode === "net" ? e.total_net_strokes : e.total_gross_strokes) ?? e.total_strokes ?? null
        : null;
    }

    const total = roundNumber != null ? today : overall;
    return {
      id: e.account_id,
      name: playerLabel(e.player),
      sub: playerSubLabel(e.player) || undefined,
      avatarUrl: typeof e.player === "object" ? (e.player?.profile_image_url ?? undefined) : undefined,
      position: e.position,
      positionLabel: e.position_label || "–",
      today,
      thru,
      total,
      strokes,
      holes,
      isMe: Boolean(meId) && e.account_id === meId,
      isCut: cutIds?.has(e.account_id) ?? false,
    };
  });

  // The backend already ranks the overall board in its own scoring mode;
  // any other view (a single round, or the other mode) is re-ranked here.
  if (roundNumber == null && mode === boardMode) return rows;
  return assignPositions(sortRows(rows));
}
