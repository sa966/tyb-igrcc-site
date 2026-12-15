"use client";

import { useMemo } from "react";

import type { Hole, TeeBox } from "@/api/schemas/course.schema";
import type { Scorecard } from "@/api/schemas/scorecards.schema";
import type { ExtendedLeaderboardEntry } from "@/components/dashboard/leaderboard-standings";
import { cn } from "@/lib/utils";

type ScorecardHoleEntry = Scorecard["holes"] extends Array<infer H> ? H : never;

const parseNumericValue = (value: unknown): number | null => {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
};

const getHoleNumberFromScorecardHole = (hole: ScorecardHoleEntry | undefined): number | null => {
  if (!hole) return null;
  return parseNumericValue((hole as { holeNumber?: number | string | null })?.holeNumber);
};

const getHoleMetric = (
  hole: ScorecardHoleEntry | undefined,
  key: "metresGents" | "metresLadies" | "strokeIndex" | "par",
): number | null => {
  if (!hole) return null;
  return parseNumericValue((hole as Record<string, unknown>)?.[key]);
};

type ScorecardMatrixProps = {
  scorecard?: Scorecard | null;
  holes?: Hole[];
  teeBoxes?: TeeBox[];
  title?: string;
  variant?: "default" | "compact";
  entries?: ExtendedLeaderboardEntry[];
  holeType?: "front_9" | "back_9" | "full_18" | null;
  playersPerGrid?: number;
};

export function ScorecardMatrix({
  scorecard,
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  holes: _holes = [],
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  teeBoxes: _teeBoxes = [],
  title = "Course scorecard",
  variant = "default",
  entries = [],
  holeType = null,
  playersPerGrid = 15,
}: ScorecardMatrixProps) {
  // Use scorecard holes directly from the response
  const scorecardHoles = useMemo(() => {
    const holes = scorecard?.holes;
    if (!holes || holes.length === 0) return [];
    // Sort by holeNumber
    let sorted = [...holes].sort((a, b) => {
      const aNum = typeof a.holeNumber === "number" ? a.holeNumber : Number(a.holeNumber) || 0;
      const bNum = typeof b.holeNumber === "number" ? b.holeNumber : Number(b.holeNumber) || 0;
      return aNum - bNum;
    });
    
    // Filter based on holeType
    if (holeType === "front_9") {
      sorted = sorted.slice(0, 9);
    } else if (holeType === "back_9") {
      sorted = sorted.slice(9, 18);
    }
    // full_18 or null shows all holes
    
    return sorted;
  }, [scorecard?.holes, holeType]);
  
  // Build player score maps
  const playerScores = useMemo(() => {
    const scoreMap: Record<string, Record<number, { score: number | null; net: number | null }>> = {};
    
    entries.forEach((entry) => {
      const playerId = entry.accountId;
      scoreMap[playerId] = {};
      
      // Get front 9 and back 9 data
      const frontNine = entry.frontNine || [];
      const backNine = entry.backNine || [];
      
      // Combine all hole data
      const allHoles = [...frontNine, ...backNine];
      
      allHoles.forEach((hole) => {
        const holeNum = parseNumericValue(hole?.hole);
        if (holeNum === null) return;
        scoreMap[playerId][holeNum] = {
          score: hole?.score ?? null,
          net: hole?.net ?? null,
        };
      });
    });
    
    return scoreMap;
  }, [entries]);

  const holeTypeLabel =
    holeType === "front_9" ? "Front 9" : holeType === "back_9" ? "Back 9" : holeType ? "Full 18" : null;

  if (!scorecard || scorecardHoles.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-card px-4 py-6 text-sm text-muted-foreground">
        Add holes and tee boxes to see the layout.
      </div>
    );
  }

  const holeCount = scorecardHoles.length;
  // Only show OUT/IN columns for full 18 holes
  const includeOutIn = holeCount >= 18 && holeType !== "front_9" && holeType !== "back_9";
  
  // Split into front 9 and back 9 based on holeType
  let front9Holes: typeof scorecardHoles = [];
  let back9Holes: typeof scorecardHoles = [];
  
  if (holeType === "front_9") {
    front9Holes = scorecardHoles;
    back9Holes = [];
  } else if (holeType === "back_9") {
    front9Holes = [];
    back9Holes = scorecardHoles;
  } else {
    // full_18 or null - show all holes
    front9Holes = includeOutIn ? scorecardHoles.slice(0, 9) : scorecardHoles;
    back9Holes = includeOutIn ? scorecardHoles.slice(9, 18) : [];
  }

  // Extract values for each row based on filtered holes
  const front9GentMeters = front9Holes.map((h) => {
    const direct = getHoleMetric(h, "metresGents");
    if (direct !== null) return direct;
    const gentTeeBox = (h?.teeBoxes ?? []).find((tb: TeeBox) =>
      tb?.name?.toLowerCase().includes("gent") || tb?.name?.toLowerCase().includes("mens"),
    );
    return parseNumericValue(gentTeeBox?.meters ?? gentTeeBox?.metres ?? null);
  });
  const back9GentMeters = back9Holes.map((h) => {
    const direct = getHoleMetric(h, "metresGents");
    if (direct !== null) return direct;
    const gentTeeBox = (h?.teeBoxes ?? []).find((tb: TeeBox) =>
      tb?.name?.toLowerCase().includes("gent") || tb?.name?.toLowerCase().includes("mens"),
    );
    return parseNumericValue(gentTeeBox?.meters ?? gentTeeBox?.metres ?? null);
  });
  const front9LadiesMeters = front9Holes.map((h) => {
    const direct = getHoleMetric(h, "metresLadies");
    if (direct !== null) return direct;
    const ladiesTeeBox = (h?.teeBoxes ?? []).find((tb: TeeBox) =>
      tb?.name?.toLowerCase().includes("lady") || tb?.name?.toLowerCase().includes("ladies"),
    );
    return parseNumericValue(ladiesTeeBox?.meters ?? ladiesTeeBox?.metres ?? null);
  });
  const back9LadiesMeters = back9Holes.map((h) => {
    const direct = getHoleMetric(h, "metresLadies");
    if (direct !== null) return direct;
    const ladiesTeeBox = (h?.teeBoxes ?? []).find((tb: TeeBox) =>
      tb?.name?.toLowerCase().includes("lady") || tb?.name?.toLowerCase().includes("ladies"),
    );
    return parseNumericValue(ladiesTeeBox?.meters ?? ladiesTeeBox?.metres ?? null);
  });
  const front9StrokeIndex = front9Holes.map((h) => getHoleMetric(h, "strokeIndex"));
  const back9StrokeIndex = back9Holes.map((h) => getHoleMetric(h, "strokeIndex"));
  const front9Par = front9Holes.map((h) => getHoleMetric(h, "par"));
  const back9Par = back9Holes.map((h) => getHoleMetric(h, "par"));
  
  // For non-split display (single 9 holes)
  const allGentMeters = [...front9GentMeters, ...back9GentMeters];
  const allLadiesMeters = [...front9LadiesMeters, ...back9LadiesMeters];
  const allStrokeIndex = [...front9StrokeIndex, ...back9StrokeIndex];
  const allPar = [...front9Par, ...back9Par];

  // Calculate totals
  const sumValues = (values: Array<number | null>): number | null => {
    const sum = values.reduce<number>((acc, value) => (value != null ? acc + value : acc), 0);
    return sum === 0 ? null : sum;
  };

  const formatDistance = (value: number | null): string => {
    if (value == null) return "—";
    return `${Math.round(value)}`;
  };

  const formatPlain = (value: number | null): string => {
    if (value == null) return "—";
    return String(value);
  };

  const entryGroups =
    entries.length > 0
      ? Array.from(
          {
            length: Math.ceil(entries.length / Math.max(playersPerGrid, 1)),
          },
          (_, index) =>
            entries.slice(
              index * Math.max(playersPerGrid, 1),
              (index + 1) * Math.max(playersPerGrid, 1),
            ),
        )
      : [[]];

  return (
    <div className="space-y-4">
      {entryGroups.map((entryGroup, groupIndex) => (
        <div
          key={`scorecard-grid-${groupIndex}`}
          className={cn(
            "overflow-hidden rounded-lg border border-border bg-card",
          )}
        >
          {title ? (
            <div className="border-b border-border bg-muted px-5 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-[11px] font-semibold text-muted-foreground">
                    {title}
                  </p>
                  <p className="text-base font-semibold text-foreground">
                    {scorecard?.name ?? "Live course layout"}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {entryGroups.length > 1 ? (
                    <span className="rounded-full border border-primary/15 bg-card px-3 py-1 text-[11px] font-semibold text-primary">
                      Players {groupIndex * Math.max(playersPerGrid, 1) + 1}
                      -
                      {Math.min(
                        (groupIndex + 1) * Math.max(playersPerGrid, 1),
                        entries.length,
                      )}
                    </span>
                  ) : null}
                  {holeTypeLabel ? (
                    <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-[11px] font-semibold text-emerald-700">
                      {holeTypeLabel}
                    </span>
                  ) : null}
                </div>
              </div>
            </div>
          ) : null}
          <div className="w-full overflow-x-auto">
            <table
              className={cn(
                "w-full min-w-[1100px] border-collapse text-sm text-foreground",
                variant === "compact" && "text-xs",
              )}
            >
              <thead>
                <tr className="bg-muted text-[11px] uppercase tracking-wide text-muted-foreground">
                  <th className="px-3 py-2 text-left font-semibold">Hole</th>
                  {front9Holes.length > 0 && front9Holes.map((hole, idx) => (
                    <th key={hole.id ?? hole.holeId ?? idx} className="px-2 py-2 text-center font-semibold">
                      {hole.holeNumber ?? "—"}
                    </th>
                  ))}
                  {includeOutIn && front9Holes.length > 0 && <th className="px-2 py-2 text-center font-semibold">OUT</th>}
                  {back9Holes.length > 0 && back9Holes.map((hole, idx) => (
                    <th key={hole.id ?? hole.holeId ?? idx} className="px-2 py-2 text-center font-semibold">
                      {hole.holeNumber ?? "—"}
                    </th>
                  ))}
                  {includeOutIn && back9Holes.length > 0 && <th className="px-2 py-2 text-center font-semibold">IN</th>}
                  <th className="px-2 py-2 text-center font-semibold">Total</th>
                </tr>
              </thead>
              <tbody>
            {/* Row 1: Gent Meters (Yellow background) */}
            <tr className="border-t border-border bg-amber-500/30">
              <td className="px-3 py-2 font-semibold">Gent Meters</td>
              {includeOutIn ? (
                <>
                  {front9GentMeters.map((meters, idx) => (
                    <td key={`gent-front-${idx}`} className="px-2 py-2 text-center">
                      {formatDistance(meters)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues(front9GentMeters))}
                  </td>
                  {back9GentMeters.map((meters, idx) => (
                    <td key={`gent-back-${idx}`} className="px-2 py-2 text-center">
                      {formatDistance(meters)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues(back9GentMeters))}
                  </td>
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues([...front9GentMeters, ...back9GentMeters]))}
                  </td>
                </>
              ) : (
                <>
                  {allGentMeters.map((meters, idx) => (
                    <td key={`gent-${idx}`} className="px-2 py-2 text-center">
                      {formatDistance(meters)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues(allGentMeters))}
                  </td>
                </>
              )}
            </tr>

            {/* Row 2: Ladies Meters (Red background) */}
            <tr className="border-t border-border bg-red-600/30">
              <td className="px-3 py-2 font-semibold">Ladies Meters</td>
              {includeOutIn ? (
                <>
                  {front9LadiesMeters.map((meters, idx) => (
                    <td key={`ladies-front-${idx}`} className="px-2 py-2 text-center">
                      {formatDistance(meters)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues(front9LadiesMeters))}
                  </td>
                  {back9LadiesMeters.map((meters, idx) => (
                    <td key={`ladies-back-${idx}`} className="px-2 py-2 text-center">
                      {formatDistance(meters)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues(back9LadiesMeters))}
                  </td>
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues([...front9LadiesMeters, ...back9LadiesMeters]))}
                  </td>
                </>
              ) : (
                <>
                  {allLadiesMeters.map((meters, idx) => (
                    <td key={`ladies-${idx}`} className="px-2 py-2 text-center">
                      {formatDistance(meters)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatDistance(sumValues(allLadiesMeters))}
                  </td>
                </>
              )}
            </tr>

            {/* Row 3: Stroke Index (Green background) */}
            <tr className="border-t border-border bg-emerald-600/30">
              <td className="px-3 py-2 font-semibold">Stroke Index</td>
              {includeOutIn ? (
                <>
                  {front9StrokeIndex.map((si, idx) => (
                    <td key={`si-front-${idx}`} className="px-2 py-2 text-center">
                      {formatPlain(si)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center">—</td>
                  {back9StrokeIndex.map((si, idx) => (
                    <td key={`si-back-${idx}`} className="px-2 py-2 text-center">
                      {formatPlain(si)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center">—</td>
                  <td className="px-2 py-2 text-center">—</td>
                </>
              ) : (
                <>
                  {allStrokeIndex.map((si, idx) => (
                    <td key={`si-${idx}`} className="px-2 py-2 text-center">
                      {formatPlain(si)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center">—</td>
                </>
              )}
            </tr>

            {/* Player score rows */}
            {entryGroup.length > 0 ? (
              entryGroup.map((entry) => {
                const playerScoresForHoles = playerScores[entry.accountId] || {};
                const displayName = entry.firstName || entry.lastName
                  ? `${entry.firstName ?? ""} ${entry.lastName ?? ""}`.trim()
                  : entry.username;
                
                // Calculate totals
                const allHoles = includeOutIn ? [...front9Holes, ...back9Holes] : scorecardHoles;
                const scores = allHoles.map((hole) => {
                  const holeNumber = getHoleNumberFromScorecardHole(hole);
                  if (holeNumber === null) return null;
                  return playerScoresForHoles[holeNumber]?.score ?? null;
                });
                const front9Scores = includeOutIn ? scores.slice(0, 9) : holeType === "front_9" ? scores : [];
                const back9Scores = includeOutIn ? scores.slice(9) : holeType === "back_9" ? scores : [];
                
                const front9Total = sumValues(front9Scores);
                const back9Total = sumValues(back9Scores);
                const totalScore = sumValues(scores);
                
                return (
                  <tr key={`player-${entry.accountId}`} className="border-t border-border bg-card">
                    <td className="px-3 py-2 text-xs font-semibold text-foreground">
                      {displayName}
                    </td>
                    {includeOutIn ? (
                      <>
                        {front9Holes.map((hole, idx) => {
                          const holeNumber = getHoleNumberFromScorecardHole(hole);
                          const score = holeNumber === null ? null : playerScoresForHoles[holeNumber]?.score ?? null;
                          return (
                            <td key={`score-front-${idx}`} className="px-2 py-2 text-center font-semibold text-foreground">
                              {score !== null ? score : "—"}
                            </td>
                          );
                        })}
                        <td className="px-2 py-2 text-center font-semibold text-foreground">
                          {front9Total !== null ? front9Total : "—"}
                        </td>
                        {back9Holes.map((hole, idx) => {
                          const holeNumber = getHoleNumberFromScorecardHole(hole);
                          const score = holeNumber === null ? null : playerScoresForHoles[holeNumber]?.score ?? null;
                          return (
                            <td key={`score-back-${idx}`} className="px-2 py-2 text-center font-semibold text-foreground">
                              {score !== null ? score : "—"}
                            </td>
                          );
                        })}
                        <td className="px-2 py-2 text-center font-semibold text-foreground">
                          {back9Total !== null ? back9Total : "—"}
                        </td>
                        <td className="px-2 py-2 text-center font-semibold text-foreground">
                          {totalScore !== null ? totalScore : "—"}
                        </td>
                      </>
                    ) : (
                      <>
                        {scorecardHoles.map((hole, idx) => {
                          const holeNumber = getHoleNumberFromScorecardHole(hole);
                          const score = holeNumber === null ? null : playerScoresForHoles[holeNumber]?.score ?? null;
                          return (
                            <td key={`score-${idx}`} className="px-2 py-2 text-center font-semibold text-foreground">
                              {score !== null ? score : "—"}
                            </td>
                          );
                        })}
                        <td className="px-2 py-2 text-center font-semibold text-foreground">
                          {totalScore !== null ? totalScore : "—"}
                        </td>
                      </>
                    )}
                  </tr>
                );
              })
            ) : (
              // Empty rows if no entries
              [1, 2, 3, 4].map((rowNum) => (
                <tr key={`empty-${rowNum}`} className="border-t border-border bg-card">
                  <td className="px-3 py-2 text-muted-foreground text-xs italic">Score {rowNum}</td>
                  {includeOutIn ? (
                    <>
                      {front9Holes.map((_, idx) => (
                        <td key={`empty-${rowNum}-front-${idx}`} className="px-2 py-2 text-center text-primary/20">
                          —
                        </td>
                      ))}
                      <td className="px-2 py-2 text-center text-primary/20">—</td>
                      {back9Holes.map((_, idx) => (
                        <td key={`empty-${rowNum}-back-${idx}`} className="px-2 py-2 text-center text-primary/20">
                          —
                        </td>
                      ))}
                      <td className="px-2 py-2 text-center text-primary/20">—</td>
                      <td className="px-2 py-2 text-center text-primary/20">—</td>
                    </>
                  ) : (
                    <>
                      {scorecardHoles.map((_, idx) => (
                        <td key={`empty-${rowNum}-${idx}`} className="px-2 py-2 text-center text-primary/20">
                          —
                        </td>
                      ))}
                      <td className="px-2 py-2 text-center text-primary/20">—</td>
                    </>
                  )}
                </tr>
              ))
            )}

            {/* Row 7: Par */}
            <tr className="border-t-2 border-primary/30 bg-muted">
              <td className="px-3 py-2 font-semibold">Par</td>
              {includeOutIn ? (
                <>
                  {front9Par.map((p, idx) => (
                    <td key={`par-front-${idx}`} className="px-2 py-2 text-center font-semibold">
                      {formatPlain(p)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatPlain(sumValues(front9Par))}
                  </td>
                  {back9Par.map((p, idx) => (
                    <td key={`par-back-${idx}`} className="px-2 py-2 text-center font-semibold">
                      {formatPlain(p)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatPlain(sumValues(back9Par))}
                  </td>
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatPlain(sumValues([...front9Par, ...back9Par]))}
                  </td>
                </>
              ) : (
                <>
                  {allPar.map((p, idx) => (
                    <td key={`par-${idx}`} className="px-2 py-2 text-center font-semibold">
                      {formatPlain(p)}
                    </td>
                  ))}
                  <td className="px-2 py-2 text-center font-semibold">
                    {formatPlain(sumValues(allPar))}
                  </td>
                </>
              )}
            </tr>

              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}
