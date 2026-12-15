"use client";

import { useEffect, useMemo, useState, type ReactElement } from "react";
import { createPortal } from "react-dom";
import type React from "react";
import Image from "next/image";
import { ChevronLeft, ChevronRight, Clock, Pause, Play, RotateCcw, Trash2, X } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";

import type { PlayerScorecardHole, PlayerScorecardRound } from "@/api/agents/scoreboard";
import { getPublicPlayerScorecard } from "@/api/agents/scoreboard";
import { usePublicPlayerScorecard } from "@/hooks/api/use-scoreboard";
import { cn } from "@/lib/utils";

const CLUB_TZ = "Africa/Lagos";

/** Maps the scoreboard's colour variables onto the admin theme. */
const ADMIN_THEME = {
  "--sb-bg": "var(--background)",
  "--sb-surface": "var(--card)",
  "--sb-surface-2": "var(--muted)",
  "--sb-border": "var(--border)",
  "--sb-fg": "var(--foreground)",
  "--sb-muted": "var(--muted-foreground)",
} as React.CSSProperties;

function timeLabel(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: CLUB_TZ });
  const day = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: CLUB_TZ });
  const today = new Date().toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: CLUB_TZ });
  return day === today ? time : `${day}, ${time}`;
}

function toPar(strokes: number, par?: number | null): string {
  if (!par) return "";
  const v = strokes - par;
  return v === 0 ? "E" : v > 0 ? `+${v}` : String(v);
}

function ordinal(n: number): string {
  return n === 1 ? "1st" : n === 10 ? "10th" : `${n}th`;
}

/**
 * The mark a paper scorecard uses: a circle for a birdie (double for an eagle or
 * better), a square for a bogey (double for a double bogey or worse), plain for par.
 */
function markClass(strokes: number, par?: number | null): string {
  if (!par) return "";
  const d = strokes - par;
  if (d <= -2) return "rounded-full border border-current ring-1 ring-current ring-offset-2 ring-offset-[var(--sb-surface)]";
  if (d === -1) return "rounded-full border border-current";
  if (d === 1) return "border border-current";
  if (d >= 2) return "border border-current ring-1 ring-current ring-offset-2 ring-offset-[var(--sb-surface)]";
  return "";
}

function markColor(strokes: number, par?: number | null): string {
  if (!par) return "";
  const d = strokes - par;
  return d < 0 ? "text-emerald-600 dark:text-emerald-400" : d > 0 ? "text-red-600 dark:text-red-400" : "";
}

const sum = (xs: Array<number | null | undefined>): number | null => {
  const v = xs.filter((x): x is number => typeof x === "number");
  return v.length ? v.reduce((a, b) => a + b, 0) : null;
};

/** One nine of the card: Hole / Par / SI / Score / Net rows with an OUT or IN total. */
function CardNine(props: { label: "OUT" | "IN"; holes: PlayerScorecardHole[]; hasHcp: boolean; startHole: number }): ReactElement {
  const { label, holes, hasHcp, startHole } = props;
  const played = holes.filter((h) => h.strokes != null);
  const parAll = sum(holes.map((h) => h.par));
  const gross = sum(played.map((h) => h.strokes));
  const net = hasHcp ? sum(played.map((h) => h.net)) : null;
  const th = "w-[27px] min-w-[27px] px-0 py-1.5 text-center tabular-nums sm:w-[34px] sm:min-w-[34px] sm:px-0.5";
  const rowLabel = "sticky left-0 z-10 bg-[var(--sb-surface)] px-1.5 py-1.5 text-left text-[9px] font-semibold uppercase tracking-wide text-[var(--sb-muted)] sm:px-2 sm:text-[10px]";
  return (
    <div className="overflow-x-auto rounded-lg border border-[var(--sb-border)]">
      <table className="w-full table-fixed border-collapse text-sm sm:table-auto">
        <tbody>
          <tr className="bg-[#123524] text-white">
            <td className="sticky left-0 z-10 bg-[#123524] px-1.5 py-1.5 text-left text-[9px] font-semibold uppercase tracking-wide sm:px-2 sm:text-[10px]">Hole</td>
            {holes.map((h) => (
              <td key={h.hole_number} className={cn(th, "relative text-[13px] font-bold")}>
                {h.hole_number}
                {h.hole_number === startHole ? <span className="absolute inset-x-0 top-0 text-[7px] font-semibold uppercase leading-none text-[#E0B355]">start</span> : null}
              </td>
            ))}
            <td className={cn(th, "w-[36px] min-w-[36px] bg-[#0c2519] text-[10px] font-bold sm:w-[44px] sm:min-w-[44px] sm:text-[11px]")}>{label}</td>
          </tr>
          <tr className="border-b border-[var(--sb-border)]">
            <td className={rowLabel}>Par</td>
            {holes.map((h) => <td key={h.hole_number} className={cn(th, "text-[var(--sb-muted)]")}>{h.par ?? "—"}</td>)}
            <td className={cn(th, "bg-[var(--sb-surface-2)] font-semibold")}>{parAll ?? "—"}</td>
          </tr>
          <tr className="border-b border-[var(--sb-border)]">
            <td className={rowLabel}>SI</td>
            {holes.map((h) => <td key={h.hole_number} className={cn(th, "text-[11px] text-[var(--sb-muted)]")}>{h.stroke_index ?? "—"}</td>)}
            <td className={cn(th, "bg-[var(--sb-surface-2)]")} />
          </tr>
          <tr className="border-b border-[var(--sb-border)]">
            <td className={cn(rowLabel, "text-[var(--sb-fg)]")}>Score</td>
            {holes.map((h) => (
              <td key={h.hole_number} className={cn(th, "py-2")}>
                {h.strokes == null ? (
                  <span className="text-[var(--sb-muted)]/50">·</span>
                ) : (
                  <span className={cn("inline-flex size-[22px] items-center justify-center text-[13px] font-bold sm:size-6 sm:text-[15px]", markClass(h.strokes, h.par), markColor(h.strokes, h.par))}>{h.strokes}</span>
                )}
              </td>
            ))}
            <td className={cn(th, "bg-[var(--sb-surface-2)] text-[15px] font-bold")}>{gross ?? "—"}</td>
          </tr>
          {hasHcp ? (
            <tr>
              <td className={rowLabel}>Net</td>
              {holes.map((h) => <td key={h.hole_number} className={cn(th, "text-[var(--sb-muted)]")}>{h.strokes == null ? "" : (h.net ?? "")}</td>)}
              <td className={cn(th, "bg-[var(--sb-surface-2)] font-semibold")}>{net ?? "—"}</td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </div>
  );
}

/** The auto-tour through the top of the board: shown as a "next up" strip with a progress line. */
export type ScorecardTour = {
  /** Place in the tour, 1-based, and how many players it covers. */
  index: number;
  total: number;
  /** Time on each card; the progress line fills over exactly this long. */
  intervalMs: number;
  paused: boolean;
  onTogglePause: () => void;
  onPrev?: () => void;
  /** Absent on the last card: the tour ends there. */
  onNext?: () => void;
  onRestart: () => void;
  /** Who is next, for the preview. */
  next?: { accountId: string; name: string; position: string; toPar: string; thru: string };
};

/**
 * A player's score card, laid out like the paper one: the front nine and back nine
 * with par, stroke index, score (circled birdies, boxed bogeys) and net, then OUT,
 * IN and total. Below it, the entries in the order the group played them (a group that
 * teed off from the 10th goes 10 to 18, then 1 to 9) with when each score was recorded
 * and by which marshal, and which holes are still pending and who is assigned to them.
 */
export function PlayerScorecardDialog(props: {
  tournamentId: string;
  accountId: string;
  /** The draw / scoreboard name, so the dialog title matches what marshals see. */
  playerName: string;
  showHandicaps: boolean;
  onClose: () => void;
  /** Admin only: when given, each scored hole gets a Remove button. */
  onRemove?: (roundId: string, holeNumber: number) => Promise<void>;
  /** Use the admin's own colours instead of the scoreboard theme (the dialog sits outside the scoreboard). */
  adminTheme?: boolean;
  /** Scoreboard only: step through the top players automatically. */
  tour?: ScorecardTour;
}): ReactElement {
  const { tournamentId, accountId, playerName, showHandicaps, onClose, onRemove, adminTheme, tour } = props;
  const query = usePublicPlayerScorecard(tournamentId, accountId);
  const queryClient = useQueryClient();
  const nextId = tour?.next?.accountId;
  const [touchX, setTouchX] = useState<number | null>(null);

  // Load the next player's card while this one is showing, so the swipe is instant.
  useEffect(() => {
    if (!nextId) return;
    void queryClient.prefetchQuery({
      queryKey: ["public", "scoreboard", tournamentId, "player", nextId],
      queryFn: () => getPublicPlayerScorecard(tournamentId, nextId),
    });
  }, [nextId, tournamentId, queryClient]);
  const [roundIdx, setRoundIdx] = useState(0);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const data = query.data;
  const round: PlayerScorecardRound | undefined = data?.rounds[Math.min(roundIdx, (data?.rounds.length ?? 1) - 1)];
  const hasHcp = Boolean(data?.player.has_handicap);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowRight") tour?.onNext?.();
      else if (e.key === "ArrowLeft") tour?.onPrev?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, tour]);

  // Card order is fixed (1-9, 10-18); play order is the log below.
  const byNumber = useMemo(() => (round ? [...round.holes].sort((a, b) => a.hole_number - b.hole_number) : []), [round]);
  const front = byNumber.slice(0, byNumber.length > 9 ? 9 : byNumber.length);
  const back = byNumber.length > 9 ? byNumber.slice(9) : [];
  const playedAll = byNumber.filter((h) => h.strokes != null);
  const grossAll = sum(playedAll.map((h) => h.strokes));
  const netAll = hasHcp ? sum(playedAll.map((h) => h.net)) : null;
  const parPlayed = sum(playedAll.map((h) => h.par));

  const cell = "px-2 py-2 text-center tabular-nums";
  const node = (
    <div
      className={cn("fixed inset-0 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4", adminTheme ? "z-[100]" : "z-[60]")}
      data-sb-dialog
      role="dialog"
      aria-modal="true"
      aria-label={`${playerName} score card`}
      style={adminTheme ? ADMIN_THEME : undefined}
      onClick={onClose}
    >
      <div
        className="flex max-h-[94dvh] w-full max-w-5xl flex-col overflow-hidden rounded-t-2xl border border-[var(--sb-border)] bg-[var(--sb-surface)] text-[var(--sb-fg)] shadow-xl sm:rounded-2xl"
        onClick={(e) => e.stopPropagation()}
        onTouchStart={(e) => setTouchX(e.touches[0]?.clientX ?? null)}
        onTouchEnd={(e) => {
          const end = e.changedTouches[0]?.clientX;
          if (tour && touchX != null && end != null && Math.abs(end - touchX) > 70) {
            if (end < touchX) tour.onNext?.();
            else tour.onPrev?.();
          }
          setTouchX(null);
        }}
      >
        {/* Club header, like the printed card */}
        <div className="flex items-start gap-3 bg-[#123524] px-4 py-3 text-white">
          <Image src="/logo.png" alt="" width={40} height={40} className="mt-0.5 shrink-0 rounded-lg bg-white p-0.5" />
          <div className="min-w-0 flex-1">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-white/70">TYB International Golf &amp; Country Club</p>
            <h2 className="break-words text-xl font-semibold leading-tight">{playerName}</h2>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-white/80">
              {showHandicaps && hasHcp && data?.player.day_handicap != null ? (
                <span className="rounded-md bg-emerald-400/20 px-1.5 py-0.5 font-semibold text-emerald-200">HCP {data.player.day_handicap}</span>
              ) : null}
              {round ? <span>Round {round.round_number}</span> : null}
              {round ? <span>Started on the {ordinal(round.starting_hole)} tee</span> : null}
              {round ? <span>{round.holes_played} of {round.holes.length} holes</span> : null}
              {round?.next_hole ? <span className="text-[#E0B355]">Next: hole {round.next_hole}</span> : null}
            </p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1.5 text-white/80 hover:bg-white/10 hover:text-white">
            <X className="size-5" />
          </button>
        </div>
        {tour ? (
          <div className="h-1 overflow-hidden bg-[#E0B355]/25" aria-hidden>
            {/* Keyed by player so it restarts each card; the end of the animation moves on, so pausing freezes it. */}
            <div
              key={accountId}
              className="h-full origin-left bg-[#E0B355]"
              style={{
                animation: `sb-progress ${tour.intervalMs}ms linear forwards`,
                animationPlayState: tour.paused || !tour.onNext ? "paused" : "running",
              }}
              onAnimationEnd={(e) => {
                if (e.target === e.currentTarget) tour.onNext?.();
              }}
            />
          </div>
        ) : (
          <div className="h-0.5 bg-[#E0B355]" />
        )}

        {data && data.rounds.length > 1 ? (
          <div className="flex gap-1 border-b border-[var(--sb-border)] px-4 py-2 text-xs">
            {data.rounds.map((r, i) => (
              <button
                key={r.round_id}
                type="button"
                onClick={() => setRoundIdx(i)}
                className={cn("rounded-md px-2.5 py-1 font-medium", i === roundIdx ? "bg-[var(--sb-fg)] text-[var(--sb-bg)]" : "text-[var(--sb-muted)] hover:bg-[var(--sb-surface-2)]")}
              >
                Round {r.round_number}
              </button>
            ))}
          </div>
        ) : null}

        <div key={accountId} className="sb-slide-in space-y-4 overflow-auto p-3 sm:p-4">
          {query.isPending ? (
            <p className="p-6 text-center text-sm text-[var(--sb-muted)]">Loading score card…</p>
          ) : query.isError || !round ? (
            <p className="p-6 text-center text-sm text-[var(--sb-muted)]">Couldn&apos;t load this player&apos;s score card.</p>
          ) : (
            <>
              <CardNine label="OUT" holes={front} hasHcp={hasHcp} startHole={round.starting_hole} />
              {back.length ? <CardNine label="IN" holes={back} hasHcp={hasHcp} startHole={round.starting_hole} /> : null}

              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-[#123524] px-4 py-2.5 text-white">
                <span className="text-xs font-semibold uppercase tracking-wide text-white/70">Total</span>
                <span className="text-2xl font-bold tabular-nums">
                  {grossAll ?? "—"}
                  {grossAll != null && parPlayed ? <span className="ml-2 text-sm font-medium text-[#E0B355]">{toPar(grossAll, parPlayed)}</span> : null}
                </span>
                {hasHcp ? (
                  <span className="text-sm text-white/80">
                    Net <span className="text-lg font-bold tabular-nums text-white">{netAll ?? "—"}</span>
                  </span>
                ) : null}
                <span className="text-xs text-white/70">{round.pending_holes?.length ? `${round.pending_holes.length} pending` : "All holes scored"}</span>
              </div>

              <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[var(--sb-muted)]">
                <span><span className="mr-1 inline-block size-3.5 rounded-full border border-emerald-600 align-middle" />Birdie</span>
                <span><span className="mr-1 inline-block size-3.5 rounded-full border border-emerald-600 align-middle ring-1 ring-emerald-600 ring-offset-1" />Eagle</span>
                <span><span className="mr-1 inline-block size-3.5 border border-red-600 align-middle" />Bogey</span>
                <span><span className="mr-1 inline-block size-3.5 border border-red-600 align-middle ring-1 ring-red-600 ring-offset-1" />Double bogey+</span>
              </p>

              {/* When each score was recorded, by whom, and what is still to come */}
              <div className="overflow-x-auto rounded-lg border border-[var(--sb-border)]">
                <p className="border-b border-[var(--sb-border)] bg-[var(--sb-surface-2)] px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--sb-muted)]">
                  Entries in the order played
                </p>
                <table className="w-full text-sm">
                  <thead className="text-[11px] uppercase tracking-wide text-[var(--sb-muted)]">
                    <tr className="border-b border-[var(--sb-border)]">
                      <th className={cell}>Hole</th>
                      <th className={cell}>Score</th>
                      <th className="px-2 py-2 text-left">Recorded</th>
                      <th className="px-2 py-2 text-left">Marshal</th>
                      {onRemove ? <th className="px-2 py-2" /> : null}
                    </tr>
                  </thead>
                  <tbody>
                    {round.holes.map((h) => {
                      const pending = h.status === "pending";
                      const nextUp = h.hole_number === round.next_hole;
                      return (
                        <tr key={h.hole_number} className={cn("border-b border-[var(--sb-border)] last:border-b-0", nextUp && "bg-amber-500/10")}>
                          <td className={cn(cell, "font-semibold")}>{h.hole_number}</td>
                          <td className={cn(cell, "font-semibold")}>
                            {pending ? <span className="text-[var(--sb-muted)]">—</span> : (
                              <>
                                {h.strokes}
                                <span className="ml-1 text-[11px] font-normal text-[var(--sb-muted)]">{toPar(h.strokes as number, h.par)}</span>
                              </>
                            )}
                          </td>
                          {pending ? (
                            <td colSpan={2} className="px-2 py-2 text-left text-xs text-amber-700 dark:text-amber-400">
                              <span className="inline-flex items-center gap-1 font-medium">
                                <Clock className="size-3" aria-hidden />
                                {nextUp ? "Next up, pending" : "Pending"}
                              </span>
                              <span className="ml-1 text-[var(--sb-muted)]">
                                {h.awaiting?.length ? `awaiting ${h.awaiting.join(", ")}` : round.any_marshal?.length ? "awaiting any marshal" : ""}
                              </span>
                            </td>
                          ) : (
                            <>
                              <td className="px-2 py-2 text-left text-xs text-[var(--sb-muted)]">{timeLabel(h.recorded_at)}</td>
                              <td className="px-2 py-2 text-left text-xs">{h.marshal ?? "—"}</td>
                            </>
                          )}
                          {onRemove ? (
                            <td className="px-2 py-2 text-right">
                              {pending ? null : (() => {
                                const key = `${round.round_id}:${h.hole_number}`;
                                const busy = removing === key;
                                const ask = confirming === key;
                                return (
                                  <button
                                    type="button"
                                    disabled={busy}
                                    aria-label={`Remove the score on hole ${h.hole_number}`}
                                    onClick={async () => {
                                      if (!ask) { setConfirming(key); setRemoveError(null); return; }
                                      setRemoving(key);
                                      try {
                                        await onRemove(round.round_id, h.hole_number);
                                        setConfirming(null);
                                        await query.refetch();
                                      } catch {
                                        setRemoveError(`Could not remove hole ${h.hole_number}.`);
                                      } finally {
                                        setRemoving(null);
                                      }
                                    }}
                                    className={cn("inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium", ask ? "bg-red-600 text-white" : "text-red-600 hover:bg-red-600/10")}
                                  >
                                    <Trash2 className="size-3.5" aria-hidden />
                                    {busy ? "Removing…" : ask ? "Confirm" : "Remove"}
                                  </button>
                                );
                              })()}
                            </td>
                          ) : null}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {removeError ? <p className="border-t border-[var(--sb-border)] px-4 py-2 text-xs text-red-600">{removeError}</p> : null}
              </div>
            </>
          )}
        </div>

        {/* Next up: who the tour moves to, with its own progress line, and the controls */}
        {tour ? (
          <div className="border-t border-[var(--sb-border)] bg-[var(--sb-surface-2)]">
            <div className="h-0.5 overflow-hidden bg-[var(--sb-border)]" aria-hidden>
              <div
                key={`next-${accountId}`}
                className="h-full origin-left bg-[#E0B355]"
                style={{
                  animation: `sb-progress ${tour.intervalMs}ms linear forwards`,
                  animationPlayState: tour.paused || !tour.onNext ? "paused" : "running",
                }}
              />
            </div>
            <div className="flex items-center gap-2 px-3 py-2 text-sm">
              <button type="button" onClick={tour.onPrev} disabled={!tour.onPrev} aria-label="Previous player" className="rounded-md p-1.5 text-[var(--sb-muted)] hover:bg-[var(--sb-surface)] hover:text-[var(--sb-fg)] disabled:opacity-30">
                <ChevronLeft className="size-5" />
              </button>
              <div className="min-w-0 flex-1">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-[var(--sb-muted)]">
                  {tour.next ? `Next up · ${tour.index} of ${tour.total}` : `Top ${tour.total} · ${tour.index} of ${tour.total}`}
                </p>
                {tour.next ? (
                  <p className="truncate font-medium">
                    <span className="text-[var(--sb-muted)]">{tour.next.position}</span> {tour.next.name}
                    <span className="ml-2 text-xs font-normal text-[var(--sb-muted)]">{tour.next.toPar} · thru {tour.next.thru}</span>
                  </p>
                ) : (
                  <p className="truncate font-medium text-[var(--sb-muted)]">That&apos;s the top {tour.total}</p>
                )}
              </div>
              {tour.next ? (
                <button type="button" onClick={tour.onTogglePause} aria-label={tour.paused ? "Resume the tour" : "Pause the tour"} className="inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--sb-surface)]">
                  {tour.paused ? <Play className="size-4" /> : <Pause className="size-4" />}
                  {tour.paused ? "Play" : "Pause"}
                </button>
              ) : (
                <button type="button" onClick={tour.onRestart} aria-label="Start again from the leader" className="inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--sb-surface)]">
                  <RotateCcw className="size-4" /> Again
                </button>
              )}
              <button type="button" onClick={tour.onNext} disabled={!tour.onNext} aria-label="Next player" className="rounded-md p-1.5 text-[var(--sb-muted)] hover:bg-[var(--sb-surface)] hover:text-[var(--sb-fg)] disabled:opacity-30">
                <ChevronRight className="size-5" />
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
  // In the admin the dialog sits above the sidebar and header; on the scoreboard it keeps the page theme.
  return adminTheme && typeof document !== "undefined" ? createPortal(node, document.body) : node;
}
