import { useCallback, useEffect, useMemo, useState } from "react";
import type {
  Scoreboard,
  ScoreboardCutline,
  ScoreboardEntry,
  ScoreboardRound,
  ScoreboardEntryPlayer,
  TournamentRound,
} from "@tyb/schema";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import { createScoreSocket } from "../../lib/ws";
import { hasTournamentStarted, membershipNo } from "../../lib/labels";

/** How often to refetch when the socket is unavailable. */
const FALLBACK_POLL_MS = 30_000;

/** Coalesce bursts of socket updates into a single refetch. */
const SOCKET_DEBOUNCE_MS = 500;

/**
 * The scoreboard nests a player OBJECT under each entry's `player` key rather
 * than sending a pre-formatted name, so it must be resolved to a string before
 * it can be rendered. Mirrors the backend's own fallback order.
 *
 * `player` is typed as an object, but a deployed backend could still send a
 * bare string, so the string case is handled rather than left to crash React.
 */
export function playerLabel(player: ScoreboardEntryPlayer | string | null | undefined): string {
  if (!player) return "Player";
  if (typeof player === "string") return player.trim() || "Player";
  const display = (player.display_name ?? "").trim();
  if (display) return display;
  const joined = `${player.first_name ?? ""} ${player.last_name ?? ""}`.trim();
  if (joined) return joined;
  return (player.username ?? "").trim() || "Player";
}

/** Secondary line under a player's name: Membership ID and playing handicap when known. */
export function playerSubLabel(player: ScoreboardEntryPlayer | string | null | undefined): string {
  if (!player || typeof player === "string") return "";
  const bits: string[] = [];
  const tybid = (player.tybid ?? "").trim();
  if (tybid) bits.push(membershipNo(tybid));
  const ph = player.playing_handicap;
  if (typeof ph === "number" && Number.isFinite(ph)) {
    bits.push(`hcp ${Number.isInteger(ph) ? ph : ph.toFixed(1)}`);
  } else if (typeof player.handicap === "number" && Number.isFinite(player.handicap)) {
    bits.push(`hcp ${player.handicap.toFixed(1)}`);
  }
  return bits.join(" · ");
}

/** `+3` / `E` / `-2`, or "" when the player has no card posted yet. */
export function entryToParLabel(
  entry: ScoreboardEntry,
  roundNumber: number | null,
): string {
  if (roundNumber != null) {
    const split = entry.round_splits?.[`r${roundNumber}`] as
      | { to_par_label?: string | null; to_par?: number | null }
      | undefined;
    const label = split?.to_par_label?.trim();
    if (label) return label;
    if (typeof split?.to_par === "number") return toParText(split.to_par);
    return "";
  }
  const label = entry.to_par_label?.trim();
  if (label) return label;
  return typeof entry.to_par === "number" ? toParText(entry.to_par) : "";
}

export function toParText(toPar: number): string {
  if (toPar === 0) return "E";
  return toPar > 0 ? `+${toPar}` : `${toPar}`;
}

/** Total strokes for the row, or "" when nothing has been posted. */
export function entryStrokes(
  entry: ScoreboardEntry,
  roundNumber: number | null,
): string {
  if (roundNumber != null) {
    const split = entry.round_splits?.[`r${roundNumber}`] as
      | { strokes?: number | null }
      | undefined;
    if (typeof split?.strokes === "number" && split.strokes > 0) return String(split.strokes);
    return "";
  }
  if (typeof entry.total_strokes === "number") return String(entry.total_strokes);
  if (typeof entry.total_gross_strokes === "number") return String(entry.total_gross_strokes);
  return "";
}

/** Holes completed for the row, as a display string. */
export function entryThru(entry: ScoreboardEntry, roundNumber: number | null): string {
  if (roundNumber != null) {
    const split = entry.round_splits?.[`r${roundNumber}`] as
      | { thru?: string | number | null }
      | undefined;
    if (split?.thru != null && split.thru !== "") return String(split.thru);
    return "";
  }
  if (entry.thru != null && entry.thru !== "") return String(entry.thru);
  return "";
}

/** Placeholder shown in a numeric cell with nothing to report. */
export const EMPTY_CELL = "—";

export interface UseStandingsResult {
  entries: ScoreboardEntry[];
  rounds: TournamentRound[];
  roundFilter: number | null;
  setRoundFilter: (n: number | null) => void;
  query: string;
  setQuery: (q: string) => void;
  tournamentName: string;
  cutline: ScoreboardCutline | null;
  /** Row index at/after which players are shown as cut, or null when inactive. */
  cutIndex: number | null;
  /** Entries after the active search query has been applied. */
  filtered: ScoreboardEntry[];
  loading: boolean;
  error: string | null;
  live: boolean;
  reload: () => void;
  /** True when a query is active and matched nothing. */
  noMatches: boolean;
  /** The round being played now (the one most players last scored in),
   *  else the first unfinished round, else the last. */
  currentRound: ScoreboardRound | null;
  /** Planned rounds (`number_of_rounds`), not only the ones created so far. */
  totalRounds: number;
  /** Raw tournament status ("open_registration", "in_progress", …). */
  tournamentStatus: string | null;
  /** Raw scoreboard (for the shared leaderboard adapters). */
  board: Scoreboard | null;
  /** A user-initiated refresh is in flight. */
  refreshing: boolean;
  /** Pull-to-refresh / refresh button: refetch and show progress. */
  refresh: () => Promise<void>;
  /** When the board was last successfully loaded (ms epoch). */
  updatedAt: number | null;
}

function pickCurrentRound(board: Scoreboard | null): ScoreboardRound | null {
  const rounds = [...(board?.rounds ?? [])].sort((a, b) => a.round_number - b.round_number);
  if (rounds.length === 0) return null;
  const counts = new Map<string, number>();
  for (const e of board?.entries ?? []) {
    if (e.today_round_id) counts.set(e.today_round_id, (counts.get(e.today_round_id) ?? 0) + 1);
  }
  let best: ScoreboardRound | null = null;
  let bestCount = 0;
  for (const r of rounds) {
    const c = counts.get(r.round_id) ?? 0;
    if (c > bestCount || (c === bestCount && c > 0 && best && r.round_number > best.round_number)) {
      best = r;
      bestCount = c;
    }
  }
  return best ?? rounds.find((r) => !r.is_complete) ?? rounds[rounds.length - 1];
}

/**
 * Loads tournament standings and keeps them live.
 *
 * Subscribes to the tournament scoreboard channel so scorers' saves appear
 * within about a second, with a 30s poll as the fallback when the socket cannot
 * connect (poor signal on the back nine, for instance).
 *
 * `enabled` lets a caller that only shows the sheet on demand avoid opening a
 * socket until it is actually needed.
 */
export function useTournamentStandings(
  tournamentId: string,
  fallbackName = "Tournament",
  enabled = true,
): UseStandingsResult {
  const [board, setBoard] = useState<Scoreboard | null>(null);
  const [rounds, setRounds] = useState<TournamentRound[]>([]);
  const [roundFilter, setRoundFilter] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [settled, setSettled] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [live, setLive] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  // A disabled or id-less hook has nothing to fetch. Derived rather than set
  // from inside the effect, so no state write happens synchronously in a body.
  const active = Boolean(tournamentId) && enabled;

  // `settled` flips in an async continuation once a fetch completes, so the
  // loading state is derived rather than written from inside the effect body.
  const load = useCallback(async () => {
    if (!tournamentId) return;
    try {
      const sb = await client().getScoreboard(tournamentId);
      setBoard(sb);
      setError(null);
      setUpdatedAt(Date.now());
    } catch (e) {
      setError(`Couldn't refresh the leaderboard. ${serverErrorMessage(e) ?? "Check your connection."}`);
    } finally {
      setSettled(true);
    }
  }, [tournamentId]);

  useEffect(() => {
    if (!active) return;
    // Async wrapper so the state writes stay in a promise continuation instead
    // of running synchronously in the effect body.
    void (async () => {
      await load();
      const r = await client().getTournamentRounds(tournamentId).catch(() => []);
      setRounds(r);
    })();
    // tournamentId is covered by `load`'s identity and by `active`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, load]);

  useEffect(() => {
    if (!tournamentId || !enabled) return;
    let cancelled = false;
    let debounce: ReturnType<typeof setTimeout> | null = null;

    const socket = (async () => {
      // The socket fetches a fresh access token itself on every (re)connect.
      if (cancelled) return null;
      const s = createScoreSocket({
        onStateChange: (state) => setLive(state === "open"),
        onEvent: (event) => {
          if (event.type !== "tournament_scoreboard_update") return;
          if (debounce) clearTimeout(debounce);
          debounce = setTimeout(() => void load(), SOCKET_DEBOUNCE_MS);
        },
      });
      s.open();
      s.subscribe(`tournament:${tournamentId}:scoreboard`);
      return s;
    })();

    const poll = setInterval(() => void load(), FALLBACK_POLL_MS);

    return () => {
      cancelled = true;
      clearInterval(poll);
      if (debounce) clearTimeout(debounce);
      void socket.then((s) => s?.close());
    };
    // `tournamentId` and `enabled` are both folded into `active`, and
    // `tournamentId` additionally appears inside the effect body — listing
    // them would restart the socket on every render without cause.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, load]);

  const entries = useMemo(() => board?.entries ?? [], [board]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) => {
      const name = playerLabel(e.player).toLowerCase();
      if (name.includes(q)) return true;
      const p = e.player;
      if (p && typeof p !== "string") {
        if (membershipNo(p.tybid).toLowerCase().includes(q)) return true;
        const joined = `${p.first_name ?? ""} ${p.last_name ?? ""}`.trim().toLowerCase();
        if (joined.includes(q)) return true;
      }
      return false;
    });
  }, [entries, query]);

  // Before play starts there is no round underway and nothing live to show,
  // even though the round rows (and the socket) already exist.
  const tournamentStatus = board?.tournament?.status ?? null;
  const started = hasTournamentStarted(tournamentStatus);

  const cutline = board?.cutline ?? null;
  const cutIndex =
    cutline && cutline.active && cutline.qualified_count > 0 ? cutline.qualified_count : null;

  return {
    entries,
    filtered,
    rounds,
    roundFilter,
    setRoundFilter,
    query,
    setQuery,
    tournamentName: board?.tournament?.name ?? fallbackName,
    cutline,
    cutIndex,
    loading: active && !settled,
    error,
    live: live && started,
    reload: () => void load(),
    noMatches: entries.length > 0 && filtered.length === 0,
    currentRound: started ? pickCurrentRound(board) : null,
    totalRounds: Math.max(board?.tournament?.number_of_rounds ?? 0, board?.rounds?.length ?? 0),
    tournamentStatus,
    board,
    refreshing,
    updatedAt,
    refresh: async () => {
      setRefreshing(true);
      try {
        await load();
      } finally {
        setRefreshing(false);
      }
    },
  };
}
