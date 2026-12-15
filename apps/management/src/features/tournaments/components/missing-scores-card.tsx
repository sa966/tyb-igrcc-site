"use client";

import { useMemo, useState } from "react";
import { AlertTriangle, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useMissingScores } from "@/hooks/api/use-tournaments";

const PAGE = 50;

function marshalLabel(m: { marshals: string[]; any_marshal?: string[] }): string {
  if (m.marshals.length) return m.marshals.join(", ");
  return m.any_marshal?.length ? "Any marshal (whole field)" : "No marshal assigned";
}

/**
 * Holes with no recorded score, and the marshal responsible for each.
 * "Missing" means the hole sits between holes the player did score, so it was skipped or
 * never sent. Holes before their first score or after their last (not reached, or the
 * player wasn't there) are not listed. Listed from the highest hole down.
 */
export function MissingScoresCard({ tournamentId }: { tournamentId: string }) {
  const query = useMissingScores(tournamentId);
  const [text, setText] = useState("");
  const [hole, setHole] = useState<number | null>(null);
  const [shown, setShown] = useState(PAGE);
  const data = query.data;

  const rows = useMemo(() => {
    const q = text.trim().toLowerCase();
    return (data?.missing ?? [])
      .filter((m) => (hole == null ? true : m.hole_number === hole))
      .filter((m) => !q || [m.player, marshalLabel(m), m.last_recorded_by ?? ""].join(" ").toLowerCase().includes(q))
      .sort((a, b) => b.hole_number - a.hole_number || a.player.localeCompare(b.player));
  }, [data, text, hole]);

  if (query.isPending) return <p className="text-sm text-muted-foreground">Checking the score cards…</p>;
  if (query.isError || !data) return <p className="text-sm text-muted-foreground">Couldn&apos;t load the missing scores.</p>;

  return (
    <div className="space-y-4 text-sm">
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
        <AlertTriangle className={data.missing_count ? "h-4 w-4 text-amber-600" : "h-4 w-4 text-emerald-600"} aria-hidden />
        <p className="font-medium text-foreground">
          {data.missing_count
            ? `${data.missing_count} hole${data.missing_count === 1 ? "" : "s"} not recorded across ${data.players_affected} player${data.players_affected === 1 ? "" : "s"}`
            : "No skipped holes: no player has a gap between scored holes"}
        </p>
        <span className="text-xs text-muted-foreground">{data.pending_count} more not reached yet (normal)</span>
      </div>

      {data.by_hole.length ? (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by hole">
          {[...data.by_hole].sort((a, b) => b.hole_number - a.hole_number).map((h) => (
            <button
              key={h.hole_number}
              type="button"
              onClick={() => {
                setHole(hole === h.hole_number ? null : h.hole_number);
                setShown(PAGE);
              }}
              aria-pressed={hole === h.hole_number}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium ${hole === h.hole_number ? "border-primary bg-primary text-primary-foreground" : "border-border hover:bg-muted"}`}
              title={h.marshals.length ? `Marshal: ${h.marshals.join(", ")}` : "Any marshal"}
            >
              Hole {h.hole_number} · {h.players}
            </button>
          ))}
        </div>
      ) : null}

      {data.missing.length ? (
        <>
          <div className="relative max-w-sm">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
            <input
              value={text}
              onChange={(e) => {
                setText(e.target.value);
                setShown(PAGE);
              }}
              placeholder="Search player or marshal"
              aria-label="Search missing scores"
              className="h-9 w-full rounded-md border border-border bg-background pl-8 pr-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-left text-xs uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th className="px-3 py-2">Hole</th>
                  <th className="px-3 py-2">Player</th>
                  <th className="px-3 py-2">Marshal responsible</th>
                  <th className="px-3 py-2">Last score by</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, shown).map((m) => (
                  <tr key={`${m.round_number}-${m.account_id}-${m.hole_number}`} className="border-t border-border">
                    <td className="px-3 py-2 font-semibold tabular-nums">
                      {m.hole_number}
                      {m.par ? <span className="ml-1 text-xs font-normal text-muted-foreground">par {m.par}</span> : null}
                    </td>
                    <td className="px-3 py-2">{m.player}</td>
                    <td className="px-3 py-2">{marshalLabel(m)}</td>
                    <td className="px-3 py-2 text-muted-foreground">{m.last_recorded_by ?? "—"}</td>
                  </tr>
                ))}
                {rows.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-3 py-6 text-center text-muted-foreground">Nothing matches.</td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
          {rows.length > shown ? (
            <Button type="button" variant="outline" size="sm" onClick={() => setShown((n) => n + PAGE)}>
              Show more ({rows.length - shown} left)
            </Button>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
