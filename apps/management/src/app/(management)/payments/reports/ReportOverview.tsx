"use client";

import { useState } from "react";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import { format, parseISO } from "date-fns";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { FinanceReport } from "@/api/agents/finance";
import { EmptyState, Panel } from "@/components/ops/panel";
import { Button } from "@/components/ui/button";
import { count, money, ReportTable, sum, type Row } from "./ReportControls";
import styles from "./report.module.css";

const axisMoney = new Intl.NumberFormat("en-NG", { notation: "compact", maximumFractionDigits: 1 });
const netRevenue = (day: FinanceReport["daily"][number]) => Number(day.revenue) - Number(day.refunds);

function TrendChart({ days }: { days: FinanceReport["daily"] }) {
  const monthly = days.length > 62;
  const periods = new Map<string, { period: string; received: number; revenue: number }>();
  for (const day of days) {
    const period = monthly ? day.day.slice(0, 7) + "-01" : day.day;
    const point = periods.get(period) ?? { period, received: 0, revenue: 0 };
    point.received += Number(day.cashTotal);
    point.revenue += netRevenue(day);
    periods.set(period, point);
  }
  const points = Array.from(periods.values());
  const hasActivity = points.some((point) => point.received !== 0 || point.revenue !== 0);
  const tick = (value: string) => format(parseISO(value), monthly ? "MMM yy" : "d MMM");

  return (
    <Panel title="Collections and revenue" description={monthly ? "Monthly totals · NGN" : "Daily totals · NGN"}>
      {hasActivity ? (
        <>
          <ul className={styles.legend}>
            <li><span className={styles.barKey} /> Cash received</li>
            <li><span className={styles.lineKey} /> Net revenue</li>
          </ul>
          <div className={styles.chart} aria-label="Cash received and net revenue over the selected period">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0} initialDimension={{ width: 480, height: 230 }}>
              <ComposedChart data={points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }} accessibilityLayer>
                <CartesianGrid vertical={false} stroke="#e2e6de" />
                <XAxis dataKey="period" tickFormatter={tick} tick={{ fill: "#526455", fontSize: 11 }} tickLine={false} axisLine={false} minTickGap={24} />
                <YAxis width={59} tickFormatter={(value: number) => "₦" + axisMoney.format(value)} tick={{ fill: "#526455", fontSize: 11 }} tickLine={false} axisLine={false} tickCount={5} />
                <Tooltip
                  cursor={{ fill: "#e9ede4", opacity: 0.65 }}
                  contentStyle={{ background: "#fffefa", border: "1px solid #dbe1d6", borderRadius: 10, fontSize: 13, fontVariantNumeric: "tabular-nums" }}
                  labelFormatter={(label) => format(parseISO(String(label)), monthly ? "MMMM yyyy" : "d MMMM yyyy")}
                  formatter={(value) => money(value)}
                />
                <Bar dataKey="received" name="Cash received" fill="#a7bba2" maxBarSize={32} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                <Line type="linear" dataKey="revenue" name="Net revenue" stroke="#255642" strokeWidth={2.25} dot={points.length === 1} activeDot={{ r: 4 }} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </>
      ) : (
        <div className="p-5"><EmptyState label="No collections or revenue for this period." /></div>
      )}
    </Panel>
  );
}

function MoneyLines({ lines }: { lines: Array<{ label: string; value: number; total?: boolean }> }) {
  return (
    <dl className={styles.moneyLines}>
      {lines.map(({ label, value, total }) => (
        <div key={label} className={total ? styles.lineTotal : undefined}>
          <dt>{label}</dt>
          <dd>{money(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function CollectionsBreakdown({ report }: { report: FinanceReport }) {
  const { summary } = report;
  const channels = summary.cashByChannel.filter(([, amount]) => Number(amount) !== 0);
  const total = Number(summary.cashTotal);
  const walletTopups = total - Number(summary.cashForSales);
  return (
    <Panel title="Cash received" description="External payments, including wallet top-ups">
      <div className={styles.collectionBody}>
        {total > 0 ? (
          <div className={styles.channelBar} aria-hidden>
            {channels.map(([label, amount], index) => (
              <span key={label} data-color={index % 2} style={{ width: `${Math.max(0, Number(amount) / total * 100)}%` }} />
            ))}
          </div>
        ) : null}
        <dl className={styles.channels}>
          {summary.cashByChannel.map(([label, amount]) => (
            <div key={label}>
              <dt><span data-color={Math.max(0, channels.findIndex(([name]) => name === label)) % 2} />{label}</dt>
              <dd>{money(amount)}</dd>
            </div>
          ))}
        </dl>
        <MoneyLines lines={[
          { label: "Total cash received", value: total, total: true },
          { label: "Of which, wallet top-ups", value: walletTopups },
          { label: "Less fees paid by the club", value: -Number(summary.feesPaidByClub) },
          { label: "Cash after fees", value: summary.netCashAfterFees, total: true },
        ]} />
      </div>
    </Panel>
  );
}

function Statement({ report, onSection }: { report: FinanceReport; onSection: (section: string) => void }) {
  const { summary, wallet } = report;
  return (
    <section className={styles.statement} aria-label="Financial position">
      <div className={styles.statementMain}>
        <div>
          <div className={styles.statementLabel}>Net revenue</div>
          <p className={styles.headlineAmount}>{money(summary.revenueNet)}</p>
          <p className={styles.statementNote}>Sales after refunds, including purchases paid from wallets</p>
        </div>
        <Button type="button" variant="ghost" className={styles.statementAction} onClick={() => onSection("payments")}>
          View transactions <ArrowUpRight aria-hidden className="size-4" />
        </Button>
      </div>
      <dl className={styles.statementFigures}>
        <div><dt>Cash received</dt><dd>{money(summary.cashTotal)}</dd></div>
        <div><dt>Cash after fees</dt><dd>{money(summary.netCashAfterFees)}</dd></div>
        <div><dt>Wallet closing balance <span>· Club-wide</span></dt><dd>{money(wallet.closing)}</dd></div>
      </dl>
    </section>
  );
}

function AccountSummary({ report, onPayouts }: { report: FinanceReport; onPayouts: () => void }) {
  const rows = report.splitAccounts.map((account): Row => [
    account.account, account.bank, account.share, account.fees, account.netShare, account.paidOut, account.awaiting,
  ]);
  const settlementTotal = (key: "share" | "fees" | "netShare") => sum(report.splitAccounts.map((account) => account[key]));
  const payoutTotal = (key: "paidOut" | "awaiting") =>
    report.splitAccounts.some((account) => account[key] == null) ? null : sum(report.splitAccounts.map((account) => account[key]));

  return (
    <Panel
      title="Paystack settlements"
      description="Payment shares and actual payouts in the period"
      actions={<Button type="button" variant="outline" size="sm" onClick={onPayouts}>Reconcile payouts <ArrowUpRight aria-hidden className="size-3.5" /></Button>}
    >
      {report.splitAccountsError ? <p role="status" className="border-b border-border bg-amber-50 px-4 py-3 text-sm text-amber-950">Paystack payout figures are currently unavailable. Payment shares are still shown.</p> : null}
      <ReportTable
        header={["Account", "Bank", "Payment share", "Fees", "Share after fees", "Paid out", "Awaiting payout"]}
        rows={rows}
        total={rows.length > 1 ? ["Total", "", settlementTotal("share"), settlementTotal("fees"), settlementTotal("netShare"), payoutTotal("paidOut"), payoutTotal("awaiting")] : undefined}
        moneyCols={[2, 3, 4, 5, 6]}
      />
    </Panel>
  );
}

function DailyTotals({ days }: { days: FinanceReport["daily"] }) {
  const [open, setOpen] = useState(false);
  return (
    <details className={styles.daily} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Daily totals <ChevronDown aria-hidden className="size-4" /></summary>
      {open ? (
        <ReportTable
          header={["Date", "Cash received", "Into wallets", "Paid from wallets", "Net revenue"]}
          rows={days.map((day) => [format(parseISO(day.day), "d MMM yyyy"), day.cashTotal, day.intoWallets, day.fromWallets, netRevenue(day)])}
          total={days.length ? [
            "Total", sum(days.map((day) => day.cashTotal)), sum(days.map((day) => day.intoWallets)),
            sum(days.map((day) => day.fromWallets)), sum(days.map(netRevenue)),
          ] : undefined}
          moneyCols={[1, 2, 3, 4]}
          pageSize={31}
        />
      ) : null}
    </details>
  );
}

export function ReportOverview({ report, onSection }: { report: FinanceReport; onSection: (section: string) => void }) {
  const { summary, receivedByPurpose } = report;
  const purposeRows = receivedByPurpose.map((purpose): Row => [purpose.purpose, purpose.count, purpose.amount]);
  return (
    <>
      <Statement report={report} onSection={onSection} />
      <div className={styles.analysisGrid}>
        <TrendChart days={report.daily} />
        <CollectionsBreakdown report={report} />
      </div>
      <div className={styles.analysisGrid}>
        <Panel title="Collections by purpose" description="Cash received across Paystack and cash / transfer">
          <ReportTable
            header={["Purpose", "Payments", "Amount"]}
            rows={purposeRows}
            total={purposeRows.length ? ["Total", count(sum(receivedByPurpose.map((purpose) => purpose.count))), summary.cashTotal] : undefined}
            moneyCols={[2]}
            numberCols={[1]}
          />
        </Panel>
        <Panel title="Revenue and fees">
          <div className={styles.collectionBody}>
            <MoneyLines lines={[
              { label: "Sales paid directly", value: summary.cashForSales },
              { label: "Sales paid from wallets", value: summary.paidFromWallets },
              { label: "Less refunds", value: -Number(summary.refunds) },
              { label: "Net revenue", value: summary.revenueNet, total: true },
            ]} />
            <MoneyLines lines={[
              { label: "Charged through Paystack", value: summary.paystackCharged },
              { label: "Fees paid by customers", value: summary.feesPaidByCustomers },
              { label: "Fees paid by the club", value: summary.feesPaidByClub },
              { label: "Total Paystack fees", value: summary.paystackFees, total: true },
            ]} />
          </div>
        </Panel>
      </div>
      <AccountSummary report={report} onPayouts={() => onSection("split")} />
      <DailyTotals days={report.daily} />
    </>
  );
}
