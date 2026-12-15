"use client";

import Image from "next/image";
import { PlayerScorecardDialog, type ScorecardTour } from "./player-scorecard-dialog";
import { LiveBoardQr } from "@/components/app-links/live-board-qr";
import type { StoreLinks } from "@/lib/app-links";
import { Fragment, useEffect, useMemo, useRef, useState, type ReactElement } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, LayoutGrid, List, Maximize2, Minimize2, Moon, Pause, Play, RefreshCw, RotateCcw, Search, Sun, X } from "lucide-react";

import { APP_ASSETS } from "@/constants/app-strings";
import { cn } from "@/lib/utils";
import { useDashboardRealtime } from "@/hooks/use-dashboard-realtime";
import { usePublicTournamentScoreboard } from "@/hooks/api/use-scoreboard";
import { usePublicScoreboardsAll } from "@/hooks/api/use-public-scoreboards";
import { useResetTournamentScoreboard } from "@/hooks/api/use-tournaments";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";

type RoundColumn = {
  roundId: string;
  roundNumber: number;
  label: string;
  name: string;
  holeCount: number | null;
  isComplete: boolean | null;
};

type TableRoundColumn = {
  roundNumber: number;
  label: string;
};

const COMPACT_GRID_PAGE_SIZE = 10;
/** Score card tour: how many top players it visits and how long each card stays. */
const TOUR_SIZE = 20;
const TOUR_INTERVAL_MS = 20_000;

/** Auto-tour (fade pagination): default seconds per page. */
const FADE_DEFAULT_SECONDS = 10;
const FADE_PAGE_SIZE = 10;

type NormalizedScoreboardEntry = {
  accountId: string;
  playerName: string;
  veteran: boolean;
  tybid: string;
  division: string | null;
  handicapLabel: string;
  /** Handicap for the day (strokes received), from the club chart or the formula. */
  dayHandicapLabel: string;
  /** "dq" | "nr" | "withdrawn" | "dnf" | "active" */
  entryStatus: string;
  positionLabel: string;
  todayLabel: string;
  thruLabel: string;
  totalLabel: string;
  /** To par on gross strokes / on net strokes (day handicap applied); null until the player has a score. */
  grossToPar: number | null;
  netToPar: number | null;
  todayGrossToPar: number | null;
  todayNetToPar: number | null;
  /** False when no handicap is known: net is then not meaningful. */
  hasHandicap: boolean;
  /** Total strokes on the card (the sum of the holes played), the day handicap, and gross minus handicap. */
  grossTotal: number | null;
  dayHcp: number | null;
  netTotal: number | null;
  /** Net minus the par of the holes played, like a normal to-par: negative is under par (better). */
  netVsPar: number | null;
  /** Strokes per round, for the round columns. */
  roundGross: Record<number, string>;
  strokesLabel: string;
  parPlayedLabel: string;
  holesPlayedLabel: string;
  roundLabels: Record<number, string>;
};

type SponsorLogo = {
  label: string;
  imageUrl: string;
};

type NormalizedScoreboard = {
  tournamentId: string;
  tournamentName: string;
  tournamentStatus: string | null;
  tournamentFormat: string | null;
  tournamentStartDate: string | null;
  tournamentEndDate: string | null;
  sponsorLogos: SponsorLogo[];
  /** Admin switch (tournament handicap settings): show index and day handicap columns. */
  showHandicaps: boolean;
  /** Admin switch: Gross and Net columns plus the view toggle. */
  showGrossNet: boolean;
  /** Admin switch: most holes completed first, then best score. */
  sortByHolesFirst: boolean;
  /** The tournament's own scoring mode (what the server ranks on). */
  scoringMode: "gross" | "net";
  cutEnabled: boolean | null;
  cutlineLabel: string | null;
  cutlineActive: boolean;
  cutlineQualifiedCount: number | null;
  numberOfRounds: number;
  rounds: RoundColumn[];
  roundSummaryLabel: string | null;
  entries: NormalizedScoreboardEntry[];
  updatedAtLabel: string | null;
};

function chunkArray<T>(items: T[], chunkSize: number): T[][] {
  if (!items.length) return [];
  const safeSize = Math.max(1, Math.floor(chunkSize));
  const chunks: T[][] = [];
  for (let index = 0; index < items.length; index += safeSize) {
    chunks.push(items.slice(index, index + safeSize));
  }
  return chunks;
}

function getString(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return "";
}

function getNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function toLabel(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string" && value.trim().length) return value;
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return "—";
}

function parseSignedNumber(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed || trimmed === "—") return null;
  if (trimmed.toLowerCase() === "e") return 0;
  const normalized = trimmed.startsWith("+") ? trimmed.slice(1) : trimmed;
  const parsed = Number(normalized);
  return Number.isFinite(parsed) ? parsed : null;
}

function signedValueClass(value: string): string {
  const parsed = parseSignedNumber(value);
  if (parsed === null || parsed === 0) return "text-[var(--sb-fg)]";
  return parsed < 0 ? "text-[var(--sb-neg)]" : "text-[var(--sb-pos)]";
}

/** Live / Final / Scheduled, with a pulsing dot while play is on. */
function StatusBadge({ status }: { status: string | null }): ReactElement {
  const normalized = (status ?? "").toLowerCase();
  const isLive = normalized === "in_progress";
  const label = isLive ? "Live" : normalized === "completed" ? "Final" : normalized ? normalized.replace(/_/g, " ") : "Scheduled";
  return (
    <span
      className={cn(
        "inline-flex h-6 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium capitalize",
        isLive ? "bg-red-500/10 text-red-600 dark:text-red-400" : "bg-[var(--sb-surface-2)] text-[var(--sb-muted)]",
      )}
    >
      <span className={cn("size-1.5 rounded-full", isLive ? "animate-pulse bg-red-500" : "bg-current opacity-60")} />
      {label}
    </span>
  );
}

/** TYB logo, or the tournament's co-branding logos in their configured order. */
function ScoreboardLogos({ logos }: { logos: SponsorLogo[] }): ReactElement {
  const items = logos.length > 0 ? logos : [{ label: "TYB", imageUrl: APP_ASSETS.logo }];
  return (
    <div className="flex shrink-0 items-center gap-1.5">
      {items.map((logo, index) => (
        <span key={`${logo.imageUrl}-${index}`} className="relative size-10 overflow-hidden rounded-md bg-white md:size-12">
          <Image
            src={logo.imageUrl}
            alt={logo.label ? `${logo.label} logo` : "Tournament logo"}
            fill
            sizes="48px"
            className="object-contain"
            priority={index === 0}
          />
        </span>
      ))}
    </div>
  );
}

function normalizeTournamentScoreboard(options: {
  tournamentId: string;
  scoreboard: unknown;
  updatedAt?: string | null;
}): NormalizedScoreboard | null {
  const { scoreboard, tournamentId, updatedAt } = options;
  if (!scoreboard || typeof scoreboard !== "object") return null;
  // Accept both raw snapshot `{ tournament, rounds, entries }` and envelope `{ data: { ... } }`.
  const root = scoreboard as Record<string, unknown>;
  const inner =
    root.data && typeof root.data === "object"
      ? (root.data as Record<string, unknown>)
      : root;
  const record = inner;

  const tournament = (record.tournament ?? null) as Record<
    string,
    unknown
  > | null;
  const tournamentName = tournament ? getString(tournament.name) : "";
  const tournamentStatus = tournament ? getString(tournament.status) : "";
  const tournamentFormat = tournament ? getString(tournament.format) : "";
  const tournamentStartDate = tournament
    ? getString(tournament.startDate ?? tournament.start_date)
    : "";
  const tournamentEndDate = tournament
    ? getString(tournament.endDate ?? tournament.end_date)
    : "";
  const cutEnabled =
    typeof tournament?.cutEnabled === "boolean"
      ? tournament.cutEnabled
      : typeof tournament?.cut_enabled === "boolean"
        ? tournament.cut_enabled
        : null;
  const numberOfRounds =
    getNumber(tournament?.numberOfRounds ?? tournament?.number_of_rounds) ??
    (Array.isArray(record.rounds) ? record.rounds.length : 0) ??
    0;

  const sponsorLogosRaw = tournament?.sponsorLogos ?? tournament?.sponsor_logos;
  const sponsorLogos: SponsorLogo[] = Array.isArray(sponsorLogosRaw)
    ? (sponsorLogosRaw as Array<Record<string, unknown>>)
        .map((entry) => ({
          label: getString(entry.label),
          imageUrl: getString(entry.imageUrl ?? entry.image_url),
        }))
        .filter((entry) => entry.imageUrl.length > 0)
    : [];

  const roundsFromPayload: RoundColumn[] = Array.isArray(record.rounds)
    ? (record.rounds as Array<Record<string, unknown>>)
        .map((item) => ({
          roundId: getString(item.roundId ?? item.round_id),
          roundNumber: getNumber(item.roundNumber ?? item.round_number) ?? 0,
          label:
            `R${getNumber(item.roundNumber ?? item.round_number) ?? ""}`.trim(),
          name: getString(item.name),
          holeCount: getNumber(item.holeCount ?? item.hole_count),
          isComplete:
            typeof item.isComplete === "boolean"
              ? item.isComplete
              : typeof item.is_complete === "boolean"
                ? item.is_complete
                : null,
        }))
        .filter((r) => r.roundNumber > 0)
        .sort((a, b) => a.roundNumber - b.roundNumber)
    : [];

  const rounds: RoundColumn[] =
    roundsFromPayload.length > 0
      ? roundsFromPayload
      : Array.from({ length: Math.max(0, numberOfRounds) }, (_, index) => ({
          roundId: "",
          roundNumber: index + 1,
          label: `R${index + 1}`,
          name: "",
          holeCount: null,
          isComplete: null,
        }));

  const entriesRaw = Array.isArray(record.entries)
    ? (record.entries as Array<Record<string, unknown>>)
    : [];
  const entries: NormalizedScoreboardEntry[] = entriesRaw
    .map((entry) => {
      const player = (entry.player ?? null) as Record<string, unknown> | null;
      const displayName =
        getString(player?.displayName ?? player?.display_name) ||
        `${getString(player?.firstName ?? player?.first_name)} ${getString(player?.lastName ?? player?.last_name)}`.trim();

      const tybid = getString(player?.tybid);
      const handicap = getNumber(player?.handicap);
      const handicapLabel = handicap === null ? "" : handicap.toFixed(1);
      const dayHandicap = getNumber(player?.playingHandicap ?? player?.playing_handicap);
      const dayHandicapLabel = dayHandicap === null ? "" : dayHandicap < 0 ? `+${Math.abs(dayHandicap)}` : String(dayHandicap);

      const totalStrokes = getNumber(entry.totalStrokes ?? entry.total_strokes);
      const parPlayed = getNumber(entry.parPlayed ?? entry.par_played);
      const holesPlayed = getNumber(entry.holesPlayed ?? entry.holes_played);

      const roundLabels: Record<number, string> = {};
      const splits = (entry.roundSplits ??
        entry.round_splits ??
        null) as Record<string, unknown> | null;
      if (splits) {
        Object.entries(splits).forEach(([key, value]) => {
          const match = /^r(\d+)$/i.exec(key);
          if (!match) return;
          const roundNumber = Number(match[1]);
          const split = value as Record<string, unknown> | null;
          if (!roundNumber || !split) return;
          roundLabels[roundNumber] = toLabel(
            split.toParLabel ??
              split.to_par_label ??
              split.toPar ??
              split.to_par ??
              split.strokes,
          );
        });
      }

      const grossTotalRaw = getNumber(entry.totalGrossStrokes ?? entry.total_gross_strokes);
      const dayHcpRaw = getNumber(player?.playingHandicap ?? player?.playing_handicap);
      const hasHcpFlag = Boolean(entry.hasHandicap ?? entry.has_handicap);
      const dayHcp = hasHcpFlag ? dayHcpRaw : null;
      const grossTotal = grossTotalRaw;
      // Net = gross minus the handicap strokes on the holes played. For a finished round that is exactly
      // gross - HCP; part-way round it only takes off what the holes played earn, so a player with two
      // holes in does not look 30 under par.
      const netRaw = getNumber(entry.totalNetStrokes ?? entry.total_net_strokes);
      const netTotal = dayHcp === null ? null : roundTo2(netRaw !== null ? netRaw : grossTotal !== null ? grossTotal - dayHcp : NaN);
      const parPlayedNum = getNumber(entry.parPlayed ?? entry.par_played);
      const netVsPar = netTotal !== null && parPlayedNum !== null && parPlayedNum > 0 ? roundTo2(netTotal - parPlayedNum) : null;
      const roundGross: Record<number, string> = {};

      const roundsArray = Array.isArray(entry.rounds)
        ? (entry.rounds as Array<Record<string, unknown>>)
        : [];
      roundsArray.forEach((roundItem) => {
        const roundNumber = getNumber(
          roundItem.roundNumber ?? roundItem.round_number,
        );
        if (!roundNumber) return;
        if (roundLabels[roundNumber]) return;
        roundLabels[roundNumber] = toLabel(
          roundItem.toParLabel ??
            roundItem.to_par_label ??
            roundItem.toPar ??
            roundItem.to_par ??
            roundItem.strokes,
        );
      });

      const todayRoundId = getString(entry.todayRoundId ?? entry.today_round_id);
      const todayRound = roundsArray.find((r) => getString(r.roundId ?? r.round_id) === todayRoundId) ?? null;

      roundsArray.forEach((r) => {
        const n = getNumber(r.roundNumber ?? r.round_number);
        const g = getNumber(r.grossStrokes ?? r.gross_strokes);
        if (n) roundGross[n] = g === null ? "—" : String(g);
      });

      return {
        accountId: getString(entry.accountId ?? entry.account_id),
        playerName:
          displayName ||
          getString(player?.username) ||
          getString(entry.account_id),
        veteran: Boolean(entry.veteran),
        tybid,
        division: getString(entry.division) || null,
        handicapLabel,
        dayHandicapLabel,
        entryStatus: getString(entry.entry_status || entry.entryStatus) || "active",
        positionLabel: toLabel(
          entry.positionLabel ?? entry.position_label ?? entry.position,
        ),
        todayLabel: toLabel(
          entry.todayLabel ?? entry.today_label ?? entry.today,
        ),
        thruLabel: toLabel(entry.thru),
        totalLabel: toLabel(
          entry.toParLabel ?? entry.to_par_label ?? entry.toPar ?? entry.to_par,
        ),
        grossToPar: getNumber(entry.grossToPar ?? entry.gross_to_par),
        netToPar: getNumber(entry.netToPar ?? entry.net_to_par),
        todayGrossToPar: todayRound ? getNumber(todayRound.grossToPar ?? todayRound.gross_to_par) : null,
        todayNetToPar: todayRound ? getNumber(todayRound.netToPar ?? todayRound.net_to_par) : null,
        hasHandicap: hasHcpFlag,
        grossTotal,
        dayHcp,
        netTotal,
        netVsPar,
        roundGross,
        strokesLabel: totalStrokes === null ? "" : String(totalStrokes),
        parPlayedLabel: parPlayed === null ? "" : String(parPlayed),
        holesPlayedLabel: holesPlayed === null ? "" : String(holesPlayed),
        roundLabels,
      };
    })
    .filter((entry) => Boolean(entry.accountId));

  const cutlineRecord = (record.cutline ?? null) as Record<
    string,
    unknown
  > | null;
  const cutlineEnabled =
    typeof cutlineRecord?.enabled === "boolean" ? cutlineRecord.enabled : null;
  const cutlineActive =
    typeof cutlineRecord?.active === "boolean" ? cutlineRecord.active : null;
  const qualifiedCount = getNumber(
    cutlineRecord?.qualifiedCount ?? cutlineRecord?.qualified_count,
  );
  const tiesAtCut = getNumber(
    cutlineRecord?.tiesAtCut ?? cutlineRecord?.ties_at_cut,
  );
  const cutlineLabel =
    cutlineEnabled === false
      ? "Cut: Off"
      : cutlineActive
        ? `Cut: Active${qualifiedCount ? ` (${qualifiedCount} qualified)` : ""}${tiesAtCut ? `, ${tiesAtCut} ties` : ""}`
        : "Cut: On";

  const roundsSummaryLabel =
    Array.isArray(record.rounds) && record.rounds.length
      ? (record.rounds as Array<Record<string, unknown>>)
          .map((round, index) => {
            const labelNumber =
              getNumber(round.roundNumber ?? round.round_number) ?? index + 1;
            const name = getString(round.name);
            const holeCount = getNumber(round.holeCount ?? round.hole_count);
            const holeLabel = holeCount ? `${holeCount} holes` : "";
            const parts = [`R${labelNumber}`, name, holeLabel].filter(Boolean);
            return parts.join(" • ");
          })
          .join(" | ")
      : null;

  return {
    tournamentId,
    tournamentName: tournamentName || "Tournament",
    tournamentStatus: tournamentStatus || null,
    tournamentFormat: tournamentFormat || null,
    tournamentStartDate: tournamentStartDate || null,
    tournamentEndDate: tournamentEndDate || null,
    sponsorLogos,
    showHandicaps: Boolean(tournament?.showHandicaps ?? tournament?.show_handicaps),
    showGrossNet: (tournament?.showGrossNet ?? tournament?.show_gross_net) !== false,
    sortByHolesFirst: Boolean(tournament?.sortByHolesFirst ?? tournament?.sort_by_holes_first),
    scoringMode: String((entriesRaw[0]?.scoringMode ?? entriesRaw[0]?.scoring_mode ?? "gross")).toLowerCase() === "net" ? "net" : "gross",
    cutEnabled,
    cutlineLabel,
    cutlineActive: Boolean(cutlineActive),
    cutlineQualifiedCount: qualifiedCount,
    numberOfRounds: rounds.length,
    rounds,
    roundSummaryLabel: roundsSummaryLabel,
    entries,
    updatedAtLabel: updatedAt ? new Date(updatedAt).toLocaleString() : null,
  };
}

const LIGHT_THEME = {
  "--sb-bg": "#f6f7f6",
  "--sb-surface": "#ffffff",
  "--sb-surface-2": "#f1f3f2",
  "--sb-border": "rgba(16, 24, 20, 0.08)",
  "--sb-fg": "#101814",
  "--sb-muted": "#65716b",
  "--sb-accent": "#166534",
  "--sb-pos": "#15803d",
  "--sb-neg": "#dc2626",
} as React.CSSProperties;

const DARK_THEME = {
  "--sb-bg": "#0b0f0d",
  "--sb-surface": "#121815",
  "--sb-surface-2": "#1a221e",
  "--sb-border": "rgba(255, 255, 255, 0.08)",
  "--sb-fg": "#e8ece9",
  "--sb-muted": "#8b9690",
  "--sb-accent": "#4ade80",
  "--sb-pos": "#4ade80",
  "--sb-neg": "#f87171",
} as React.CSSProperties;

const ICON_BUTTON =
  "inline-flex size-8 shrink-0 items-center justify-center rounded-md text-[var(--sb-muted)] transition-colors hover:bg-[var(--sb-surface-2)] hover:text-[var(--sb-fg)] disabled:pointer-events-none disabled:opacity-40";

const COMPACT_ROTATE_INTERVAL_MS = 16000;

/** "E", "+3", "-2" like the server's to-par labels. */
function fmtToPar(value: number | null): string {
  if (value === null) return "—";
  return value === 0 ? "E" : value > 0 ? `+${value}` : String(value);
}

/** Handicaps keep their decimals (24.7), so totals are tidied to two places: 62.3, not 62.30000000000001. */
function roundTo2(value: number): number | null {
  return Number.isFinite(value) ? Math.round(value * 100) / 100 : null;
}

/** Net minus par: "-6" in red when under par (better), "+8" in green when over, "E" level. */
function totalVsParLabel(value: number | null): { text: string; className: string } {
  if (value === null) return { text: "—", className: "text-[var(--sb-muted)]" };
  if (value < 0) return { text: String(value), className: "text-red-600 dark:text-red-400" };
  if (value > 0) return { text: `+${value}`, className: "text-emerald-600 dark:text-emerald-400" };
  return { text: "E", className: "text-[var(--sb-fg)]" };
}

type RankView = "auto" | "gross" | "net";

/**
 * Re-ranks the entries on gross or net to par for the Gross / Net view toggle.
 * "auto" keeps the server's order (the tournament's own scoring mode). In the
 * net view, players with no handicap can't be ranked on net: they follow the
 * ranked players, marked "NR", with their gross shown.
 */
/** Standard competition ranking within a group on the active measure (ties share
 *  a place, marked "T"); entries with no score keep their existing label. */
function renumberPositions(
  entries: NormalizedScoreboardEntry[],
  measure: "gross" | "net",
): NormalizedScoreboardEntry[] {
  const pick = (e: NormalizedScoreboardEntry) => (measure === "net" ? e.netVsPar : e.grossToPar);
  const sorted = entries.slice().sort((a, b) => {
    const va = pick(a);
    const vb = pick(b);
    if (va === null && vb === null) return 0;
    if (va === null) return 1;
    if (vb === null) return -1;
    return va - vb;
  });
  return sorted.map((e) => {
    const val = pick(e);
    if (val === null) return e;
    const pos = sorted.filter((x) => { const v = pick(x); return v !== null && v < val; }).length + 1;
    const tied = sorted.filter((x) => pick(x) === val).length > 1;
    return { ...e, positionLabel: `${tied ? "T" : ""}${pos}` };
  });
}

function applyRankView(
  entries: NormalizedScoreboardEntry[],
  view: RankView,
  options: { holesFirst: boolean; scoringMode: "gross" | "net" },
): NormalizedScoreboardEntry[] {
  const { scoringMode } = options;
  const mode: "gross" | "net" = view === "auto" ? scoringMode : view;
  // Net is ranked on the Total shown (net minus par), most under par first, whatever hole they are on.
  const holesFirst = options.holesFirst && mode !== "net";
  if (view === "auto" && !holesFirst) return entries;
  // Net ranks on the Total column (net minus par), so the order matches what is on screen.
  const pick = (e: NormalizedScoreboardEntry) => (mode === "net" ? e.netVsPar : e.grossToPar);
  const holes = (e: NormalizedScoreboardEntry) => Number(e.holesPlayedLabel) || 0;
  const eligible = (e: NormalizedScoreboardEntry) => pick(e) !== null && (mode === "gross" || e.hasHandicap);
  const ranked = entries
    .filter(eligible)
    .sort((a, b) => (holesFirst ? holes(b) - holes(a) : 0) || (pick(a) as number) - (pick(b) as number));
  const rest = entries
    .filter((e) => !eligible(e))
    .map((e) => (view === "auto" ? e : { ...e, positionLabel: mode === "net" && e.grossToPar !== null ? "NR" : "—" }));
  const sameRank = (a: NormalizedScoreboardEntry, b: NormalizedScoreboardEntry) =>
    pick(a) === pick(b) && (!holesFirst || holes(a) === holes(b));
  let lastPos = 0;
  const withPos = ranked.map((e, i) => {
    if (i === 0 || !sameRank(ranked[i - 1], e)) lastPos = i + 1;
    const tied = ranked.some((x) => x !== e && sameRank(x, e));
    const base = { ...e, positionLabel: `${tied ? "T" : ""}${lastPos}` };
    return view === "auto"
      ? base
      : { ...base, totalLabel: fmtToPar(pick(e)), todayLabel: fmtToPar(mode === "net" ? e.todayNetToPar : e.todayGrossToPar) };
  });
  return [...withPos, ...rest];
}

function ScoreboardTable(props: {
  tournamentId: string;
  entries: NormalizedScoreboardEntry[];
  roundColumns: TableRoundColumn[];
  showRounds: boolean;
  onToggleRounds?: () => void;
  /** Open a player's score sheet. */
  onSelect?: (entry: NormalizedScoreboardEntry) => void;
  compact?: boolean;
  cutlineAfter?: number | null;
  showHandicaps?: boolean;
  showGrossNet?: boolean;
  /** Which of the two the ranking uses (drawn bold). */
  measure?: "gross" | "net";
}): ReactElement {
  const { tournamentId, entries, roundColumns, showRounds, onToggleRounds, onSelect, compact = false, cutlineAfter = null, showHandicaps = false, showGrossNet = false, measure = "gross" } = props;
  const rounds = showRounds ? roundColumns : [];
  const gridTemplateColumns = [
    "40px",
    "minmax(110px,1fr)",
    "44px",
    ...(showGrossNet ? ["56px", "48px", "56px", "60px"] : ["64px"]),
    ...rounds.map(() => "52px"),
  ].join(" ");
  const cell = "text-center tabular-nums";

  return (
    <div className="overflow-x-auto">
      <div className="min-w-fit">
        <div
          className="sticky top-0 z-10 grid h-9 items-center gap-2 border-b border-[var(--sb-border)] bg-[var(--sb-surface)] px-3 text-[11px] font-medium uppercase tracking-wide text-[var(--sb-muted)] md:px-4"
          style={{ gridTemplateColumns }}
        >
          <div className="text-center">Pos</div>
          <div>Player</div>
          <div className="text-center">Thru</div>
          {showGrossNet ? (
            <>
              <div className="text-center">Gross</div>
              <div className="text-center" title="Handicap for the day">HCP</div>
            </>
          ) : null}
          {showGrossNet ? <div className="text-center" title="Gross minus the handicap strokes on the holes played">Net</div> : null}
          <div className="flex items-center justify-center gap-0.5" title={showGrossNet ? "Net minus par: - is under par (better)" : undefined}>
            Total
            {onToggleRounds && roundColumns.length >= 1 ? (
              <button
                type="button"
                className="rounded p-0.5 hover:bg-[var(--sb-surface-2)] hover:text-[var(--sb-fg)]"
                onClick={onToggleRounds}
                aria-label={showRounds ? "Hide rounds" : "Show rounds"}
                title={showRounds ? "Hide rounds" : "Show rounds"}
              >
                {showRounds ? <ChevronLeft className="size-3.5" /> : <ChevronRight className="size-3.5" />}
              </button>
            ) : null}
          </div>
          {rounds.map((col) => (
            <div key={col.roundNumber} className="text-center">
              {col.label}
            </div>
          ))}
        </div>

        {entries.map((entry, index) => (
          <Fragment key={`${tournamentId}-${entry.accountId}`}>
            {cutlineAfter && index === cutlineAfter ? (
              <div className="flex items-center gap-3 px-4 py-1 text-[10px] font-medium uppercase tracking-wider text-[var(--sb-muted)]">
                <span className="flex-1 border-t border-dashed border-[var(--sb-muted)]/40" />
                Projected cut
                <span className="flex-1 border-t border-dashed border-[var(--sb-muted)]/40" />
              </div>
            ) : null}
            <div
              role={onSelect ? "button" : undefined}
              tabIndex={onSelect ? 0 : undefined}
              aria-label={onSelect ? `Open ${entry.playerName} score sheet` : undefined}
              onClick={onSelect ? () => onSelect(entry) : undefined}
              onKeyDown={onSelect ? (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelect(entry)) : undefined}
              className={cn(
                // Players with nothing recorded yet (or who did not show) are greyed out.
                // DQ/NR are not greyed — they have their own styling.
                !(Number(entry.holesPlayedLabel) > 0) && entry.entryStatus !== "dq" && entry.entryStatus !== "nr" && "opacity-45 grayscale",
                onSelect && "cursor-pointer hover:bg-[var(--sb-surface-2)] focus-visible:bg-[var(--sb-surface-2)] focus-visible:outline-none",
                "grid items-center gap-2 border-b border-[var(--sb-border)] px-3 last:border-b-0 md:px-4",
                // Rows grow on a phone so a long name wraps instead of being cut off.
                compact ? "min-h-11 py-1 sm:h-11 sm:py-0" : "min-h-14 py-1.5 sm:h-14 sm:py-0",
              )}
              style={{ gridTemplateColumns }}
            >
              <div className={cn(cell, "text-sm font-medium", entry.entryStatus === "dq" ? "font-bold text-red-600" : "text-[var(--sb-muted)]")}>{entry.positionLabel || "—"}</div>
              <div className="min-w-0">
                <div className={cn("flex min-w-0 flex-col items-start gap-0.5 font-medium leading-tight text-[var(--sb-fg)] sm:flex-row sm:items-center sm:gap-2", compact ? "text-sm" : "text-[15px]")}>
<span className="w-full min-w-0 break-words sm:w-auto sm:truncate">{entry.playerName}</span>
                  {entry.veteran ? (
                    <span
                      title="Veteran"
                      aria-label="Veteran"
                      className="shrink-0 rounded-[3px] border border-[var(--sb-border)] px-1 text-[10px] font-semibold leading-tight text-[var(--sb-muted)]"
                    >
                      V
                    </span>
                  ) : null}
                </div>
                {!compact ? (
                  <div className="break-words text-xs text-[var(--sb-muted)] sm:truncate">
                    {[entry.tybid ? `TYB/${entry.tybid}` : "", !showHandicaps && !showGrossNet && entry.handicapLabel ? `HCP ${entry.handicapLabel}` : ""]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                ) : null}
              </div>
              <div className={cn(cell, "text-sm text-[var(--sb-fg)]")}>{entry.thruLabel}</div>
              {showGrossNet ? (
                <>
                  <div className={cn(cell, compact ? "text-base" : "text-lg", measure === "gross" ? "font-semibold" : "font-normal opacity-80")}>
                    {entry.grossTotal ?? "—"}
                  </div>
                  <div className={cn(cell, "text-sm font-medium text-emerald-700 dark:text-emerald-400")}>{entry.dayHcp ?? "—"}</div>
                  <div className={cn(cell, compact ? "text-base" : "text-lg", measure === "net" ? "font-semibold" : "font-normal opacity-80")}>
                    {entry.netTotal ?? "—"}
                  </div>
                  <div className={cn(
                    cell, "font-bold", compact ? "text-base" : "text-lg",
                    entry.entryStatus === "dq" ? "text-red-600" : entry.entryStatus === "nr" ? "text-[var(--sb-fg)]" : totalVsParLabel(entry.netVsPar).className,
                  )}>
                    {entry.entryStatus === "dq" ? "DQ" : entry.entryStatus === "nr" ? "NR" : totalVsParLabel(entry.netVsPar).text}
                  </div>
                </>
              ) : (
                <div className={cn(
                  cell, "font-semibold", compact ? "text-base" : "text-lg",
                  entry.entryStatus === "dq" ? "font-bold text-red-600" : entry.entryStatus === "nr" ? "font-bold text-[var(--sb-fg)]" : signedValueClass(entry.totalLabel),
                )}>
                  {entry.entryStatus === "dq" ? "DQ" : entry.entryStatus === "nr" ? "NR" : entry.totalLabel}
                </div>
              )}
              {rounds.map((col) => {
                const value = showGrossNet ? (entry.roundGross[col.roundNumber] ?? "—") : (entry.roundLabels[col.roundNumber] ?? "—");
                return (
                  <div key={col.roundNumber} className={cn(cell, "text-sm", !showGrossNet && signedValueClass(value))}>
                    {value}
                  </div>
                );
              })}
            </div>
          </Fragment>
        ))}
      </div>
    </div>
  );
}

/**
 * Display-screen view for big fields: two columns of 10, rotating every 16s,
 * instead of shrinking the type to fit everyone.
 */
function ScoreboardGrid(props: {
  tournamentId: string;
  entries: NormalizedScoreboardEntry[];
  roundColumns: TableRoundColumn[];
  showRounds: boolean;
  onToggleRounds: () => void;
  showHandicaps?: boolean;
  showGrossNet?: boolean;
  measure?: "gross" | "net";
  onSelect?: (entry: NormalizedScoreboardEntry) => void;
}): ReactElement {
  const { tournamentId, entries } = props;
  const pages = useMemo(() => chunkArray(entries, COMPACT_GRID_PAGE_SIZE * 2), [entries]);
  const [pageIndex, setPageIndex] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    setPageIndex(0);
  }, [tournamentId, entries.length]);

  useEffect(() => {
    if (pages.length <= 1 || paused) return;
    const timer = window.setInterval(() => setPageIndex((current) => (current + 1) % pages.length), COMPACT_ROTATE_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [pages.length, paused, pageIndex]);

  const safePageIndex = Math.min(pageIndex, Math.max(0, pages.length - 1));
  const page = pages[safePageIndex] ?? [];
  const columns = [page.slice(0, COMPACT_GRID_PAGE_SIZE), page.slice(COMPACT_GRID_PAGE_SIZE)].filter((c) => c.length);

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 lg:grid-cols-2">
        {columns.map((column, i) => (
          <div key={i} className="overflow-hidden rounded-xl border border-[var(--sb-border)] bg-[var(--sb-surface)]">
            <ScoreboardTable {...props} entries={column} onToggleRounds={i === 0 ? props.onToggleRounds : undefined} compact />
          </div>
        ))}
      </div>
      {pages.length > 1 ? (
        <div className="flex items-center justify-center gap-3">
          <button
            type="button"
            className="inline-flex h-9 items-center gap-1 rounded-md border border-[var(--sb-border)] bg-[var(--sb-surface)] px-3 text-sm hover:opacity-80"
            onClick={() => setPageIndex((safePageIndex - 1 + pages.length) % pages.length)}
            aria-label="Previous page"
          >
            <ChevronLeft className="size-4" /> Prev
          </button>
          <button
            type="button"
            className="inline-flex h-9 items-center gap-1 rounded-md border border-[var(--sb-border)] bg-[var(--sb-surface)] px-3 text-sm hover:opacity-80"
            onClick={() => setPaused((p) => !p)}
            aria-label={paused ? "Resume automatic switching" : "Pause automatic switching"}
            aria-pressed={paused}
          >
            {paused ? <Play className="size-4" /> : <Pause className="size-4" />} {paused ? "Play" : "Pause"}
          </button>
          <button
            type="button"
            className="inline-flex h-9 items-center gap-1 rounded-md border border-[var(--sb-border)] bg-[var(--sb-surface)] px-3 text-sm hover:opacity-80"
            onClick={() => setPageIndex((safePageIndex + 1) % pages.length)}
            aria-label="Next page"
          >
            Next <ChevronRight className="size-4" />
          </button>
        </div>
      ) : null}
      {pages.length > 1 ? (
        <div className="flex items-center justify-center gap-1.5">
          {pages.map((_, index) => (
            <button
              key={index}
              type="button"
              className={cn(
                "h-1.5 rounded-full transition-all",
                index === safePageIndex ? "w-6 bg-[var(--sb-fg)]" : "w-1.5 bg-[var(--sb-muted)]/40 hover:bg-[var(--sb-muted)]",
              )}
              onClick={() => setPageIndex(index)}
              aria-label={`Show positions ${index * COMPACT_GRID_PAGE_SIZE * 2 + 1} to ${Math.min((index + 1) * COMPACT_GRID_PAGE_SIZE * 2, entries.length)}`}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}

type ScoreboardClientProps = {
  initialTournamentId?: string;
  initialFullscreen?: boolean;
  /** Pinned to the bottom of every view, full screen included. */
  /** Store links for the "follow in the app" footer with the live-board QR. */
  stores?: StoreLinks;
};

export function ScoreboardClient(props: ScoreboardClientProps): ReactElement {
  const tournamentIdFromUrl = props.initialTournamentId?.trim() || "";
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const isDark = theme === "dark";

  // Read after mount so the server render and first client render match.
  useEffect(() => {
    try {
      if (window.localStorage.getItem("tyb_scoreboard_theme") === "dark") setTheme("dark");
    } catch {
      // storage blocked: stay light
    }
  }, []);

  const toggleTheme = () => {
    const next = isDark ? "light" : "dark";
    setTheme(next);
    try {
      window.localStorage.setItem("tyb_scoreboard_theme", next);
    } catch {
      // storage blocked: theme just won't be remembered
    }
  };

  const scoreboardsQuery = usePublicScoreboardsAll();
  const resetMutation = useResetTournamentScoreboard();
  const { confirm, dialogProps } = useConfirm();
  const [pickedTournamentId, setPickedTournamentId] = useState("");
  const [isFullscreen, setIsFullscreen] = useState(Boolean(props.initialFullscreen));
  const [viewOverride, setViewOverride] = useState<"list" | "grid" | null>(null);
  const [showRoundsOverride, setShowRoundsOverride] = useState<boolean | null>(null);
  // Opens ranked on Net, most under par first; "Default" is the server's own order.
  const [rankView, setRankView] = useState<RankView>("net");
  const [groupByCategory, setGroupByCategory] = useState(false);
  const [query, setQuery] = useState("");
  const [openPlayer, setOpenPlayer] = useState<NormalizedScoreboardEntry | null>(null);
  const [tourPaused, setTourPaused] = useState(false);
  const effectiveTournamentId =
    pickedTournamentId || tournamentIdFromUrl || scoreboardsQuery.data?.items?.[0]?.tournamentId?.trim() || "";

  const realtimeEnabled = Boolean(effectiveTournamentId);
  const {
    latestTournamentScoreboard,
    latestTournamentScoreEvent,
    latestRound,
    subscribeToTournamentScoreboard,
    unsubscribeFromTournamentScoreboard,
  } = useDashboardRealtime({ enabled: realtimeEnabled, allowAnonymous: true });

  const httpScoreboardQuery = usePublicTournamentScoreboard(effectiveTournamentId || undefined);
  const lastEventDrivenRefreshAtRef = useRef(0);

  useEffect(() => {
    if (!effectiveTournamentId) return;
    subscribeToTournamentScoreboard(effectiveTournamentId);
    return () => unsubscribeFromTournamentScoreboard(effectiveTournamentId);
  }, [effectiveTournamentId, subscribeToTournamentScoreboard, unsubscribeFromTournamentScoreboard]);

  useEffect(() => {
    if (!effectiveTournamentId) return;
    if (!latestTournamentScoreEvent) return;
    if (latestTournamentScoreEvent.event?.tournamentId !== effectiveTournamentId) return;

    const now = Date.now();
    if (now - lastEventDrivenRefreshAtRef.current < 800) return;
    lastEventDrivenRefreshAtRef.current = now;

    // Some backends emit `tournament_score_event` without a corresponding `tournament_scoreboard_update`.
    // Use the event as a realtime signal to refresh the HTTP snapshot.
    void httpScoreboardQuery.refetch();
    void scoreboardsQuery.refetch();
  }, [effectiveTournamentId, latestTournamentScoreEvent, httpScoreboardQuery, scoreboardsQuery]);

  useEffect(() => {
    if (!effectiveTournamentId) return;
    if (!latestRound) return;
    if ((latestRound.tournamentId ?? "").trim() !== effectiveTournamentId) return;

    const now = Date.now();
    if (now - lastEventDrivenRefreshAtRef.current < 800) return;
    lastEventDrivenRefreshAtRef.current = now;

    // Backends sometimes only emit `round_scores_update` for tournament scoring,
    // so treat it as a realtime signal to refresh the scoreboard snapshot.
    void httpScoreboardQuery.refetch();
    void scoreboardsQuery.refetch();
  }, [effectiveTournamentId, latestRound, httpScoreboardQuery, scoreboardsQuery]);

  const normalizedFromWs = useMemo(() => {
    if (!latestTournamentScoreboard) return null;
    if (latestTournamentScoreboard.tournamentId !== effectiveTournamentId) return null;
    const candidate = normalizeTournamentScoreboard({
      tournamentId: effectiveTournamentId,
      scoreboard: latestTournamentScoreboard.scoreboard,
      updatedAt: latestTournamentScoreboard.timestamp ?? null,
    });
    // Never let an "empty" WS payload hide a real HTTP snapshot.
    if (!candidate?.entries?.length) return null;
    return candidate;
  }, [effectiveTournamentId, latestTournamentScoreboard]);

  const normalizedFromHttp = useMemo(() => {
    if (!effectiveTournamentId) return null;
    const scoreboard = httpScoreboardQuery.data;
    if (!scoreboard) return null;

    return normalizeTournamentScoreboard({
      tournamentId: effectiveTournamentId,
      scoreboard,
      updatedAt: httpScoreboardQuery.dataUpdatedAt ? new Date(httpScoreboardQuery.dataUpdatedAt).toISOString() : null,
    });
  }, [effectiveTournamentId, httpScoreboardQuery.data, httpScoreboardQuery.dataUpdatedAt]);

  const normalized = normalizedFromWs ?? normalizedFromHttp;
  const roundColumns = useMemo<TableRoundColumn[]>(() => {
    const count = normalized?.numberOfRounds ? Math.min(6, Math.max(1, normalized.numberOfRounds)) : 4;
    return Array.from({ length: count }, (_, index) => ({ roundNumber: index + 1, label: `R${index + 1}` }));
  }, [normalized?.numberOfRounds]);
  const showRounds = showRoundsOverride ?? false;
  const toggleRounds = () => setShowRoundsOverride(!showRounds);

  const metaLabel = useMemo(() => {
    if (!normalized) return "";
    const dates = [normalized.tournamentStartDate, normalized.tournamentEndDate].filter(Boolean).join(" – ");
    return [
      normalized.roundSummaryLabel,
      normalized.tournamentFormat?.replace(/_/g, " "),
      dates,
      normalized.cutlineLabel,
      normalized.updatedAtLabel ? `Updated ${normalized.updatedAtLabel}` : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }, [normalized]);

  const entryCount = normalized?.entries.length ?? 0;
  const shownEntries = useMemo(
    () =>
      normalized
        ? applyRankView(normalized.entries, normalized.showGrossNet ? rankView : "auto", {
            holesFirst: normalized.sortByHolesFirst,
            scoringMode: normalized.scoringMode,
          })
        : [],
    [normalized, rankView],
  );
  // Search by name, TYB ID or position; positions stay the real ones.
  const visibleEntries = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return shownEntries;
    return shownEntries.filter((e) =>
      [e.playerName, e.tybid ? `tyb/${e.tybid}` : "", e.tybid, e.positionLabel].some((v) => v.toLowerCase().includes(q)),
    );
  }, [shownEntries, query]);
  // The tour covers the top of the board as it is ranked right now, 20 seconds a card.
  const tourEntries = useMemo(() => visibleEntries.slice(0, TOUR_SIZE), [visibleEntries]);
  const tourIdx = openPlayer ? tourEntries.findIndex((e) => e.accountId === openPlayer.accountId) : -1;
  const tour: ScorecardTour | undefined =
    openPlayer && tourIdx >= 0
      ? {
          index: tourIdx + 1,
          total: tourEntries.length,
          intervalMs: TOUR_INTERVAL_MS,
          paused: tourPaused,
          onTogglePause: () => setTourPaused((p) => !p),
          onPrev: tourIdx > 0 ? () => setOpenPlayer(tourEntries[tourIdx - 1]) : undefined,
          onNext: tourIdx < tourEntries.length - 1 ? () => setOpenPlayer(tourEntries[tourIdx + 1]) : undefined,
          onRestart: () => {
            setTourPaused(false);
            setOpenPlayer(tourEntries[0] ?? null);
          },
          next: tourEntries[tourIdx + 1]
            ? {
                accountId: tourEntries[tourIdx + 1].accountId,
                name: tourEntries[tourIdx + 1].playerName,
                position: tourEntries[tourIdx + 1].positionLabel,
                toPar: tourEntries[tourIdx + 1].totalLabel,
                thru: tourEntries[tourIdx + 1].thruLabel,
              }
            : undefined,
        }
      : undefined;
  const measure: "gross" | "net" = rankView === "auto" ? (normalized?.scoringMode ?? "gross") : rankView;
  const hasDivisions = useMemo(() => (normalized?.entries ?? []).some((e) => e.division), [normalized]);
  const boardGroups = useMemo((): Array<{ label: string | null; entries: NormalizedScoreboardEntry[] }> => {
    if (!groupByCategory || !hasDivisions) return [{ label: null, entries: visibleEntries }];
    const map = new Map<string, NormalizedScoreboardEntry[]>();
    for (const e of visibleEntries) {
      const key = e.division ?? "Uncategorised";
      const bucket = map.get(key) ?? [];
      bucket.push(e);
      map.set(key, bucket);
    }
    return [...map.entries()]
      .sort((a, b) =>
        (a[0] === "Uncategorised" ? 1 : 0) - (b[0] === "Uncategorised" ? 1 : 0) ||
        a[0].localeCompare(b[0], undefined, { numeric: true }),
      )
      .map(([label, entries]) => ({ label, entries: renumberPositions(entries, measure) }));
  }, [groupByCategory, hasDivisions, visibleEntries, measure]);
  const view = isFullscreen ? (viewOverride ?? (entryCount > 30 ? "grid" : "list")) : "list";
  const tournaments = (scoreboardsQuery.data?.items ?? []).filter((item) => item.tournamentId);
  const emptyLabel = !effectiveTournamentId
    ? scoreboardsQuery.isLoading
      ? "Loading…"
      : "No tournaments yet."
    : httpScoreboardQuery.isFetching
      ? "Loading…"
      : httpScoreboardQuery.isError
        ? "Couldn't load the scoreboard."
        : "No scores yet.";

  // --- Fade tour: page through scored players, fade transition ---
  const [fadeTour, setFadeTour] = useState(false);
  const [fadePage, setFadePage] = useState(0);
  const [fadeSeconds, setFadeSeconds] = useState(FADE_DEFAULT_SECONDS);
  const [fadeVisible, setFadeVisible] = useState(true);

  const scoredEntries = useMemo(() => {
    const all = boardGroups.flatMap((g) => g.entries);
    return all.filter((e) => Number(e.holesPlayedLabel) > 0 || e.entryStatus === "dq" || e.entryStatus === "nr");
  }, [boardGroups]);

  const fadeTotalPages = Math.max(1, Math.ceil(scoredEntries.length / FADE_PAGE_SIZE));

  useEffect(() => {
    if (!fadeTour || scoredEntries.length === 0) return;
    setFadePage(0);
    setFadeVisible(true);
  }, [fadeTour, scoredEntries.length]);

  useEffect(() => {
    if (!fadeTour || scoredEntries.length === 0) return;
    const ms = fadeSeconds * 1000;
    // Fade out 500ms before the page switch
    const timer = setInterval(() => {
      setFadeVisible(false);
      setTimeout(() => {
        setFadePage((p) => (p + 1) % fadeTotalPages);
        setFadeVisible(true);
      }, 500);
    }, ms);
    return () => clearInterval(timer);
  }, [fadeTour, fadeSeconds, fadeTotalPages, scoredEntries.length]);

  return (
    <div
      className={cn(
        "flex flex-col overflow-auto bg-[var(--sb-bg)] text-[var(--sb-fg)]",
        isFullscreen ? "fixed inset-0 z-50" : "min-h-dvh",
        isDark && "dark",
      )}
      style={isDark ? DARK_THEME : LIGHT_THEME}
    >
      <header className="sticky top-0 z-20 border-b border-[var(--sb-border)] bg-[var(--sb-surface)]">
        <div className="mx-auto flex h-14 max-w-[1680px] items-center gap-3 px-3 md:px-6">
          <ScoreboardLogos logos={normalized?.sponsorLogos ?? []} />
          <div className="relative min-w-0 flex-1 md:flex-none">
            <select
              value={effectiveTournamentId}
              onChange={(event) => setPickedTournamentId(event.target.value)}
              disabled={!tournaments.length}
              aria-label="Tournament"
              className="h-9 w-full max-w-md cursor-pointer appearance-none truncate rounded-md bg-transparent pl-2 pr-8 text-base font-semibold text-[var(--sb-fg)] outline-none hover:bg-[var(--sb-surface-2)] focus-visible:ring-2 focus-visible:ring-[var(--sb-accent)] [field-sizing:content]"
            >
              {!tournaments.length ? <option value="">{normalized?.tournamentName ?? "Scoreboard"}</option> : null}
              {tournaments.map((item) => (
                <option key={item.tournamentId} value={item.tournamentId ?? ""} className="bg-[var(--sb-surface)]">
                  {item.name ?? "Tournament"}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-2 top-1/2 size-4 -translate-y-1/2 text-[var(--sb-muted)]" />
          </div>
          {effectiveTournamentId ? <StatusBadge status={normalized?.tournamentStatus ?? null} /> : null}

          <div className="ml-auto flex items-center gap-0.5">
            {entryCount ? (
              <div className="relative mr-2 hidden sm:block">
                <Search className="pointer-events-none absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-[var(--sb-muted)]" />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search players"
                  aria-label="Search players"
                  className="h-8 w-40 rounded-md border border-[var(--sb-border)] bg-transparent pl-7 pr-7 text-sm text-[var(--sb-fg)] outline-none placeholder:text-[var(--sb-muted)] focus-visible:ring-2 focus-visible:ring-[var(--sb-accent)] md:w-56"
                />
                {query ? (
                  <button
                    type="button"
                    onClick={() => setQuery("")}
                    aria-label="Clear search"
                    className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-[var(--sb-muted)] hover:text-[var(--sb-fg)]"
                  >
                    <X className="size-3.5" />
                  </button>
                ) : null}
              </div>
            ) : null}
            {normalized?.showGrossNet && entryCount ? (
              <div className="mr-2 inline-flex overflow-hidden rounded-md border border-[var(--sb-border)] text-xs" role="group" aria-label="Rank by">
                {(["auto", "gross", "net"] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => setRankView(v)}
                    aria-pressed={rankView === v}
                    className={cn(
                      "px-2.5 py-1.5 font-medium",
                      rankView === v ? "bg-[var(--sb-fg)] text-[var(--sb-bg)]" : "text-[var(--sb-muted)] hover:bg-[var(--sb-surface-2)]",
                    )}
                    title={v === "auto" ? "Rank the way the tournament is set up" : v === "gross" ? "Rank on gross strokes" : "Rank on net (handicap applied)"}
                  >
                    {v === "auto" ? "Default" : v === "gross" ? "Gross" : "Net"}
                  </button>
                ))}
              </div>
            ) : null}
            {entryCount && hasDivisions ? (
              <button
                type="button"
                onClick={() => setGroupByCategory((on) => !on)}
                aria-pressed={groupByCategory}
                className={cn(
                  "mr-2 rounded-md border border-[var(--sb-border)] px-2.5 py-1.5 text-xs font-medium",
                  groupByCategory ? "bg-[var(--sb-fg)] text-[var(--sb-bg)]" : "text-[var(--sb-muted)] hover:bg-[var(--sb-surface-2)]",
                )}
                title="Group the standings by category"
              >
                By category
              </button>
            ) : null}
            {isFullscreen && entryCount ? (
              <button
                type="button"
                className={ICON_BUTTON}
                onClick={() => setViewOverride(view === "grid" ? "list" : "grid")}
                aria-label={view === "grid" ? "List view" : "Grid view"}
                title={view === "grid" ? "List view" : "Grid view"}
              >
                {view === "grid" ? <List className="size-4" /> : <LayoutGrid className="size-4" />}
              </button>
            ) : null}
            {entryCount && view === "list" ? (
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setFadeTour((on) => !on)}
                  aria-pressed={fadeTour}
                  className={cn(
                    ICON_BUTTON,
                    fadeTour && "bg-[var(--sb-fg)] text-[var(--sb-bg)]",
                  )}
                  aria-label={fadeTour ? "Stop auto-tour" : "Auto-tour"}
                  title={fadeTour ? "Stop auto-tour" : "Auto-tour through scored players"}
                >
                  <Play className="size-4" />
                </button>
                {fadeTour ? (
                  <select
                    value={fadeSeconds}
                    onChange={(e) => setFadeSeconds(Number(e.target.value))}
                    className="h-8 rounded-md border border-[var(--sb-border)] bg-transparent px-1.5 text-xs text-[var(--sb-fg)] outline-none"
                    title="Seconds per page"
                  >
                    {[5, 8, 10, 15, 20, 30].map((s) => (
                      <option key={s} value={s}>{s}s</option>
                    ))}
                  </select>
                ) : null}
              </div>
            ) : null}
            {effectiveTournamentId && entryCount ? (
              <button
                type="button"
                className={ICON_BUTTON}
                disabled={resetMutation.isPending}
                onClick={() =>
                  confirm({
                    title: "Reset scoreboard",
                    description:
                      "This will permanently delete every score, score event and audit log for this tournament. This cannot be undone.",
                    confirmLabel: "Reset all scores",
                    onConfirm: () => resetMutation.mutateAsync(effectiveTournamentId),
                  })
                }
                aria-label="Reset scoreboard"
                title="Reset scoreboard"
              >
                <RotateCcw className={cn("size-4", resetMutation.isPending && "animate-spin")} />
              </button>
            ) : null}
            <button
              type="button"
              className={ICON_BUTTON}
              onClick={() => void httpScoreboardQuery.refetch()}
              disabled={!effectiveTournamentId || httpScoreboardQuery.isFetching}
              aria-label="Refresh"
              title="Refresh"
            >
              <RefreshCw className={cn("size-4", httpScoreboardQuery.isFetching && "animate-spin")} />
            </button>
            <button
              type="button"
              className={ICON_BUTTON}
              onClick={toggleTheme}
              aria-label={isDark ? "Light mode" : "Dark mode"}
              title={isDark ? "Light mode" : "Dark mode"}
            >
              {isDark ? <Sun className="size-4" /> : <Moon className="size-4" />}
            </button>
            <button
              type="button"
              className={ICON_BUTTON}
              onClick={() => setIsFullscreen(!isFullscreen)}
              aria-label={isFullscreen ? "Exit full screen" : "Full screen"}
              title={isFullscreen ? "Exit full screen" : "Full screen"}
            >
              {isFullscreen ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
            </button>
          </div>
        </div>
      </header>

      {entryCount ? (
        <div className="border-b border-[var(--sb-border)] bg-[var(--sb-surface)] px-3 py-2 sm:hidden">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-[var(--sb-muted)]" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search players"
              aria-label="Search players"
              className="h-9 w-full rounded-md border border-[var(--sb-border)] bg-transparent pl-8 pr-3 text-sm text-[var(--sb-fg)] outline-none placeholder:text-[var(--sb-muted)] focus-visible:ring-2 focus-visible:ring-[var(--sb-accent)]"
            />
          </div>
        </div>
      ) : null}

      <main className={cn("mx-auto flex w-full max-w-[1680px] flex-1 flex-col gap-3 px-3 py-4 md:px-6", props.stores && "pb-28")}>
        {metaLabel ? <p className="truncate text-xs capitalize text-[var(--sb-muted)]">{metaLabel}</p> : null}

        {!normalized?.entries.length || (query.trim() && !visibleEntries.length) ? (
          <div className="flex flex-1 items-center justify-center rounded-xl border border-[var(--sb-border)] bg-[var(--sb-surface)] py-16 text-sm text-[var(--sb-muted)]">
            {normalized?.entries.length ? `No player matches "${query.trim()}".` : emptyLabel}
          </div>
        ) : fadeTour && scoredEntries.length > 0 ? (
          <div
            className="transition-opacity duration-500 ease-in-out"
            style={{ opacity: fadeVisible ? 1 : 0 }}
          >
            <div className="mb-2 flex items-center justify-between px-1">
              <span className="text-xs text-[var(--sb-muted)]">
                Showing {fadePage * FADE_PAGE_SIZE + 1}–{Math.min((fadePage + 1) * FADE_PAGE_SIZE, scoredEntries.length)} of {scoredEntries.length} scored
              </span>
              <span className="text-xs text-[var(--sb-muted)]">
                Page {fadePage + 1} / {fadeTotalPages}
              </span>
            </div>
            <div className="overflow-hidden rounded-xl border border-[var(--sb-border)] bg-[var(--sb-surface)]">
              <ScoreboardTable
                tournamentId={normalized.tournamentId}
                entries={scoredEntries.slice(fadePage * FADE_PAGE_SIZE, (fadePage + 1) * FADE_PAGE_SIZE)}
                roundColumns={roundColumns}
                showRounds={showRounds}
                onToggleRounds={toggleRounds}
                showHandicaps={normalized.showHandicaps}
                showGrossNet={normalized.showGrossNet}
                measure={measure}
                onSelect={(entry) => { setTourPaused(false); setOpenPlayer(entry); }}
                compact={false}
                cutlineAfter={null}
              />
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {boardGroups.map((grp) => (
              <div key={grp.label ?? "__all"} className="flex flex-col gap-2">
                {grp.label ? (
                  <h3 className="px-1 text-sm font-semibold text-[var(--sb-fg)]">
                    {grp.label}
                    <span className="ml-1.5 font-normal text-[var(--sb-muted)]">({grp.entries.length})</span>
                  </h3>
                ) : null}
                {view === "grid" ? (
                  <ScoreboardGrid
                    tournamentId={normalized.tournamentId}
                    entries={grp.entries}
                    roundColumns={roundColumns}
                    showRounds={showRounds}
                    onToggleRounds={toggleRounds}
                    showHandicaps={normalized.showHandicaps}
                    showGrossNet={normalized.showGrossNet}
                    measure={measure}
                    onSelect={(entry) => { setTourPaused(false); setOpenPlayer(entry); }}
                  />
                ) : (
                  <div className="overflow-hidden rounded-xl border border-[var(--sb-border)] bg-[var(--sb-surface)]">
                    <ScoreboardTable
                      tournamentId={normalized.tournamentId}
                      entries={grp.entries}
                      roundColumns={roundColumns}
                      showRounds={showRounds}
                      onToggleRounds={toggleRounds}
                      showHandicaps={normalized.showHandicaps}
                      showGrossNet={normalized.showGrossNet}
                      measure={measure}
                      onSelect={(entry) => { setTourPaused(false); setOpenPlayer(entry); }}
                      compact={isFullscreen && entryCount > 28}
                      cutlineAfter={grp.label ? null : (normalized.cutlineActive ? normalized.cutlineQualifiedCount : null)}
                    />
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

      </main>

      {openPlayer ? (
        <PlayerScorecardDialog
          tournamentId={effectiveTournamentId}
          accountId={openPlayer.accountId}
          playerName={openPlayer.playerName}
          showHandicaps={Boolean(normalized?.showHandicaps)}
          onClose={() => setOpenPlayer(null)}
          tour={tour}
        />
      ) : null}

      {props.stores ? (
        <div className="fixed inset-x-0 bottom-0 z-30 border-t border-[var(--sb-border)] bg-[var(--sb-surface)]">
          <div className="mx-auto max-w-[1680px] px-3 py-2 md:px-6"><LiveBoardQr stores={props.stores} tournamentId={effectiveTournamentId} /></div>
        </div>
      ) : null}

      <ConfirmDialog {...dialogProps} busy={resetMutation.isPending} />
    </div>
  );
}
