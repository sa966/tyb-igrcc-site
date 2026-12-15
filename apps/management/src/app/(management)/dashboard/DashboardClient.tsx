"use client";

import Link from "next/link";
import { ArrowRight, ChartNoAxesColumn, Flag, RefreshCw } from "lucide-react";
import { useState } from "react";

import type { DashboardOverviewMetrics, DashboardTournamentSummary } from "@/api/agents/dashboard";
import { DailyPaymentsChart } from "@/components/dashboard/daily-payments-chart";
import { RevenueChart } from "@/components/dashboard/revenue-chart";
import { WalletOverviewCard } from "@/components/dashboard/wallet-overview-card";
import { EmptyState, LoadingState, Panel } from "@/components/ops/panel";
import { TabNav } from "@/components/ops/page-kit";
import { Button } from "@/components/ui/button";
import { useDashboardDataContext } from "@/contexts/dashboard-data-context";
import { useStarterBookings } from "@/hooks/api/use-tee-times";
import { useMyAccess } from "@/hooks/use-access";
import { getCheckInStatus } from "@/lib/check-in-status";
import { canAccessRoute } from "@/lib/roles";

const currency = process.env.NEXT_PUBLIC_DEFAULT_CURRENCY ?? "NGN";
const numbers = new Intl.NumberFormat("en-NG");
const money = new Intl.NumberFormat("en-NG", { style: "currency", currency, maximumFractionDigits: 0 });
const fullDate = new Intl.DateTimeFormat("en-GB", { dateStyle: "full", timeZone: "UTC" });
const shortDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

function ClubFigures({ metrics }: { metrics?: DashboardOverviewMetrics }) {
  const figures = [
    { label: "Golfers", value: metrics?.golferAccounts, note: metrics?.appUsers == null ? null : `${numbers.format(metrics.appUsers)} can sign in` },
    { label: "Active members", value: metrics?.activeMemberships, note: metrics?.pendingMemberships == null ? null : `${numbers.format(metrics.pendingMemberships)} awaiting payment or approval` },
    { label: "Tee time revenue this month", value: metrics?.teeTimeRevenueMonthByTeeDate, currency: true, note: [
      metrics?.confirmedTeeTimeBookingsMonth == null ? null : `${numbers.format(metrics.confirmedTeeTimeBookingsMonth)} confirmed bookings`,
      metrics?.teeTimeRevenue == null ? null : `${money.format(metrics.teeTimeRevenue)} all time`,
    ].filter(Boolean).join(" · ") },
  ];

  return (
    <dl aria-label="Club figures" className="grid divide-y divide-border rounded-xl border border-border bg-card sm:grid-cols-3 sm:divide-x sm:divide-y-0">
      {figures.map(({ label, value, note, currency }) => (
        <div key={label} className="min-w-0 px-5 py-4 sm:px-6 sm:py-5">
          <dt className="text-sm font-medium text-muted-foreground">{label}</dt>
          <dd className="mt-1 break-words text-2xl font-semibold tracking-tight tabular-nums sm:text-3xl">
            {value == null ? "—" : (currency ? money : numbers).format(value)}
          </dd>
          {note ? <dd className="mt-1 text-xs text-muted-foreground">{note}</dd> : null}
        </div>
      ))}
    </dl>
  );
}

function TodayAtTheClub({ today, href }: { today: string; href: string }) {
  const bookings = useStarterBookings({ teeDate: today }, { refreshWindow: true });
  const counts = { bookings: 0, ready: 0, checkedIn: 0 };
  for (const booking of bookings.data ?? []) {
    const { kind } = getCheckInStatus(booking);
    if (kind === "cancelled") continue;
    counts.bookings += 1;
    if (kind === "ready") counts.ready += 1;
    if (kind === "checked_in") counts.checkedIn += 1;
  }

  return (
    <Panel
      title="Today’s tee sheet"
      actions={<Button asChild variant="ghost" size="sm"><Link href={href}>Open tee sheet <ArrowRight className="size-4" /></Link></Button>}
    >
      {bookings.isPending ? <LoadingState label="Loading today’s bookings…" /> : bookings.isError ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
          Couldn’t load today’s bookings.
          <Button variant="outline" size="sm" onClick={() => void bookings.refetch()}>Retry</Button>
        </div>
      ) : (
        <dl className="grid grid-cols-3 divide-x divide-border py-2">
          {([[counts.bookings, "Bookings"], [counts.ready, "Ready"], [counts.checkedIn, "Checked in"]] as const).map(([value, label]) => (
            <div key={label} className="px-3 py-3 sm:px-5">
              <dt className="text-xs text-muted-foreground sm:text-sm">{label}</dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">{numbers.format(value)}</dd>
            </div>
          ))}
        </dl>
      )}
    </Panel>
  );
}

function TournamentList({ events, today, pending }: {
  events: DashboardTournamentSummary[];
  today: string;
  pending: boolean;
}) {
  const upcoming = events.filter((event) => {
    const status = event.status.toLowerCase();
    return event.tournamentId && /^\d{4}-\d{2}-\d{2}$/.test(event.startDate) &&
      (event.endDate || event.startDate) >= today && !["draft", "cancelled", "completed"].includes(status);
  }).slice(0, 3);

  return (
    <Panel title="Tournaments" actions={
      <Button variant="ghost" size="sm" asChild><Link href="/tournaments">All events <ArrowRight className="size-4" /></Link></Button>
    }>
      {pending ? <LoadingState label="Loading tournaments…" /> : upcoming.length ? (
        <ul className="divide-y divide-border">
          {upcoming.map((event) => (
            <li key={event.tournamentId}>
              <Link href={`/tournaments/${encodeURIComponent(event.tournamentId)}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-muted focus-visible:outline focus-visible:-outline-offset-2">
                <span className="min-w-0">
                  <span className="block text-sm font-medium">{event.tournamentName}</span>
                  <time className="text-xs text-muted-foreground" dateTime={event.startDate}>{shortDate.format(new Date(event.startDate))}</time>
                </span>
                <ArrowRight className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      ) : <EmptyState label="No upcoming events to show." />}
    </Panel>
  );
}

export function DashboardClient({ today }: { today: string }) {
  const { data, isError, isFetching, refetch } = useDashboardDataContext();
  const { data: access } = useMyAccess();
  const [financeView, setFinanceView] = useState("revenue");
  const ready = data && !data.hasPartialData ? data : undefined;
  const teeSheetPath = canAccessRoute(access, "/starter") ? "/starter" : canAccessRoute(access, "/tee-times") ? "/tee-times" : null;
  const teeSheetHref = teeSheetPath ? `${teeSheetPath}?date=${today}` : null;
  const showTournaments = canAccessRoute(access, "/tournaments");
  const links = [
    { href: "/rounds", label: "App rounds", Icon: Flag },
    { href: "/dashboard/app-statistics", label: "App statistics", Icon: ChartNoAxesColumn },
  ].filter(({ href }) => canAccessRoute(access, href));

  return (
    <div className="space-y-6">
      <header
        className="flex min-h-44 flex-wrap items-end justify-between gap-5 overflow-hidden rounded-xl bg-[#153a2e] p-5 text-white sm:p-7"
        style={{ backgroundImage: "linear-gradient(90deg, #153a2e 15%, #153a2e 35%, #153a2e60), url('/images/golf-course.webp')", backgroundSize: "cover, cover", backgroundPosition: "center, center 54%" }}
      >
        <div>
          <time dateTime={today} className="text-sm font-medium text-emerald-50">{fullDate.format(new Date(today))}</time>
          <h1 className="mt-2 font-serif text-4xl font-normal tracking-tight text-white sm:text-5xl">Club dashboard</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => void refetch()} disabled={isFetching}>
            <RefreshCw className="size-4" /> {isFetching ? "Refreshing…" : "Refresh"}
          </Button>
        </div>
      </header>

      {links.length ? (
        <nav aria-label="Dashboard shortcuts" className="flex flex-wrap gap-2">
          {links.map(({ href, label, Icon }) => (
            <Button key={href} asChild variant="outline" size="sm"><Link href={href}><Icon className="size-4" /> {label}</Link></Button>
          ))}
        </nav>
      ) : null}

      {teeSheetHref || (showTournaments && !isError) ? (
        <section aria-label="Club operations" className={teeSheetHref && showTournaments && !isError ? "grid gap-4 lg:grid-cols-2" : "grid gap-4"}>
          {teeSheetHref ? <TodayAtTheClub today={today} href={teeSheetHref} /> : null}
          {showTournaments && !isError ? <TournamentList events={ready?.derived.upcomingTournaments ?? []} today={today} pending={!ready} /> : null}
        </section>
      ) : null}

      {isError ? <p role="alert" className="rounded-md border border-destructive/25 px-4 py-3 text-sm text-destructive">Couldn’t refresh the club figures. Use Refresh to try again.</p> : null}
      <ClubFigures metrics={ready?.metrics} />

      <section aria-labelledby="dashboard-finance" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="dashboard-finance" className="text-xl font-semibold tracking-tight">Finance</h2>
          {canAccessRoute(access, "/payments/reports") ? <Button asChild variant="outline" size="sm"><Link href="/payments/reports">Financial report <ArrowRight className="size-4" /></Link></Button> : null}
        </div>
        {ready ? (
          <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div className="min-w-0 space-y-3">
              <TabNav label="Finance views" value={financeView} onChange={setFinanceView} tabs={[
                { label: "Revenue", value: "revenue" },
                { label: "Daily payments", value: "payments" },
              ]} />
              {financeView === "revenue" ? (
                <RevenueChart data={ready.derived.paymentSeries} paystack={ready.metrics.paystackRevenueThisYear ?? 0} manual={ready.metrics.manualRevenueThisYear ?? 0} currency={currency} />
              ) : <DailyPaymentsChart payments={ready.payments} currency={currency} />}
            </div>
            <div className="min-w-0 xl:pt-12"><WalletOverviewCard metrics={ready.metrics} currency={currency} /></div>
          </div>
        ) : isError ? <EmptyState label="Finance figures are unavailable." /> : <LoadingState label="Loading finance…" />}
      </section>
    </div>
  );
}
