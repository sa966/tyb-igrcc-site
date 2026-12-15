"use client";

import { Fragment } from "react";
import { AccountLink } from "@/components/ops/account-link";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";

import { downloadPayouts, getPayouts, getPayoutTransactions, getSimpleReport, type FinanceReport, type PayoutsReport } from "@/api/agents/finance";
import { FilterMenu } from "@/components/ops/page-kit";
import { EmptyState, LoadingState, Metric, Panel } from "@/components/ops/panel";
import { AppTablePagination } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";

import { count, DownloadMenu, money, PAGE, ReportError, ReportStatus, ReportTable, saveBlob, sum, when, type Row } from "./ReportControls";

/** One kind of payment (annual subscriptions, or tee times): every collected payment, with its total. */
export function SubscriptionsTab({ start, end, kind, showTotal }: { start: string; end: string; kind: "annualSubscription" | "teeTime"; showTotal: boolean }) {
  const [page, setPage] = useUrlNumber(`${kind}_page`, 1);
  const query = useQuery({
    queryKey: ["finance", "simple-report", start, end],
    queryFn: () => getSimpleReport({ start, end }),
    staleTime: 60_000,
  });
  const d = query.data;
  if (query.isLoading) return <LoadingState />;
  if (query.isError || !d) {
    return (
      <ReportError message={getErrorMessage(query.error, "Couldn't load the report")} onRetry={() => void query.refetch()} />
    );
  }
  const table = (section: typeof d.annualSubscription): { rows: Row[]; total: Row | undefined } => {
    const rows = section.rows.map((x): Row => [x.date, <div key={x.reference} className="space-y-1">
      <AccountLink accountId={x.accountId}>{x.member}{x.membershipNumber ? ` (${x.membershipNumber})` : ""}</AccountLink>
      {x.paidByMember ? <p className="text-xs text-muted-foreground">Paid by <AccountLink accountId={x.payerAccountId}>{x.paidByMember}</AccountLink></p> : null}
    </div>, x.reference, x.channel, Number(x.amount), -Number(x.refunded), Number(x.amount) - Number(x.refunded)]);
    return { rows, total: rows.length ? [`Total (${section.count} payments)`, "", "", "", section.amount, -Number(section.refunded), section.net] : undefined };
  };
  const section = d[kind];
  const label = kind === "annualSubscription" ? "Annual subscriptions" : "Tee times";
  const { rows, total } = table(section);
  return (
    <>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Metric label="Collected" value={money(section.amount)} sub={`${count(section.count)} payments`} />
        <Metric label="Refunded" value={money(section.refunded)} />
        <Metric label="Net collected" value={money(section.net)} tone="ok" />
      </div>
      <Panel title={label}>
        <ReportTable pagination={{ page, setPage }} header={["Date", "Member", "Reference", "Channel", "Collected", "Refunded", "Net"]} rows={rows} total={showTotal ? total : undefined} moneyCols={[4, 5, 6]} />
      </Panel>
    </>
  );
}

export function PaymentsTab({ r }: { r: FinanceReport }) {
  const [status, setStatus] = useUrlState("status", "");
  const [page, setPage] = useUrlNumber("payment_page", 1);
  const statuses = Array.from(new Set(r.payments.map((p) => p.status))).sort();
  const rows = r.payments
    .filter((p) => !status || p.status === status)
    .map((p): Row => [when(p.date), p.reference, <AccountLink key="payer" accountId={p.accountId}>{p.payer || (p.accountId ? "View account" : "—")}</AccountLink>, p.type, p.channel, <ReportStatus key="status" status={p.status} />, p.amount, p.fee]);
  return (
    <Panel
      title="Payments"
      actions={
        <div className="flex items-center gap-3">
          <FilterMenu label="Status" value={status} onChange={(value) => { setStatus(value); setPage(1); }} options={[{ label: "All", value: "" }, ...statuses.map((s) => ({ label: s, value: s }))]} defaultValue="" />
          <span className="text-xs text-muted-foreground">{count(rows.length)}</span>
        </div>
      }
    >
      <ReportTable
        pagination={{ page, setPage }}
        header={["Date", "Reference", "Payer", "Purpose", "Paid by", "Status", "Amount", "Paystack fee"]}
        rows={rows}
        moneyCols={[6, 7]}
        total={rows.length ? ["Total", "", "", "", "", "", sum(rows.map((row) => Number(row[6]))), sum(rows.map((row) => Number(row[7] ?? 0)))] : undefined}
      />
    </Panel>
  );
}

function PayoutTransactions({ id }: { id: number }) {
  const query = useQuery({ queryKey: ["finance", "payout", id], queryFn: () => getPayoutTransactions(id), staleTime: 5 * 60_000 });
  if (query.isLoading) return <LoadingState />;
  if (query.isError) return <p className="text-sm text-muted-foreground">{getErrorMessage(query.error, "Couldn't load the transactions")}</p>;
  return (
    <ReportTable
      header={["Member", "Reference", "Paid at", "Purpose", "Amount"]}
      rows={(query.data ?? []).map((t): Row => [<AccountLink key="payer" accountId={t.accountId}>{t.payer || t.customer || "—"}</AccountLink>, t.reference, when(t.paidAt), t.type, t.amount])}
      moneyCols={[4]}
      pageSize={20}
    />
  );
}

function PayoutsTable({ payouts }: { payouts: PayoutsReport["payouts"] }) {
  const [page, setPage] = useUrlNumber("payout_page", 1);
  const [open, setOpen] = useUrlNumber("settlement", 0);
  if (!payouts.length) return <EmptyState label="No payouts in this period." />;
  const currentPage = Math.min(page, Math.ceil(payouts.length / PAGE));
  const shown = payouts.slice((currentPage - 1) * PAGE, currentPage * PAGE);
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="w-12"><span className="sr-only">Transactions</span></TableHead>
              {["Date", "Account", "Status", "Transactions", "Gross", "Fees", "Net paid"].map((h, i) => (
                <TableHead key={h} className={cn("whitespace-nowrap", i >= 3 && "text-right")}>
                  {h}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((p) => (
              <Fragment key={`${p.accountKey}-${p.id}`}>
                <TableRow>
                  <TableCell>
                    <Button variant="ghost" size="icon" aria-label={`Transactions for payout ${p.id}`} aria-expanded={open === p.id}
                      onClick={() => setOpen(open === p.id ? 0 : p.id)}>
                      {open === p.id ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
                    </Button>
                  </TableCell>
                  <TableCell className="whitespace-nowrap">{when(p.date)}</TableCell>
                  <TableCell>{p.account}</TableCell>
                  <TableCell><ReportStatus status={p.status} /></TableCell>
                  <TableCell className="text-right tabular-nums">{count(p.transactions)}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(p.gross)}</TableCell>
                  <TableCell className="text-right tabular-nums">{money(p.fees)}</TableCell>
                  <TableCell className="text-right tabular-nums font-medium">{money(p.net)}</TableCell>
                </TableRow>
                {open === p.id ? (
                  <TableRow>
                    <TableCell colSpan={8} className="bg-muted/30">
                      <PayoutTransactions id={p.id} />
                    </TableCell>
                  </TableRow>
                ) : null}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      </div>
      {payouts.length > PAGE ? <AppTablePagination page={currentPage} pageSize={PAGE} total={payouts.length} onPageChange={setPage} label="Payouts" /> : null}
    </div>
  );
}

export function SplitTab({ start, end }: { start: string; end: string }) {
  const [account, setAccount] = useUrlState("payout", "all");
  const query = useQuery({
    queryKey: ["finance", "payouts", start, end, account],
    queryFn: () => getPayouts({ start, end, account }),
    staleTime: 60_000,
  });
  const p = query.data;
  const rec = p?.reconciliation;
  const differences: Row[] = rec
    ? [
        ...rec.missingFromOurs.map((m): Row => ["Not in our records", when(m.paidAt), m.reference, m.customer, "", m.amount]),
        ...rec.statusDiffers.map((m): Row => ["Not marked paid by us", when(m.paidAt), m.reference, <AccountLink key="payer" accountId={m.accountId}>{m.payer || m.customer || "—"}</AccountLink>, m.ourStatus, m.amount]),
        ...rec.notAtPaystack.map((m): Row => ["Not successful at Paystack", when(m.paidAt), m.reference, "", m.ourStatus, m.amount]),
      ]
    : [];
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <FilterMenu
          label="Paystack account"
          value={account}
          onChange={setAccount}
          options={[{ label: "All", value: "all" }, ...(p?.accounts ?? []).map((a) => ({ label: a.name, value: a.key }))]}
          defaultValue="all"
        />
        <DownloadMenu
          disabled={!p}
          onDownload={(kind) => saveBlob(() => downloadPayouts({ start, end, account }, kind), `payouts-${account}-${start}_${end}.${kind}`)}
        />
      </div>
      {query.isLoading ? (
        <LoadingState />
      ) : query.isError || !p ? (
        <ReportError message={getErrorMessage(query.error, "Couldn't load payouts from Paystack")} onRetry={() => void query.refetch()} />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {p.summary.map((s) => (
              <div key={s.key} className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4">
                <div>
                  <p className="text-sm font-semibold text-foreground">{s.account}</p>
                  {s.bank ? <p className="text-xs text-muted-foreground">{s.bank}</p> : null}
                </div>
                <dl className="grid grid-cols-3 gap-2 text-sm">
                  <div>
                    <dt className="text-xs text-muted-foreground">Payouts</dt>
                    <dd className="tabular-nums">{count(s.payouts)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Net paid</dt>
                    <dd className="tabular-nums font-medium">{money(Number(s.net) - Number(s.pending))}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">Awaiting</dt>
                    <dd className="tabular-nums">{money(s.pending)}</dd>
                  </div>
                </dl>
              </div>
            ))}
          </div>
          <Panel title="Payouts">
            <PayoutsTable key={account} payouts={p.payouts} />
          </Panel>
          {rec ? (
            <Panel title="Paystack reconciliation" description="Compares successful Paystack transactions with the club’s records">
              <ReportTable
                header={["Item", "Count", "Amount"]}
                numberCols={[1]}
                moneyCols={[2]}
                pageSize={500}
                rows={[
                  ["Successful at Paystack", rec.paystack.count, rec.paystack.gross],
                  ["Paystack fees", null, rec.paystack.fees],
                  ["Matched to our records", rec.matched.count, rec.matched.amount],
                  ["Not in our records", rec.missingFromOurs.length, sum(rec.missingFromOurs.map((m) => m.amount))],
                  ["Not marked paid by us", rec.statusDiffers.length, sum(rec.statusDiffers.map((m) => m.amount))],
                  ["Not successful at Paystack", rec.notAtPaystack.length, sum(rec.notAtPaystack.map((m) => m.amount))],
                ]}
              />
              {differences.length ? (
                <div className="mt-4">
                  <ReportTable header={["Difference", "Date", "Reference", "Customer", "Our status", "Amount"]} rows={differences} moneyCols={[5]} />
                </div>
              ) : null}
            </Panel>
          ) : null}
        </>
      )}
    </>
  );
}

export function WalletsTab({ r }: { r: FinanceReport }) {
  const [movement, setMovement] = useUrlState("movement", "");
  const [page, setPage] = useUrlNumber("wallet_page", 1);
  const w = r.wallet;
  const movements = Array.from(new Set(r.walletLedger.map((l) => l.movement))).sort();
  const rows = r.walletLedger
    .filter((l) => !movement || l.movement === movement)
    .map((l): Row => [when(l.date), <AccountLink key="member" accountId={l.accountId}>{l.member || "View account"}</AccountLink>, l.movement, l.amount, l.balanceAfter]);
  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Metric label="Brought forward" value={money(w.opening)} />
        <Metric label="Added" value={money(sum([w.topupPaystack.amount, w.topupStaff.amount, w.refunds.amount]))} />
        <Metric label="Spent" value={money(sum([w.spend.amount, w.debitStaff.amount]))} />
        <Metric label="Closing balance" value={money(w.closing)} sub="All club wallets" tone="ok" />
      </div>
      <Panel title="Wallet movement" description="Opening balance, credits and debits across all member wallets">
        <ReportTable
          header={["Movement", "Entries", "Amount"]}
          rows={[
            ["Opening balance", null, w.opening],
            ["Top-ups through Paystack", w.topupPaystack.count, w.topupPaystack.amount],
            ["Top-ups and credits by staff", w.topupStaff.count, w.topupStaff.amount],
            ["Refunds to wallets", w.refunds.count, w.refunds.amount],
            ["Purchases from wallets", w.spend.count, -Number(w.spend.amount)],
            ["Debits by staff", w.debitStaff.count, -Number(w.debitStaff.amount)],
          ]}
          total={["Closing balance", null, w.closing]}
          moneyCols={[2]}
          numberCols={[1]}
        />
      </Panel>
      <Panel
        title="Wallet ledger"
        description="Club-wide activity for the selected dates"
        actions={
          <div className="flex items-center gap-3">
            <FilterMenu label="Movement" value={movement} onChange={(value) => { setMovement(value); setPage(1); }} options={[{ label: "All", value: "" }, ...movements.map((m) => ({ label: m, value: m }))]} defaultValue="" />
            <span className="text-xs text-muted-foreground">{count(rows.length)}</span>
          </div>
        }
      >
        <ReportTable pagination={{ page, setPage }} header={["Date", "Member", "Movement", "Amount", "Balance after"]} rows={rows} moneyCols={[3, 4]} />
      </Panel>
    </>
  );
}
