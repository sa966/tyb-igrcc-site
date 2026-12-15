"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { eachDayOfInterval, eachMonthOfInterval, format, parseISO } from "date-fns";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChevronDown } from "lucide-react";

import { getGolfOperationsAnalytics, type GolfOperationsAnalytics, type TeeSheetAnalytics } from "@/api/agents/finance";
import { AccountLink } from "@/components/ops/account-link";
import { FilterMenu } from "@/components/ops/page-kit";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState, Panel } from "@/components/ops/panel";
import { getErrorMessage } from "@/lib/errors";

import { count, money, ReportError, ReportTable } from "./ReportControls";
import styles from "./report.module.css";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const DAY_PARTS = ["morning", "afternoon", "evening"];
const compact = new Intl.NumberFormat("en-NG", { notation: "compact", maximumFractionDigits: 1 });
const displayDate = (date: string) => format(parseISO(date), "d MMM yyyy");

function percent(numerator: number, denominator: number) {
  return denominator > 0 ? `${Math.round(numerator * 100 / denominator)}%` : "—";
}

function changeLabel(current: number, previous: number | undefined) {
  if (previous === undefined) return "All recorded periods";
  if (previous <= 0) return `Prior period ${money(previous)}`;
  const change = Math.round((current - previous) * 100 / previous);
  return `${change > 0 ? "+" : ""}${change}% vs prior period`;
}

function Metric({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <div className={styles.analyticsMetric}>
      <dt>{label}</dt>
      <dd className={styles.analyticsValue}>{value}</dd>
      <dd className={styles.analyticsMetricDetail}>{detail}</dd>
    </div>
  );
}

const REVENUE_SERIES = [
  { key: "revenue", label: "Net revenue", color: "#1c5742" },
  { key: "annual", label: "Annual subscriptions", color: "#b07724" },
  { key: "teeTimes", label: "Tee times", color: "#597ca4" },
] as const;

function RevenueTrend({ report }: { report: GolfOperationsAnalytics }) {
  const [hidden, setHidden] = useState<string[]>([]);
  const monthly = report.trend.cadence === "month";
  const byDate = new Map(report.trend.points.map((point) => [point.date, point]));
  const dates = monthly ? eachMonthOfInterval : eachDayOfInterval;
  const points = dates({ start: parseISO(report.period.start), end: parseISO(report.period.end) }).map((date) => {
    const key = format(date, "yyyy-MM-dd");
    return byDate.get(key) ?? { date: key, revenue: 0, annual: 0, teeTimes: 0 };
  });
  const singleDate = points.length === 1;
  const tickLabel = (date: string) => format(parseISO(date), monthly ? "MMM yy" : "d MMM");

  return (
    <Panel title="Revenue trend" description={`${monthly ? "Monthly" : "Daily"} net sales by payment or refund date, in WAT.`}
      bodyClassName={styles.analyticsChartBody}>
      {report.trend.points.length ? (
        <>
          <ul className={styles.analyticsLegend} aria-label="Revenue chart series">
            {REVENUE_SERIES.map(({ key, label, color }) => (
              <li key={key}>
                <button
                  type="button"
                  aria-pressed={!hidden.includes(key)}
                  disabled={!hidden.includes(key) && hidden.length === REVENUE_SERIES.length - 1}
                  onClick={() => setHidden((active) => active.includes(key) ? active.filter((item) => item !== key) : [...active, key])}
                >
                  <span style={{ backgroundColor: color }} /> {label}
                </button>
              </li>
            ))}
          </ul>
          <div className={styles.analyticsRevenuePlot}>
            <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 500, height: 240 }}>
              <LineChart data={points} margin={{ top: 12, right: 20, bottom: 0, left: 0 }} accessibilityLayer>
                <CartesianGrid vertical={false} stroke="#e1e8dd" />
                <XAxis dataKey="date" tickFormatter={tickLabel} tick={{ fontSize: 11 }} minTickGap={24} />
                <YAxis width={62} tickFormatter={(value: number) => "₦" + compact.format(value)} tick={{ fontSize: 11 }} />
                <Tooltip labelFormatter={(value) => tickLabel(String(value))} formatter={(value) => money(value)} />
                {REVENUE_SERIES.filter(({ key }) => !hidden.includes(key)).map(({ key, label, color }) => (
                  <Line key={key} type="linear" dataKey={key} name={label} stroke={color}
                    strokeDasharray={key === "annual" ? "5 4" : undefined} strokeWidth={2.25} dot={singleDate} isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </>
      ) : <EmptyState label="No recorded sales or refunds for this period." />}
    </Panel>
  );
}

function TeeSheet({ bands }: { bands: GolfOperationsAnalytics["bands"] }) {
  const [selection, setSelection] = useState<string | null>(null);
  const slots = new Map(bands.map((band) => [`${band.weekday}:${band.timeSlot}`, band]));
  const selected = selection ? slots.get(selection) : undefined;
  return (
    <Panel title="Tee-sheet demand" description="Confirmed seats ÷ bookable seats. Cancelled slots are excluded.">
      <div className="overflow-x-auto">
        <table className={styles.demandTable}>
          <thead><tr><th scope="col">Day</th>{DAY_PARTS.map((part) => <th scope="col" key={part}>{part}</th>)}</tr></thead>
          <tbody>
            {WEEKDAYS.map((day, index) => (
              <tr key={day}>
                <th scope="row">{day}</th>
                {DAY_PARTS.map((part) => {
                  const cellKey = `${index + 1}:${part}`;
                  const cell = slots.get(cellKey);
                  const fill = cell?.capacity ? cell.reserved / cell.capacity : 0;
                  return (
                    <td key={part} data-demand={!cell?.capacity ? "empty" : fill >= 0.75 ? "high" : fill >= 0.4 ? "medium" : "low"}>
                      {cell?.capacity ? (
                        <button
                          type="button" aria-pressed={selection === cellKey}
                          aria-label={`${day} ${part}, ${percent(cell.reserved, cell.capacity)} reserved`}
                          onClick={() => setSelection((current) => current === cellKey ? null : cellKey)}
                        >
                          <strong>{percent(cell.reserved, cell.capacity)}</strong><span>{count(cell.reserved)} / {count(cell.capacity)}</span>
                        </button>
                      ) : <span aria-label="No bookable seats">—</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selected ? (
        <div className={styles.demandDetail} role="status">
          <div>
            <strong>{WEEKDAYS[selected.weekday - 1]} {selected.timeSlot}</strong>
            <p>{count(selected.slots)} slots · {count(Math.max(selected.capacity - selected.reserved, 0))} unbooked seats · {money(selected.bookedValue)} confirmed booking value</p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => setSelection(null)}>Clear</Button>
        </div>
      ) : null}
    </Panel>
  );
}

function RevenueMix({ sales }: { sales: GolfOperationsAnalytics["sales"] }) {
  const [measure, setMeasure] = useState<"net" | "gross" | "refunded">("net");
  const categories = [...sales.mix].sort((a, b) => b[measure] - a[measure]);
  const selected = { net: "Net revenue", gross: "Gross revenue", refunded: "Refunds" }[measure];

  return (
    <Panel title="Revenue mix" description="Sales by source. Wallet funding is excluded."
      bodyClassName={styles.analyticsChartBody}
      actions={<FilterMenu label="Measure" value={measure} onChange={(value) => setMeasure(value as typeof measure)} options={[
        { value: "net", label: "Net revenue" }, { value: "gross", label: "Gross revenue" }, { value: "refunded", label: "Refunds" },
      ]} />}
    >
      {categories.length ? (
        <div className={styles.analyticsRevenuePlot}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 500, height: 240 }}>
            <BarChart layout="vertical" data={categories.map((bucket) => ({
              ...bucket, source: bucket.code === "membership" ? "Other membership" : bucket.label,
            }))} accessibilityLayer margin={{ right: 26, left: 0 }}>
              <CartesianGrid horizontal={false} stroke="#e1e8dd" />
              <XAxis type="number" tickFormatter={(value: number) => "₦" + compact.format(value)} tick={{ fontSize: 11 }} />
              <YAxis dataKey="source" type="category" width={114} tick={{ fontSize: 10.5 }} />
              <Tooltip formatter={(value) => [money(value), selected]} />
              <Bar dataKey={measure} name={selected} fill={measure === "refunded" ? "#ad7334" : "#2b654e"} radius={3} maxBarSize={22} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : null}
      {categories.length ? (
        <details className={styles.analyticsBreakdown}>
          <summary>
            Revenue breakdown
            <ChevronDown aria-hidden size={14} />
          </summary>
          <ReportTable header={["Revenue source", "Transactions", "Gross", "Refunds", "Net"]} numberCols={[1]} moneyCols={[2, 3, 4]} pageSize={8}
            rows={categories.map((bucket) => [bucket.label, bucket.transactions, bucket.gross, bucket.refunded, bucket.net])}
            total={["Total", sales.mix.reduce((total, bucket) => total + bucket.transactions, 0), sales.grossRevenue, sales.refunds, sales.netRevenue]} />
        </details>
      ) : <EmptyState label="No recorded sales or refunds for this period." />}
    </Panel>
  );
}

function BookingOutcomes({ sheet }: { sheet: TeeSheetAnalytics }) {
  const outcomes = [
    { label: "Confirmed", bookings: sheet.confirmed, color: "#24533f" },
    { label: "Awaiting payment", bookings: sheet.awaitingPayment, color: "#987129" },
    { label: "Payment expired", bookings: sheet.expiredPayment, color: "#ad633b" },
    { label: "Other cancellations", bookings: Math.max(sheet.cancelled - sheet.expiredPayment, 0), color: "#617584" },
  ];
  return (
    <Panel title="Booking outcomes" description="Recorded bookings by current outcome for playable tee slots."
      bodyClassName={styles.analyticsChartBody}>
      {outcomes.some(({ bookings }) => bookings > 0) ? (
        <div className={styles.analyticsBar}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 450, height: 200 }}>
            <BarChart layout="vertical" data={outcomes} accessibilityLayer margin={{ right: 16 }}>
              <CartesianGrid horizontal={false} stroke="#e1e8dd" />
              <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="label" width={115} tick={{ fontSize: 10.5 }} />
              <Tooltip formatter={(value) => [count(value), "Bookings"]} />
              <Bar dataKey="bookings" name="Bookings" maxBarSize={24} radius={3} isAnimationActive={false}>
                {outcomes.map(({ label, color }) => <Cell key={label} fill={color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : <EmptyState label="No booking outcomes in this period." />}
    </Panel>
  );
}

function BookingFunnel({ sheet, play }: { sheet: TeeSheetAnalytics; play: GolfOperationsAnalytics["play"] }) {
  return (
    <Panel title="Booking and play" description="Bookings use the tee date. Check-in figures cover dates before today.">
      <ReportTable header={["Measure", "Count or value"]} numberCols={[1]} pageSize={14} rows={[
        ["Bookings awaiting payment", sheet.awaitingPayment],
        ["Bookings cancelled after payment expiry", sheet.expiredPayment],
        ["Other cancelled bookings", Math.max(sheet.cancelled - sheet.expiredPayment, 0)],
        ["Confirmed bookings without a recorded check-in", Math.max(sheet.pastConfirmed - sheet.pastCheckedIn, 0)],
        ["Confirmed booking value per bookable seat", sheet.capacity ? money(sheet.bookedValue / sheet.capacity) : "—"],
        ["Golfers who made a confirmed booking", play.bookers],
        ["Golfers who booked more than one tee time", `${count(play.repeatBookers)} (${percent(play.repeatBookers, play.bookers)})`],
        ["Non-tournament rounds", play.clubRounds],
        ["Completed non-tournament rounds", play.completedRounds],
        ["Rounds linked to a booking", play.bookingLinkedRounds],
        ["Tournaments", play.tournaments],
        ["Confirmed tournament player entries", play.confirmedTournamentEntries],
      ]} />
    </Panel>
  );
}

function RepeatFlights({ flights }: { flights: NonNullable<GolfOperationsAnalytics["flights"]> }) {
  return (
    <Panel title="Golfers who book together" description="Registered golfers in the same confirmed tee-time slot on at least two dates. Participation is based on the booking roster.">
      {flights.length ? (
        <ReportTable header={["Golfer pair", "Shared flights", "Distinct dates", "Latest tee date"]} numberCols={[1, 2]} pageSize={12}
          rows={flights.map((pair) => [
            <span key={`${pair.firstId}-${pair.secondId}`} className="inline-flex flex-wrap gap-x-1.5">
              <AccountLink accountId={pair.firstId}>{pair.firstName || "Golfer"}</AccountLink>
              <span className="text-muted-foreground">and</span>
              <AccountLink accountId={pair.secondId}>{pair.secondName || "Golfer"}</AccountLink>
            </span>,
            pair.sharedFlights, pair.sharedDays, displayDate(pair.lastPlayDate),
          ])} />
      ) : <EmptyState label="No qualifying pairs in this period." />}
    </Panel>
  );
}

function Priorities({ recommendations }: { recommendations: GolfOperationsAnalytics["recommendations"] }) {
  return (
    <Panel title="Decisions to test">
      <ul className={styles.analyticsPriorities}>
        {recommendations.map((item) => (
          <li key={item.title}>
            <strong>{item.title}</strong>
            <p>{item.detail}</p>
            {item.href && item.linkLabel ? <Link href={item.href}>{item.linkLabel}</Link> : null}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function OperationsAnalytics({ start, end }: { start: string; end: string }) {
  const query = useQuery({
    queryKey: ["finance", "operations-analytics", start, end],
    queryFn: () => getGolfOperationsAnalytics({ start, end }),
    staleTime: 60_000,
  });
  if (query.isPending) return <LoadingState label="Loading golf operations analytics…" />;
  if (query.isError) return <ReportError message={getErrorMessage(query.error, "Couldn’t load analytics")} onRetry={() => void query.refetch()} />;
  const report = query.data;
  const { sales, previous, capacity, bands, play, flights } = report;

  return (
    <div className={styles.analytics}>
      {previous ? (
        <p className={styles.analyticsComparison}>Compared with {displayDate(previous.start)} – {displayDate(previous.end)}, the preceding period of equal length.</p>
      ) : (
        <p className={styles.analyticsComparison}>Reporting from {displayDate(report.period.start)} through {displayDate(report.period.end)}.{report.period.historyCapped ? " All-time analytics covers up to 10 years." : ""}</p>
      )}
      <dl className={styles.analyticsMetrics}>
        <Metric label="Net operations revenue" value={money(sales.netRevenue)} detail={changeLabel(sales.netRevenue, previous?.netRevenue)} />
        <Metric label="Annual dues after refunds" value={money(sales.annual.net)} detail={changeLabel(sales.annual.net, previous?.annual.net)} />
        <Metric label="Members with annual payments" value={count(sales.annualMembers)} detail={`${count(sales.annual.transactions)} recorded transactions`} />
        <Metric label="Tee-sheet fill" value={percent(capacity.reserved, capacity.capacity)} detail={`${count(capacity.reserved)} of ${count(capacity.capacity)} bookable seats`} />
      </dl>
      <div className={`${styles.analyticsGrid} ${styles.analyticsChartGrid}`}>
        <RevenueTrend report={report} />
        <RevenueMix sales={sales} />
      </div>
      <div className={`${styles.analyticsGrid} ${styles.analyticsChartGrid}`}>
        <TeeSheet key={`${start}:${end}`} bands={bands} />
        <BookingOutcomes sheet={capacity} />
      </div>
      {flights ? (
        <div className={`${styles.analyticsGrid} ${styles.analyticsEqualGrid}`}>
          <BookingFunnel sheet={capacity} play={play} />
          <RepeatFlights flights={flights} />
        </div>
      ) : <BookingFunnel sheet={capacity} play={play} />}
      {report.recommendations?.length ? <Priorities recommendations={report.recommendations} /> : null}
    </div>
  );
}
