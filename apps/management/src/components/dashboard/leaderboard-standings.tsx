function formatOrdinal(position: number | undefined): string {
  if (!position || position <= 0) return "#";
  const suffixes = ["th", "st", "nd", "rd"];
  const v = position % 100;
  const suffix = suffixes[(v - 20) % 10] || suffixes[v] || suffixes[0];
  return `#${position}${suffix}`;
}
import { format } from "date-fns";
import { AnimatePresence, motion } from "framer-motion";
import Lottie from "lottie-react";

import type { DashboardLeaderboardEntry } from "@/api/agents/dashboard";
import { cn } from "@/lib/utils";
import trophyAnimation from "@/assets/animation/trophy.json";

export type ExtendedLeaderboardEntry = DashboardLeaderboardEntry & {
  frontNine?: HoleStat[];
  backNine?: HoleStat[];
  profileImageUrl?: string | null;
  holeType?: string | null;
  positionDisplay?: string | null;
  thru?: number | null;
  thruDisplay?: string | null;
};

export type HoleStat = {
  hole: number;
  handicap?: number | null;
  par?: number | null;
  score?: number | null;
  net?: number | null;
};

type LeaderboardStandingsTableProps = {
  entries: ExtendedLeaderboardEntry[];
  limit?: number;
  dense?: boolean;
  className?: string;
  compact?: boolean;
};

export function LeaderboardStandingsTable({
  entries,
  limit,
  dense = false,
  className,
  compact = false,
}: LeaderboardStandingsTableProps) {
  const sliced = typeof limit === "number" ? entries.slice(0, limit) : entries;
  const tableColumnClass =
    sliced.length > 1 && !compact ? "table-fixed" : "table-auto";

  return (
    <div
      className={cn(
        "overflow-hidden rounded-lg border border-border bg-card",
        className,
      )}
    >
      <table
        className={cn(
          "w-full border-collapse text-xs text-foreground",
          tableColumnClass,
        )}
      >
        <thead>
          <tr className="bg-muted text-[11px] uppercase text-muted-foreground">
            <th className="w-[10px] py-2 pl-4 pr-2 text-left">Pos</th>
            <th
              className={cn(
                "px-2 text-left",
                compact ? "w-[300px]" : "w-[180px]",
              )}
            >
              Player
            </th>
            <th
              className={cn(
                "px-2 text-right",
                compact ? "w-[80px]" : "w-[140px]",
              )}
            >
              Score
            </th>
            <th
              className={cn(
                "px-2 text-right",
                compact ? "w-[100px]" : "w-[140px]",
              )}
            >
              To Par
            </th>
            <th
              className={cn(
                "px-4 text-right",
                compact ? "w-[80px]" : "w-[110px]",
              )}
            >
              Thru
            </th>
          </tr>
        </thead>
        <tbody>
          {sliced.length === 0 ? (
            <tr>
              <td
                colSpan={5}
                className="px-4 py-6 text-center text-xs text-muted-foreground"
              >
                No live leaderboard yet.
              </td>
            </tr>
          ) : (
            <AnimatePresence initial={false}>
              {sliced.map((entry) => {
                const displayName =
                  entry.firstName || entry.lastName
                    ? `${entry.firstName ?? ""} ${entry.lastName ?? ""}`.trim()
                    : entry.username;

                const thru = entry.thruDisplay;
                let updatedAtDisplay = "—";
                if (entry.lastUpdated) {
                  const parsed = new Date(entry.lastUpdated);
                  if (!Number.isNaN(parsed.getTime())) {
                    updatedAtDisplay = format(parsed, "MMM d, h:mmaaa");
                  }
                }

                return (
                  <motion.tr
                    key={`${entry.tournamentId ?? entry.roundId}-${entry.accountId}`}
                    className="border-t border-border text-[13px] text-foreground"
                    layout
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -8 }}
                    transition={{ duration: 0.2, ease: "easeOut" }}
                  >
                    <td className="py-3 pl-4 pr-2 font-semibold">
                      {entry.positionDisplay}
                    </td>
                    <td className="px-2">
                      <div className="flex py-2 items-center gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full border border-border bg-muted">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={entry.profileImageUrl || "/user-icon.png"}
                            alt={displayName}
                            className="h-full w-full object-cover"
                            loading="lazy"
                          />
                        </div>
                        <div className="w-full flex items-center gap-3">
                          <p className=" font-medium text-sm text-foreground">
                            {displayName}
                          </p>
                        </div>
                        <div className="w-full">
                          <div className="text-[11px] text-muted-foreground">
                            {updatedAtDisplay === "—"
                              ? "Live update"
                              : `Updated ${updatedAtDisplay}`}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="px-2 text-right font-semibold">
                      {entry.totalStrokes}
                    </td>
                    <td
                      className={cn(
                        "px-2 text-right font-semibold",
                        entry.scoreToPar < 0
                          ? "text-emerald-600"
                          : entry.scoreToPar > 0
                            ? "text-rose-600"
                            : "",
                      )}
                    >
                      {entry.scoreToPar > 0
                        ? `+${entry.scoreToPar}`
                        : entry.scoreToPar}
                    </td>
                    <td className="px-4 text-right text-sm text-muted-foreground">
                      {thru}
                    </td>
                  </motion.tr>
                );
              })}
            </AnimatePresence>
          )}
        </tbody>
      </table>
      {!dense && sliced.length > 0 ? (
        <div className="border-t border-border bg-muted px-4 py-3 text-[11px] text-muted-foreground">
          Updated in real time
        </div>
      ) : null}
    </div>
  );
}

type LeaderboardHoleBreakdownProps = {
  entry: ExtendedLeaderboardEntry | undefined;
};

export function LeaderboardHoleBreakdown({
  entry,
}: LeaderboardHoleBreakdownProps) {
  if (!entry) {
    return null;
  }

  return <LeaderboardHoleBreakdownGrid entries={[entry]} />;
}

type LeaderboardHoleBreakdownGridProps = {
  entries: ExtendedLeaderboardEntry[];
};

export function LeaderboardHoleBreakdownGrid({
  entries,
}: LeaderboardHoleBreakdownGridProps) {
  if (!entries.length) return null;

  const gridCols =
    entries.length <= 1
      ? "lg:grid-cols-1"
      : "md:grid-cols-1 lg:grid-cols-2";

  const isRoundCompleted = entries.every((entry) => entry.isComplete);
  const topEntry = entries[0];
  const topPlayerName =
    topEntry && (topEntry.firstName || topEntry.lastName)
      ? `${topEntry.firstName ?? ""} ${topEntry.lastName ?? ""}`.trim()
      : topEntry?.username;

  return (
    <div className="space-y-6">
      {isRoundCompleted ? (
        <div className="flex flex-col items-center gap-2 text-center">
          <Lottie
            animationData={trophyAnimation}
            loop={false}
            autoplay
            style={{ height: 140, width: 140 }}
          />
          {topPlayerName ? (
            <div>
              <p className="text-lg font-semibold text-foreground">
                {topPlayerName}
              </p>
              <p className="text-sm font-medium text-muted-foreground">
                Champion of the round
              </p>
            </div>
          ) : null}
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold text-muted-foreground">
            Hole-by-hole scorecards
          </p>
          <p className="text-sm text-foreground">
            Every player in the round
          </p>
        </div>
        <div className="rounded-full border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-[11px] font-semibold text-emerald-600">
          Streaming feed
        </div>
      </div>

      <motion.div
        className={cn(
          "grid gap-6",
          gridCols,
        )}
        layout
      >
        <AnimatePresence initial={false}>
          {entries.map((entry) => {
            const frontRows = buildHoleRows(entry, "front");
            const backRows = buildHoleRows(entry, "back");

            const hasBreakdown =
              frontRows.some(
                (row) =>
                  row.handicap !== null ||
                  row.par !== null ||
                  row.score !== null ||
                  row.net !== null,
              ) ||
              backRows.some(
                (row) =>
                  row.handicap !== null ||
                  row.par !== null ||
                  row.score !== null ||
                  row.net !== null,
              );

            // const holeType = entry.holeType ?? deriveHoleType(entry, frontRows, backRows);
            const frontHasData = hasHoleData(frontRows);
            const backHasData = hasHoleData(backRows);

            const parTotal = entry.totalStrokes - entry.scoreToPar;
            const name =
              entry.firstName || entry.lastName
                ? `${entry.firstName ?? ""} ${entry.lastName ?? ""}`.trim()
                : entry.username;
            const scoreToParLabel =
              entry.scoreToPar > 0
                ? `+${entry.scoreToPar}`
                : entry.scoreToPar === 0
                  ? "E"
                  : entry.scoreToPar;

            return (
              <motion.div
                key={`${entry.roundId}-${entry.accountId}`}
                className="space-y-4 rounded-lg border border-border bg-card p-5"
                layout
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -12 }}
                transition={{ duration: 0.25, ease: "easeOut" }}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full border border-border bg-muted">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={entry.profileImageUrl || "/user-icon.png"}
                        alt={name}
                        className="h-full w-full object-cover"
                        loading="lazy"
                      />
                    </div>
                    <div className="flex flex-col gap-2">
                      <div className="flex items-center gap-3">
                        <p className="text-xs font-semibold text-muted-foreground">
                          Player {entry.position}
                        </p>
                        {entry.isComplete ? (
                          <div className="flex items-center gap-2 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-sm font-semibold text-foreground">
                            <span className="uppercase">
                              {formatOrdinal(entry.position)}
                            </span>
                          </div>
                        ) : null}
                      </div>
                      <p className="text-xl font-semibold text-foreground">
                        {name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Total strokes {entry.totalStrokes} • To Par{" "}
                        {scoreToParLabel}
                      </p>
                      {entry.lastUpdated ? (
                        <p className="text-[11px] text-muted-foreground">
                          Updated {formatLastUpdated(entry.lastUpdated)}
                        </p>
                      ) : null}
                    </div>
                  </div>
                </div>
                <div className="grid gap-4 xl:grid-cols-2">
                  {renderHoleTable("Front 9 (Out)", frontRows, !frontHasData)}
                  {renderHoleTable("Back 9 (In)", backRows, !backHasData)}
                </div>

                <div className="rounded-lg border border-border bg-muted px-4 py-3 text-xs text-muted-foreground">
                  {!hasBreakdown ? (
                    <p>
                      No hole scores yet for this player.
                    </p>
                  ) : (
                    <div className="flex flex-wrap gap-6 text-sm text-foreground">
                      <span>Total strokes: {entry.totalStrokes}</span>
                      <span>Course par (estimated): {parTotal}</span>
                      <span>Aggregate to par: {scoreToParLabel}</span>
                    </div>
                  )}
                </div>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </motion.div>
    </div>
  );
}

function renderHoleTable(label: string, rows: HoleStat[], muted = false) {
  const totals = rows.reduce(
    (acc, row) => {
      if (row.par !== null && row.par !== undefined) {
        acc.par += row.par;
        acc.parCount += 1;
      }
      if (row.score !== null && row.score !== undefined) {
        acc.score += row.score;
        acc.scoreCount += 1;
      }
      if (row.net !== null && row.net !== undefined) {
        acc.net += row.net;
        acc.netCount += 1;
      }
      return acc;
    },
    {
      par: 0,
      score: 0,
      net: 0,
      parCount: 0,
      scoreCount: 0,
      netCount: 0,
    },
  );

  const totalLabel = label.toLowerCase().includes("front")
    ? "Out total"
    : "In total";

  return (
    <div
      className={cn(
        "overflow-hidden rounded-lg border border-border bg-card transition-opacity",
        muted ? "opacity-45 grayscale" : "opacity-100",
      )}
    >
      <div className="border-b border-border bg-muted px-3 py-2 text-[11px] font-semibold text-muted-foreground">
        {label}
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full w-full table-fixed border-collapse text-[11px] text-foreground">
          <thead>
            <tr className="bg-card text-muted-foreground">
              <th className="w-[58px] px-2 py-2 text-left">Hole</th>
              <th className="w-[58px] px-2 py-2 text-left">Par</th>
              <th className="w-[72px] px-2 py-2 text-left text-foreground">
                Score
              </th>
              <th className="w-[72px] px-2 py-2 text-left text-emerald-700">
                Net
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.hole} className="border-t border-border">
                <td className="px-2 py-1.5 font-medium">{row.hole}</td>
                <td className="px-2 py-1.5">{formatCell(row.par)}</td>
                <td className="px-2 py-1.5 font-semibold text-foreground">
                  {renderScoreCell(row.score)}
                </td>
                <td
                  className={`px-2 py-1.5 font-semibold ${getNetColor(row.net)}`}
                >
                  {renderNetCell(row.net)}
                </td>
              </tr>
            ))}
            <tr className="border-t border-border bg-muted font-semibold text-foreground">
              <td className="px-2 py-1.5 uppercase text-[11px]">
                {totalLabel}
              </td>
              <td className="px-2 py-1.5">
                {totals.parCount ? totals.par : "—"}
              </td>
              <td className="px-2 py-1.5">
                {totals.scoreCount ? totals.score : "—"}
              </td>
              <td className="px-2 py-1.5">
                {totals.netCount ? totals.net : "—"}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

function buildHoleRows(
  entry: ExtendedLeaderboardEntry,
  segment: "front" | "back",
): HoleStat[] {
  const source = segment === "front" ? entry.frontNine : entry.backNine;

  if (Array.isArray(source) && source.length) {
    return source.map((row, index) => ({
      hole:
        segment === "front"
          ? (row.hole ?? index + 1)
          : (row.hole ?? index + 10),
      handicap: row.handicap,
      par: row.par,
      score: row.score,
      net: row.net,
    }));
  }

  const startHole = segment === "front" ? 1 : 10;
  return Array.from({ length: 9 }, (_, index) => ({
    hole: startHole + index,
    handicap: null,
    par: null,
    score: null,
    net: null,
  }));
}

function formatCell(value: number | null | undefined) {
  if (value === null || value === undefined) {
    return "—";
  }
  return value;
}

function renderScoreCell(value: number | null | undefined) {
  if (value === null || value === undefined) return "—";
  return value;
}

function renderNetCell(value: number | null | undefined) {
  if (value === null || value === undefined) return "—";
  return value > 0 ? `+${value}` : value === 0 ? "E" : value;
}

function getNetColor(value: number | null | undefined) {
  if (value === null || value === undefined) return "text-foreground";
  if (value < 0) return "text-emerald-600";
  if (value > 0) return "text-rose-600";
  return "text-foreground";
}

function hasHoleData(rows: HoleStat[]) {
  return rows.some(
    (row) =>
      row.par !== null ||
      row.score !== null ||
      row.net !== null ||
      row.handicap !== null,
  );
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars
function _deriveHoleType(
  entry: ExtendedLeaderboardEntry,
  frontRows: HoleStat[],
  backRows: HoleStat[],
): "front_9" | "back_9" | "full_18" {
  if (
    entry.holeType === "front_9" ||
    entry.holeType === "back_9" ||
    entry.holeType === "full_18"
  ) {
    return entry.holeType;
  }

  const frontHasData = hasHoleData(frontRows);
  const backHasData = hasHoleData(backRows);

  if (frontHasData && backHasData) return "full_18";
  if (frontHasData) return "front_9";
  if (backHasData) return "back_9";
  return "full_18";
}

function formatLastUpdated(value: string | null | undefined) {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "—";
  return format(parsed, "MMM d, h:mmaaa");
}
