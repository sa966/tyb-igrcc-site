"use client";

import { useMemo, useState } from "react";
import { useUrlState } from "@/hooks/use-url-state";
import { useQuery } from "@tanstack/react-query";
import { format, parseISO, startOfWeek } from "date-fns";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Download, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { downloadAppUsage, getAppUsage, type AppUsagePeriod } from "@/api/agents/dashboard";
import { AppDropdown, AppDropdownContent, AppDropdownItem, AppDropdownTrigger } from "@/components/ui/app-dropdown";
import { FilterMenu, PageTitle } from "@/components/ops/page-kit";
import { EmptyState, LoadingState, Metric, Panel } from "@/components/ops/panel";
import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/errors";

const PERIODS = [
  { label: "Today", value: "today" },
  { label: "7 days", value: "7" },
  { label: "30 days", value: "30" },
  { label: "90 days", value: "90" },
  { label: "12 months", value: "365" },
  { label: "Custom range", value: "custom" },
];

const DATE_INPUT =
  "h-8 rounded-md border border-input bg-background px-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

const GROUPINGS = [
  { label: "Daily", value: "day" },
  { label: "Weekly", value: "week" },
];

const PLATFORM_LABEL: Record<string, string> = { android: "Android", ios: "iPhone", unknown: "Unknown" };

const pct = (part: number, whole: number) => (whole > 0 ? Math.round((part / whole) * 100) : 0);

/** "1.1.3" sorts after "1.1.10" as text; compare as numbers. */
const versionOrder = (a: string, b: string) => {
  if (a === "unknown") return 1;
  if (b === "unknown") return -1;
  const pa = a.split(".").map(Number);
  const pb = b.split(".").map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pb[i] ?? 0) - (pa[i] ?? 0);
    if (d) return d;
  }
  return 0;
};

/** One labelled share bar: name, users, and its part of the whole. */
function Share({ label, users, total, highlight }: { label: string; users: number; total: number; highlight?: boolean }) {
  return (
    <li className="flex flex-col gap-1.5 px-4 py-3">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="text-foreground">
          {label}
          {highlight ? <span className="ml-2 text-xs text-muted-foreground">latest</span> : null}
        </span>
        <span className="tabular-nums text-muted-foreground">
          {users} · {pct(users, total)}%
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted">
        <div className="h-full rounded-full bg-primary" style={{ width: `${pct(users, total)}%` }} />
      </div>
    </li>
  );
}

/**
 * Who uses the golfer app. Counted from the app's own activity (its sign-ins
 * and push-token check-ins), never from web admin sessions or test tools.
 */
export function AppStatisticsClient() {
  const today = format(new Date(), "yyyy-MM-dd");
  const [periodKey, setPeriodKey] = useUrlState("period", "30");
  const [from, setFrom] = useUrlState("from", today);
  const [to, setTo] = useUrlState("to", today);
  const period: AppUsagePeriod =
    periodKey === "today" ? { start: today, end: today } : periodKey === "custom" ? { start: from, end: to } : { days: Number(periodKey) || 30 };
  const spanDays = period.days ?? Math.round((parseISO(period.end!).getTime() - parseISO(period.start!).getTime()) / 86_400_000) + 1;
  // Daily bars up to a month; a year of daily bars is unreadable, so longer periods start weekly.
  const [groupBy, setGrouping] = useUrlState("chart", spanDays > 31 ? "week" : "day");
  const query = useQuery({
    queryKey: ["dashboard", "app-usage", period],
    queryFn: () => getAppUsage(period),
    staleTime: 5 * 60_000,
  });
  const data = query.data;

  const chart = useMemo(() => {
    const buckets = new Map<string, { label: string; "New app users": number; "New sign-ups": number; "Members activated": number }>();
    for (const d of data?.daily ?? []) {
      const day = parseISO(d.day);
      const start = groupBy === "week" ? startOfWeek(day, { weekStartsOn: 1 }) : day;
      const key = format(start, "yyyy-MM-dd");
      const bucket = buckets.get(key) ?? { label: format(start, "d MMM"), "New app users": 0, "New sign-ups": 0, "Members activated": 0 };
      bucket["New app users"] += d.new_app_users ?? 0;
      bucket["New sign-ups"] += d.signups;
      bucket["Members activated"] += d.activations;
      buckets.set(key, bucket);
    }
    return [...buckets.values()];
  }, [data, groupBy]);
  const versions = useMemo(() => [...(data?.versions ?? [])].sort((a, b) => versionOrder(a.version, b.version)), [data]);
  const signupsInPeriod = (data?.daily ?? []).reduce((n, d) => n + d.signups, 0);
  const activationsInPeriod = (data?.daily ?? []).reduce((n, d) => n + d.activations, 0);
  const newUsersInPeriod = (data?.daily ?? []).reduce((n, d) => n + (d.new_app_users ?? 0), 0);
  const [downloading, setDownloading] = useState<"xlsx" | "pdf" | null>(null);

  const download = async (kind: "xlsx" | "pdf") => {
    setDownloading(kind);
    try {
      const blob = await downloadAppUsage(period, kind, groupBy);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `app-statistics-${data?.start ?? today}_${data?.end ?? today}.${kind}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      toast.error(getErrorMessage(e, "Couldn't download the statistics"));
    } finally {
      setDownloading(null);
    }
  };

  const t = data?.totals;
  const active30 = t?.active_30d ?? 0;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="App statistics"
        actions={
          <>
            <FilterMenu label="Chart" value={groupBy} onChange={setGrouping} options={GROUPINGS} defaultValue={spanDays > 31 ? "week" : "day"} />
            <FilterMenu label="Period" value={periodKey} onChange={setPeriodKey} options={PERIODS} defaultValue="30" />
            {periodKey === "custom" ? (
              <div className="flex items-center gap-1.5 text-sm text-muted-foreground">
                <input type="date" aria-label="From" className={DATE_INPUT} value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} />
                to
                <input type="date" aria-label="To" className={DATE_INPUT} value={to} min={from} max={today} onChange={(e) => e.target.value && setTo(e.target.value)} />
              </div>
            ) : null}
            <AppDropdown>
              <AppDropdownTrigger asChild>
                <Button variant="outline" size="sm" disabled={Boolean(downloading)}>
                  {downloading ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}
                  Download
                </Button>
              </AppDropdownTrigger>
              <AppDropdownContent align="end">
                <AppDropdownItem onSelect={() => void download("xlsx")}>Excel (.xlsx)</AppDropdownItem>
                <AppDropdownItem onSelect={() => void download("pdf")}>PDF report</AppDropdownItem>
              </AppDropdownContent>
            </AppDropdown>
          </>
        }
      />

      {query.isLoading ? (
        <LoadingState label="Loading…" />
      ) : query.isError || !t ? (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card p-4 text-sm text-muted-foreground">
          {getErrorMessage(query.error, "Couldn't load app statistics")}
          <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Metric label="App users" value={t.app_users.toLocaleString()} sub="Have used the app" />
            <Metric label="Active this week" value={t.active_7d.toLocaleString()} sub={`${pct(t.active_7d, t.app_users)}% of app users`} />
            <Metric label="Active this month" value={t.active_30d.toLocaleString()} sub={`${pct(t.active_30d, t.app_users)}% of app users`} />
            <Metric
              label="Members on the app"
              value={t.members_on_app.toLocaleString()}
              sub={`${pct(t.members_on_app, t.members)}% of ${t.members.toLocaleString()} members`}
            />
            <Metric label="Get push alerts" value={t.push_reachable.toLocaleString()} sub={`${pct(t.push_reachable, t.app_users)}% of app users`} />
          </div>

          <Panel title="Growth" actions={<span className="text-xs text-muted-foreground">{newUsersInPeriod} new app users · {signupsInPeriod} sign-ups · {activationsInPeriod} activations</span>}>
            {newUsersInPeriod + signupsInPeriod + activationsInPeriod === 0 ? (
              <EmptyState label="No sign-ups in this period." />
            ) : (
              <div className="h-64 px-2 py-4">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chart} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="var(--border)" />
                    <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} minTickGap={16} />
                    <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} />
                    <Tooltip
                      cursor={{ fill: "var(--muted)" }}
                      contentStyle={{ background: "var(--card)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 12, color: "var(--foreground)" }}
                    />
                    <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="New app users" fill="var(--chart-2)" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="New sign-ups" stackId="a" fill="var(--chart-1)" />
                    <Bar dataKey="Members activated" stackId="a" fill="var(--chart-3)" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Platform" actions={<span className="text-xs text-muted-foreground">Active this month</span>}>
              {active30 === 0 ? (
                <EmptyState label="No one active this month." />
              ) : (
                <ul className="divide-y divide-border">
                  {(data?.platforms ?? []).map((p) => (
                    <Share key={p.platform} label={PLATFORM_LABEL[p.platform] ?? p.platform} users={p.users} total={active30} />
                  ))}
                </ul>
              )}
            </Panel>
            <Panel title="App version" actions={<span className="text-xs text-muted-foreground">Active this month</span>}>
              {active30 === 0 ? (
                <EmptyState label="No one active this month." />
              ) : (
                <ul className="divide-y divide-border">
                  {versions.map((v, i) => (
                    <Share key={v.version} label={v.version === "unknown" ? "Unknown" : `v${v.version}`} users={v.users} total={active30} highlight={i === 0 && v.version !== "unknown"} />
                  ))}
                </ul>
              )}
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
