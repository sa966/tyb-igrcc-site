"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { endOfMonth, format, isValid, parseISO, startOfMonth, startOfWeek, startOfYear, subDays, subMonths } from "date-fns";
import { CalendarDays, SlidersHorizontal, X } from "lucide-react";

import { downloadFinanceReport, downloadOperationsAnalytics, downloadSimpleReport, getFinanceReport, type FinanceFilters } from "@/api/agents/finance";
import { FilterMenu, PageTitle, SearchBox, TabNav } from "@/components/ops/page-kit";
import { LoadingState } from "@/components/ops/panel";
import { Button } from "@/components/ui/button";
import { usePaymentAccounts, usePaymentTypes } from "@/hooks/api/use-payments";
import { useUrlState } from "@/hooks/use-url-state";
import { getErrorMessage } from "@/lib/errors";

import { DownloadMenu, MultiFilter, ReportError, saveBlob } from "./ReportControls";
import { PaymentsTab, SplitTab, SubscriptionsTab, WalletsTab } from "./ReportDetails";
import { OperationsAnalytics } from "./OperationsAnalytics";
import { ReportOverview } from "./ReportOverview";
import styles from "./report.module.css";

const PERIODS = [
  { label: "Yesterday", value: "yesterday" },
  { label: "Today", value: "today" },
  { label: "This week", value: "week" },
  { label: "This month", value: "month" },
  { label: "Last month", value: "last_month" },
  { label: "This year", value: "year" },
  { label: "All time", value: "all" },
  { label: "Custom range", value: "custom" },
];

// Same channels and labels as apps/api/src/modules/finance/service.py.
const CHANNELS = [
  { value: "paystack", label: "Paystack" },
  { value: "manual", label: "Cash / transfer" },
  { value: "wallet", label: "TYB wallet" },
  { value: "wallet_credit", label: "Wallet credit by staff" },
];

const TABS = [
  { value: "summary", label: "Overview" },
  { value: "analytics", label: "Analytics" },
  { value: "payments", label: "Transactions" },
  { value: "annual", label: "Annual subscriptions" },
  { value: "teetimes", label: "Tee times" },
  { value: "split", label: "Payouts" },
  { value: "wallets", label: "Wallets" },
];

const DATE_INPUT =
  "h-8 rounded-md border border-input bg-background px-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
const ymd = (d: Date) => format(d, "yyyy-MM-dd");

const clubDate = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Lagos", year: "numeric", month: "2-digit", day: "2-digit" });
const TAB_VALUES = TABS.map((tab) => tab.value);
const PERIOD_VALUES = PERIODS.map((period) => period.value);

function rangeFor(period: string, from: string, to: string, today: string): { start: string; end: string } {
  const now = parseISO(today);
  switch (period) {
    case "yesterday":
      return { start: ymd(subDays(now, 1)), end: ymd(subDays(now, 1)) };
    case "today":
      return { start: ymd(now), end: ymd(now) };
    case "week":
      return { start: ymd(startOfWeek(now, { weekStartsOn: 1 })), end: ymd(now) };
    case "last_month": {
      const last = subMonths(now, 1);
      return { start: ymd(startOfMonth(last)), end: ymd(endOfMonth(last)) };
    }
    case "year":
      return { start: ymd(startOfYear(now)), end: ymd(now) };
    case "all":
      // The API starts "all" on the first payment day.
      return { start: "all", end: ymd(now) };
    case "custom":
      return { start: from, end: to };
    default:
      return { start: ymd(startOfMonth(now)), end: ymd(now) };
  }
}

function dateLabel(date: string) {
  return format(parseISO(date), "d MMM yyyy");
}

function reportDates(start: string, end: string) {
  if (start === "all") return `All time through ${dateLabel(end)}`;
  if (start === end) return dateLabel(end);
  return `${dateLabel(start)} – ${dateLabel(end)}`;
}

const csv = (value: string) => value.split(",").filter(Boolean);

export function FinancialReportClient() {
  const today = clubDate.format(new Date());
  const [tab, setTab] = useUrlState("tab", "summary", TAB_VALUES);
  const [period, setPeriod] = useUrlState("period", "month", PERIOD_VALUES);
  const [from, setFrom] = useUrlState("from", today);
  const [to, setTo] = useUrlState("to", today);
  const [totalParam, setTotalParam] = useUrlState("total", "no");
  const showTotal = totalParam === "yes";
  const [typesParam, setTypes] = useUrlState("types", "");
  const [channelsParam, setChannels] = useUrlState("channels", "");
  const [account, setAccount] = useUrlState("account", "");
  const [q, setQ] = useUrlState("q", "");
  const [search, setSearch] = useState(q);
  useEffect(() => {
    const timer = setTimeout(() => setQ(search.trim()), 400);
    return () => clearTimeout(timer);
  }, [search, setQ]);

  const [filtersOpen, setFiltersOpen] = useState(false);
  const sectionNav = useRef<HTMLDivElement>(null);
  const focusSection = useRef(false);
  useEffect(() => {
    if (!focusSection.current) return;
    focusSection.current = false;
    sectionNav.current?.querySelector<HTMLButtonElement>('button[aria-current="page"]')?.focus();
  }, [tab]);

  const isCollectionReport = tab === "annual" || tab === "teetimes";
  const isMainReport = !isCollectionReport && tab !== "split" && tab !== "analytics";
  const filters: FinanceFilters = {
    ...rangeFor(period, from, to, today),
    types: csv(typesParam),
    channels: csv(channelsParam),
    account,
    q,
  };
  const validRange = period !== "custom" || (
    /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(from) && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(to) &&
    isValid(parseISO(from)) && isValid(parseISO(to)) && from <= to && to <= today
  );
  const filterCount = [typesParam, channelsParam, account, q].filter(Boolean).length;
  const types = usePaymentTypes();
  const accounts = usePaymentAccounts();
  const query = useQuery({
    queryKey: ["finance", "report", filters],
    queryFn: () => getFinanceReport(filters),
    staleTime: 60_000,
    enabled: validRange && isMainReport,
  });
  const report = query.data;
  const resetKey = [filters.start, filters.end, typesParam, channelsParam, account, q].join("|");
  const dates = validRange ? reportDates(filters.start, filters.end) : "Check reporting dates";

  function clearFilters() {
    setTypes("");
    setChannels("");
    setAccount("");
    setSearch("");
    setQ("");
  }

  function exportReport(kind: "xlsx" | "pdf") {
    const { start, end } = filters;
    if (tab === "analytics") {
      return saveBlob(
        () => downloadOperationsAnalytics({ start, end }, kind),
        `golf-operations-${start}_${end}.${kind}`,
      );
    }
    if (isCollectionReport) {
      const annual = tab === "annual";
      const label = annual ? "annual-subscriptions" : "tee-times";
      return saveBlob(
        () => downloadSimpleReport({ start, end }, kind, annual ? "annual_subscription" : "tee_time", showTotal),
        `${label}-${start}_${end}${showTotal ? "-with-total" : ""}.${kind}`,
      );
    }
    return saveBlob(
      () => downloadFinanceReport(filters, kind),
      `financial-report-${report?.filters.start ?? start}_${report?.filters.end ?? end}.${kind}`,
    );
  }

  return (
    <div className={styles.report}>
      <PageTitle
        title="Financial report"
        actions={tab !== "split" ? (
          <DownloadMenu disabled={!validRange || (isMainReport && (!report || search.trim() !== q))} onDownload={exportReport} />
        ) : undefined}
      />

      <section className={styles.toolbar} aria-label="Report controls">
        <div className={styles.toolbarMain}>
          <div className={styles.period}>
            <CalendarDays aria-hidden className="size-[1.1rem] shrink-0 text-primary" />
            <div>
              <div className={styles.periodLabel}>Reporting period <span>·</span> WAT</div>
              <div className={styles.periodDate}>{dates}</div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <FilterMenu label="Period" value={period} onChange={setPeriod} options={PERIODS} defaultValue="month" />
            {isMainReport ? (
              <Button type="button" size="sm" variant={filterCount ? "secondary" : "outline"} aria-expanded={filtersOpen} aria-controls="finance-filters" onClick={() => setFiltersOpen(!filtersOpen)}>
                <SlidersHorizontal className="size-3.5" />
                Filters{filterCount ? ` (${filterCount})` : ""}
              </Button>
            ) : null}
            {isCollectionReport ? (
              <FilterMenu label="Totals" value={totalParam} onChange={setTotalParam} defaultValue="no" options={[
                { label: "Hide table total", value: "no" },
                { label: "Show table total", value: "yes" },
              ]} />
            ) : null}
          </div>
        </div>
        {period === "custom" ? (
          <div className={styles.toolbarFilters}>
            <label className="flex flex-wrap items-center gap-2 text-sm">From <input type="date" className={DATE_INPUT} value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></label>
            <label className="flex flex-wrap items-center gap-2 text-sm">To <input type="date" className={DATE_INPUT} value={to} min={from} max={today} onChange={(e) => setTo(e.target.value)} /></label>
          </div>
        ) : null}
        {isMainReport && filtersOpen ? (
          <div className={styles.toolbarFilters} id="finance-filters">
            <MultiFilter label="Payment type" options={(types.data ?? []).map((type) => ({ value: type.code, label: type.name }))} selected={csv(typesParam)} onChange={(next) => setTypes(next.join(","))} />
            <MultiFilter label="Paid by" options={CHANNELS} selected={csv(channelsParam)} onChange={(next) => setChannels(next.join(","))} />
            <FilterMenu
              label="Payment account"
              value={account}
              onChange={setAccount}
              options={[{ label: "All", value: "" }, ...(accounts.data ?? []).map((item) => ({ label: item.accountName, value: item.id }))]}
              defaultValue=""
            />
            <SearchBox value={search} onChange={setSearch} placeholder="Reference, member or amount" className="sm:w-64" />
            {filterCount || search ? <Button variant="ghost" size="sm" onClick={clearFilters}><X className="size-3.5" /> Clear filters</Button> : null}
          </div>
        ) : null}
      </section>

      <div ref={sectionNav} className={styles.sections}>
        <TabNav label="Financial report sections" tabs={TABS} value={tab} onChange={setTab} />
      </div>

      {!validRange ? (
        <ReportError message="Choose a start and end date in order, through today." />
      ) : tab === "analytics" ? (
        <OperationsAnalytics start={filters.start} end={filters.end} />
      ) : tab === "split" ? (
        <SplitTab start={filters.start} end={filters.end} />
      ) : isCollectionReport ? (
        <SubscriptionsTab start={filters.start} end={filters.end} showTotal={showTotal} kind={tab === "annual" ? "annualSubscription" : "teeTime"} />
      ) : query.isLoading ? (
        <LoadingState label="Loading financial report…" />
      ) : query.isError || !report ? (
        <ReportError message={getErrorMessage(query.error, "Couldn't load the financial report")} onRetry={() => void query.refetch()} />
      ) : tab === "payments" ? (
        <PaymentsTab key={resetKey} r={report} />
      ) : tab === "wallets" ? (
        <WalletsTab key={resetKey} r={report} />
      ) : (
        <ReportOverview
          key={resetKey}
          report={report}
          onSection={(section) => {
            focusSection.current = true;
            setTab(section);
          }}
        />
      )}
    </div>
  );
}
