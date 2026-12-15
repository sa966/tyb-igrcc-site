"use client";

import { AccountLink } from "@/components/ops/account-link";

import { useMemo } from "react";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import type { ColumnDef } from "@tanstack/react-table";
import { ChevronRight } from "lucide-react";

import type {
  WalletAccountRow,
  WalletAccountSort,
  WalletHolder,
  WalletSummary,
} from "@/api/schemas/wallet.schema";
import { useWalletAccounts, useWalletSummary } from "@/hooks/api/use-wallet";
import { AppDataTable } from "@/components/ui/app-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { Switch } from "@/components/ui/switch";
import { formatCurrency, formatDateTime } from "./wallet-utils";

export type WalletMemberRef = Pick<
  WalletHolder,
  "accountId" | "name" | "email" | "phone" | "tybid" | "membershipNumber"
>;

const SORT_OPTIONS: Array<{ label: string; value: WalletAccountSort }> = [
  { label: "Balance: high to low", value: "balance_desc" },
  { label: "Balance: low to high", value: "balance_asc" },
  { label: "Name", value: "name_asc" },
  { label: "Last activity", value: "last_activity_desc" },
];

const PAGE_SIZE = 20;

function memberIds(row: { tybid?: string | null; membershipNumber?: string | null }) {
  return [row.tybid, row.membershipNumber].filter(Boolean).join(" · ") || "—";
}

function StatCard({
  label,
  value,
  sub,
  children,
  isLoading,
}: {
  label: string;
  value?: string;
  sub?: React.ReactNode;
  children?: React.ReactNode;
  isLoading?: boolean;
}) {
  return (
    <div className="flex flex-col gap-1.5 rounded-lg border border-border bg-card p-5">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      {isLoading ? (
        <div className="h-8 w-32 animate-pulse rounded-md bg-muted" />
      ) : (
        <>
          {value !== undefined ? (
            <p className="text-2xl font-medium tabular-nums tracking-tight text-foreground">
              {value}
            </p>
          ) : null}
          {children}
          {sub ? <p className="text-xs text-muted-foreground">{sub}</p> : null}
        </>
      )}
    </div>
  );
}

function SplitLine({ label, amount }: { label: string; amount: number }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="text-lg font-medium tabular-nums tracking-tight text-foreground">
        {formatCurrency(amount)}
      </span>
    </div>
  );
}

function WalletStats({ summary, isLoading }: { summary?: WalletSummary; isLoading: boolean }) {
  const s = summary;
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="Total held in wallets"
        isLoading={isLoading}
        value={formatCurrency(s?.totalBalance)}
        sub={`${(s?.fundedWallets ?? 0).toLocaleString()} funded of ${(s?.totalWallets ?? 0).toLocaleString()} wallets`}
      />
      <StatCard
        label="Average funded balance"
        isLoading={isLoading}
        value={formatCurrency(s?.averageBalance)}
        sub="Across wallets with a balance"
      />
      <StatCard
        label="Top-ups this month"
        isLoading={isLoading}
        sub={
          <>
            All time: {formatCurrency(s?.topupsAllTime.paystack)} Paystack ·{" "}
            {formatCurrency(s?.topupsAllTime.manual)} manual
          </>
        }
      >
        <div className="flex flex-col gap-0.5">
          <SplitLine label="Paystack" amount={s?.topupsThisMonth.paystack ?? 0} />
          <SplitLine label="Manual" amount={s?.topupsThisMonth.manual ?? 0} />
        </div>
      </StatCard>
      <StatCard
        label="Spent from wallets this month"
        isLoading={isLoading}
        value={formatCurrency(s?.spendThisMonth)}
        sub={`All time: ${formatCurrency(s?.spendAllTime)}`}
      />
    </div>
  );
}

function TopHolders({
  holders,
  isLoading,
  onSelect,
}: {
  holders: WalletHolder[];
  isLoading: boolean;
  onSelect: (member: WalletMemberRef) => void;
}) {
  return (
    <div className="flex flex-col gap-4 rounded-lg border border-border bg-card p-5">
      <div className="flex flex-col gap-0.5">
        <p className="text-sm font-medium text-foreground">Top wallet holders</p>
        <p className="text-xs text-muted-foreground">Members holding the most wallet cash</p>
      </div>
      {isLoading ? (
        <div className="flex flex-col gap-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={`holder-skeleton-${i}`} className="h-11 animate-pulse rounded-md bg-muted" />
          ))}
        </div>
      ) : holders.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">
          No member has a wallet balance yet.
        </p>
      ) : (
        <ol className="flex flex-col overflow-hidden rounded-lg border border-border">
          {holders.map((holder, index) => (
            <li key={holder.accountId} className="flex items-center gap-3 border-b border-border px-4 py-2.5 last:border-b-0">
                <span className="w-5 shrink-0 text-xs font-medium tabular-nums text-muted-foreground">
                  {index + 1}
                </span>
                <div className="flex min-w-0 flex-1 flex-col">
                  <AccountLink accountId={holder.accountId} className="truncate text-sm">
                    {holder.name || holder.email || "Unnamed member"}
                  </AccountLink>
                  <span className="truncate text-xs text-muted-foreground">
                    {memberIds(holder)}
                  </span>
                </div>
                <span className="shrink-0 text-sm font-medium tabular-nums text-foreground">
                  {formatCurrency(holder.balance)}
                </span>
                <button type="button" aria-label={`Open wallet for ${holder.name || "member"}`}
                  onClick={() => onSelect(holder)} className="grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground">
                  <ChevronRight className="size-4" />
                </button>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function MemberWallets({ onSelect }: { onSelect: (member: WalletMemberRef) => void }) {
  const [search, setSearchRaw] = useUrlState("q", "");
  const q = useDebouncedValue(search.trim());
  const [sort, setSort] = useUrlState<WalletAccountSort>("sort", "balance_desc");
  const [funded, setFunded] = useUrlState("funded", "");
  const fundedOnly = funded === "1";
  const setFundedOnly = (value: boolean) => setFunded(value ? "1" : "");
  const [page, setPage] = useUrlNumber("page", 1);
  const setSearch = (value: string) => {
    setSearchRaw(value);
    setPage(1);
  };

  const query = useWalletAccounts({
    q,
    sort,
    fundedOnly,
    page,
    pageSize: PAGE_SIZE,
  });
  const rows = query.data?.items ?? [];
  const totals = query.data?.totals ?? { balance: 0, count: 0 };

  const columns: ColumnDef<WalletAccountRow, unknown>[] = useMemo(
    () => [
      {
        id: "member",
        header: "Member",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex min-w-0 flex-col">
            <AccountLink accountId={row.original.accountId} className="truncate">
              {row.original.name || "Unnamed member"}
            </AccountLink>
            <span className="truncate text-xs text-muted-foreground">
              {row.original.email || row.original.phone || "—"}
            </span>
          </div>
        ),
      },
      {
        id: "ids",
        header: "Membership ID",
        enableSorting: false,
        cell: ({ row }) => <span className="text-muted-foreground">{memberIds(row.original)}</span>,
      },
      {
        id: "lastActivity",
        header: "Last activity",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="text-muted-foreground">
            {formatDateTime(row.original.lastActivityAt)}
          </span>
        ),
      },
      {
        id: "balance",
        header: "Balance",
        enableSorting: false,
        meta: { align: "right" },
        cell: ({ row }) => (
          <span className="font-medium tabular-nums text-foreground">
            {formatCurrency(row.original.balance)}
          </span>
        ),
      },
    ],
    [],
  );

  return (
    <AppDataTable<WalletAccountRow>
      columns={columns}
      data={rows}
      isLoading={query.isLoading || query.isFetching}
      onRowClick={onSelect}
      selection={{ getRowId: (r) => r.accountId, exportName: "wallets" }}
      header={
        <div className="flex flex-col gap-0.5">
          <p className="text-sm font-medium text-foreground">Member wallets</p>
          <p className="text-xs text-muted-foreground">
            Open a wallet to view its transaction history
          </p>
        </div>
      }
      search={{
        value: search,
        onChange: setSearch,
        placeholder: "Name, email, phone or Membership ID",
      }}
      filters={
        <>
          <FilterSelect
            label="Sort"
            value={sort}
            onChange={(value) => {
              setSort(value as WalletAccountSort);
              setPage(1);
            }}
            options={SORT_OPTIONS}
          />
          <label className="flex items-center gap-2 text-xs font-semibold text-muted-foreground">
            <Switch
              checked={fundedOnly}
              onCheckedChange={(checked) => {
                setFundedOnly(checked);
                setPage(1);
              }}
            />
            Funded only
          </label>
        </>
      }
      emptyState={{
        title: q || fundedOnly ? "No wallets match" : "No member wallets yet",
        description:
          q || fundedOnly
            ? "Try a different search or filter."
            : "Wallets appear once a member opens or funds theirs.",
      }}
      pagination={{
        page,
        pageSize: PAGE_SIZE,
        total: query.data?.total ?? 0,
        onPageChange: setPage,
        label: "Wallets",
      }}
      footer={
        rows.length > 0 ? (
          <div className="flex items-center justify-between rounded-lg bg-muted/60 px-4 py-3 text-sm">
            <span className="font-medium text-foreground">
              Total ({totals.count.toLocaleString()} {totals.count === 1 ? "member" : "members"})
            </span>
            <span className="font-semibold tabular-nums text-foreground">
              {formatCurrency(totals.balance)}
            </span>
          </div>
        ) : null
      }
    />
  );
}

export function WalletOverviewPanel({
  onSelect,
  findGolfer,
}: {
  onSelect: (member: WalletMemberRef) => void;
  findGolfer: React.ReactNode;
}) {
  const summaryQuery = useWalletSummary();
  return (
    <div className="flex flex-col gap-5">
      <WalletStats summary={summaryQuery.data} isLoading={summaryQuery.isLoading} />
      <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
        <TopHolders
          holders={summaryQuery.data?.topHolders ?? []}
          isLoading={summaryQuery.isLoading}
          onSelect={onSelect}
        />
        {findGolfer}
      </div>
      <MemberWallets onSelect={onSelect} />
    </div>
  );
}
