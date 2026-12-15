"use client";

import { useRef } from "react";
import { FileUp } from "lucide-react";
import { toast } from "sonner";

import type { HandicapApplied, HandicapSwitches } from "@/api/agents/tournament";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { useHandicapConfig, useUpdateHandicapConfig, useUploadHandicapChart } from "@/hooks/api/use-tournaments";
import { getErrorMessage } from "@/lib/errors";

/** The handicap settings, one entry each. A new setting is one line here plus a key on the API. */
const SWITCHES: Array<{ key: keyof HandicapSwitches; label: string; help: string; needsChart?: boolean }> = [
  {
    key: "use_chart",
    label: "Use the club chart (slope & rating)",
    help: "On: day handicap comes from the chart. Off: plain handicap index. Switching re-applies to every player straight away.",
    needsChart: true,
  },
  {
    key: "apply_allowance",
    label: "Apply the handicap allowance %",
    help: "On: the tournament's allowance (for example 95%) is applied to the chart value or the index. Off: use the chart value or index as it is.",
  },
  {
    key: "show_on_scoreboard",
    label: "Show handicaps on the scoreboard",
    help: "Adds a green HCP tag with each player's day handicap in front of their name.",
  },
  {
    key: "sort_by_holes_first",
    label: "Rank by holes completed first",
    help: "Players who have completed the most holes are listed first, then by best score. Off: ranked on score alone.",
  },
  {
    key: "show_gross_net",
    label: "Show Gross and Net on the scoreboard",
    help: "Adds Gross and Net columns and a Default / Gross / Net ranking toggle. Players with no handicap are not ranked on net.",
  },
];

function appliedSummary(a: HandicapApplied): string {
  const parts = [`${a.updated} updated`];
  if (a.unchanged) parts.push(`${a.unchanged} already right`);
  if (a.manual) parts.push(`${a.manual} set by hand (kept)`);
  if (a.no_index) parts.push(`${a.no_index} with no index (left empty)`);
  if (a.not_in_chart) parts.push(`${a.not_in_chart} not in the chart`);
  return parts.join(" · ");
}

/**
 * Day handicaps for a tournament. Upload the club's handicap chart (index to
 * course handicap) and every player's day handicap is set from their index at
 * once. Hand-set values are never overwritten, players with no index stay empty.
 * Two switches keep it flexible: use the chart (slope and rating) or the plain
 * index x allowance formula, and show the handicaps on the scoreboard or not.
 */
export function HandicapChartCard({ tournamentId, canManage }: { tournamentId: string; canManage: boolean }) {
  const config = useHandicapConfig(tournamentId);
  const update = useUpdateHandicapConfig(tournamentId);
  const upload = useUploadHandicapChart(tournamentId);
  const fileRef = useRef<HTMLInputElement>(null);
  const cfg = config.data;
  const busy = update.isPending || upload.isPending;

  async function onFile(file: File | undefined) {
    if (!file) return;
    try {
      const result = await upload.mutateAsync(file);
      toast.success(`Chart applied: ${appliedSummary(result.applied)}`);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not read that chart"));
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function toggle(body: Partial<HandicapSwitches>) {
    try {
      const result = await update.mutateAsync(body);
      toast.success(`Saved: ${appliedSummary(result.applied)}`);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not save"));
    }
  }

  const chart = cfg?.chart;
  return (
    <div className="space-y-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3">
        <div className="min-w-0">
          <p className="font-medium text-foreground">{chart?.name ?? "No chart uploaded yet"}</p>
          <p className="text-xs text-muted-foreground">
            {chart
              ? `${chart.entries ?? "?"} index values${chart.uploaded_at ? ` · uploaded ${new Date(chart.uploaded_at).toLocaleString()}` : ""}`
              : "Upload the club handicap chart (PDF or CSV). Day handicaps are set from each player's index as soon as it is read."}
          </p>
        </div>
        {canManage ? (
          <>
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.csv,application/pdf,text/csv"
              className="hidden"
              onChange={(e) => void onFile(e.target.files?.[0])}
            />
            <Button type="button" variant="outline" disabled={busy} onClick={() => fileRef.current?.click()}>
              <FileUp className="mr-2 h-4 w-4" aria-hidden />
              {upload.isPending ? "Reading chart…" : chart ? "Replace chart" : "Upload chart"}
            </Button>
          </>
        ) : null}
      </div>

      {SWITCHES.map((sw) => (
        <label key={sw.key} className="flex items-start justify-between gap-4 rounded-lg border border-border p-3">
          <span>
            <span className="block font-medium text-foreground">{sw.label}</span>
            <span className="block text-xs text-muted-foreground">{sw.help}</span>
          </span>
          <Switch
            checked={Boolean(cfg?.[sw.key])}
            disabled={!canManage || busy || (sw.needsChart === true && !chart)}
            onCheckedChange={(v) => void toggle({ [sw.key]: v })}
            aria-label={sw.label}
          />
        </label>
      ))}

      <p className="text-xs text-muted-foreground">
        To set one player by hand, use &ldquo;Playing hcp&rdquo; on their row in Registrations. Hand-set values are kept
        when the chart changes. Players with no handicap index stay empty.
      </p>
    </div>
  );
}
