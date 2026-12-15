"use client";

import { DetailHeader } from "@/components/ops/detail-header";
import { AccountLink } from "@/components/ops/account-link";
import { EmptyState, LoadingState } from "@/components/ops/panel";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { PageTitle } from "@/components/ops/page-kit";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { useMemo, useState } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowLeft, HandCoins, Search } from "lucide-react";
import { toast } from "sonner";

import { accountSchema, type Account } from "@/api/schemas/accounts.schema";
import type { WalletCreditData, WalletTransaction } from "@/api/schemas/wallet.schema";
import { useAccountProfile, useAccounts } from "@/hooks/api/use-accounts";
import {
  useAdminWalletBalance,
  useAdminWalletTransactions,
} from "@/hooks/api/use-wallet";
import { useMe } from "@/hooks/use-me";
import { AppDataTable, AppTablePagination } from "@/components/ui/app-table";
import { FilterSelect } from "@/components/ui/filter-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { accountDisplayName, formatCurrency, formatDateTime } from "./wallet-utils";
import { WalletReceipt } from "./WalletReceipt";
import { WalletAdjustmentDialog } from "./WalletAdjustmentDialog";
import { WalletOverviewPanel, type WalletMemberRef } from "./WalletOverview";
import { useCanManage } from "@/hooks/use-access";

// The detail view works off an Account; build a minimal one from a wallet row.
function memberToAccount(member: WalletMemberRef): Account | null {
  const raw = {
    id: member.accountId,
    first_name: member.name ?? undefined,
    email: member.email ?? null,
    phone_number: member.phone ?? null,
    membership_number: member.membershipNumber ?? null,
  };
  const parsed = accountSchema.safeParse(raw);
  if (parsed.success) return parsed.data;
  const retry = accountSchema.safeParse({ ...raw, email: null });
  return retry.success ? retry.data : null;
}

const EMPTY_STATE = {
  title: "No transactions match this view",
};

const TYPE_BADGES: Record<string, string> = {
  topup: "bg-emerald-50 text-emerald-700",
  debit: "bg-red-50 text-red-700",
  refund: "bg-amber-50 text-amber-700",
};

const PAGE_SIZE = 25;

const MOVEMENT_OPTIONS = [
  { label: "All", value: "all" },
  { label: "Top-up", value: "topup" },
  { label: "Payment", value: "payment" },
  { label: "Refund", value: "refund" },
  { label: "Staff credit", value: "staff_credit" },
  { label: "Staff debit", value: "staff_debit" },
];

const TYPE_LABELS: Record<string, string> = {
  topup: "Credit",
  debit: "Debit",
  refund: "Refund",
};

export const WalletClient = () => {
  const canManage = useCanManage();
  const { fullName: adminFullName } = useMe();
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const debouncedSearch = useDebouncedValue(searchTerm.trim());
  // The open wallet is in the URL (/wallet?account=<id>) so other pages can link to it.
  const [accountParam, setAccountParam] = useUrlState("account", "", undefined, "push");
  const [pickedAccount, setPickedAccount] = useState<Account | null>(null);
  const [resultsPage, setResultsPage] = useUrlNumber("search_page", 1);
  const [txPage, setTxPage] = useUrlNumber("tx_page", 1);
  const [movement, setMovement] = useUrlState("movement", "all");

  const [adjustment, setAdjustment] = useState<"credit" | "debit" | null>(null);
  const [receipt, setReceipt] = useState<WalletCreditData | null>(null);

  const accountsQuery = useAccounts(
    {
      page: resultsPage,
      pageSize: PAGE_SIZE,
      search: debouncedSearch || undefined,
      accountType: "golfer",
    },
    { staleTime: 30_000, enabled: !accountParam && Boolean(debouncedSearch) },
  );

  const needsLookup = Boolean(accountParam) && pickedAccount?.id !== accountParam;
  const profileQuery = useAccountProfile(needsLookup ? accountParam : undefined);
  const selectedAccount: Account | null = !accountParam
    ? null
    : pickedAccount?.id === accountParam
      ? pickedAccount
      : (profileQuery.data ?? null);

  const walletBalanceQuery = useAdminWalletBalance(selectedAccount?.id);
  const transactionsQuery = useAdminWalletTransactions(selectedAccount?.id, { page: txPage, pageSize: PAGE_SIZE, movement });

  const accounts: Account[] = accountsQuery.data?.items ?? [];
  const searchActive = debouncedSearch.length > 0;

  const handleSelectAccount = (account: Account) => {
    setPickedAccount(account);
    setAccountParam(account.id);
    setTxPage(1);
    setMovement("all");
    setReceipt(null);
  };

  const handleSelectMember = (member: WalletMemberRef) => {
    const account = memberToAccount(member);
    if (!account) {
      toast.error("Couldn't open that wallet");
      return;
    }
    handleSelectAccount(account);
  };

  const handleClearSelection = () => {
    setPickedAccount(null);
    setAccountParam("");
    setReceipt(null);
  };

  const columns: ColumnDef<WalletTransaction, unknown>[] = useMemo(
    () => [
      {
        accessorKey: "createdAt",
        enableSorting: false,
        header: "Date",
        cell: ({ row }) => formatDateTime(row.original.createdAt),
      },
      {
        accessorKey: "type",
        enableSorting: false,
        header: "Type",
        cell: ({ row }) => {
          const type = row.original.type ?? "";
          return (
            <span
              className={cn(
                "inline-flex rounded-full px-2 py-0.5 text-xs font-medium",
                TYPE_BADGES[type] ?? "bg-muted text-muted-foreground",
              )}
            >
              {MOVEMENT_OPTIONS.find(({value}) => value === row.original.movement)?.label ?? TYPE_LABELS[type] ?? type}
            </span>
          );
        },
      },
      {
        accessorKey: "notes",
        enableSorting: false,
        header: "Caption",
        cell: ({ row }) => (
          <span className="block max-w-[22rem] truncate text-muted-foreground">
            {row.original.notes || "—"}
          </span>
        ),
      },
      {
        accessorKey: "amount",
        enableSorting: false,
        header: "Amount",
        cell: ({ row }) => {
          const amount = row.original.amount ?? 0;
          const isCredit = row.original.type === "topup" || row.original.type === "refund";
          return (
            <span
              className={cn(
                "font-medium tabular-nums",
                isCredit ? "text-emerald-700" : "text-foreground",
              )}
            >
              {isCredit ? "+" : "−"}
              {formatCurrency(amount)}
            </span>
          );
        },
      },
      {
        accessorKey: "balanceAfter",
        enableSorting: false,
        header: "Balance after",
        cell: ({ row }) => (
          <span className="font-medium tabular-nums text-foreground">
            {formatCurrency(row.original.balanceAfter)}
          </span>
        ),
      },
    ],
    [],
  );

  const back = (
    <button type="button" onClick={handleClearSelection} className="inline-flex items-center gap-1.5 hover:text-foreground">
      <ArrowLeft className="size-4" /> All wallets
    </button>
  );

  return (
    <div className="flex flex-col gap-5">
      {!accountParam ? <PageTitle title="Wallet" /> : null}

      <div className="flex flex-col gap-5">
        {accountParam && !selectedAccount ? (
          <>
            <DetailHeader back={back} title="Member wallet" />
            {profileQuery.isPending ? <LoadingState /> : (
              <EmptyState label="Couldn’t open this wallet." />
            )}
          </>
        ) : !selectedAccount ? (
          <WalletOverviewPanel
            onSelect={handleSelectMember}
            findGolfer={
              <div className="flex flex-col gap-4 rounded-lg border border-border bg-card p-5">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="golfer-search" className="text-sm font-medium text-foreground">Find a golfer</Label>
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      id="golfer-search"
                      type="search"
                      value={searchTerm}
                      onChange={(event) => {
                        setSearchTerm(event.target.value);
                        setResultsPage(1);
                      }}
                      placeholder="Name, email, Membership ID…"
                      className="pl-9"
                    />
                  </div>
                </div>

                <div className="flex flex-col overflow-hidden rounded-lg border border-border">
                  {accountsQuery.isLoading ? (
                    <div className="flex flex-col gap-2 p-4">
                      {Array.from({ length: 5 }).map((_, index) => (
                        <div
                          key={`skeleton-${index}`}
                          className="h-12 animate-pulse rounded-md bg-muted"
                        />
                      ))}
                    </div>
                  ) : accounts.length === 0 ? (
                    <p className="px-4 py-10 text-center text-sm text-muted-foreground">
                      {searchActive
                        ? "No golfers match that search."
                        : "Start typing to find a golfer."}
                    </p>
                  ) : (
                    <ul aria-label="Golfer results" className="divide-y divide-border">
                      {accounts.map((account) => (
                        <li key={account.id} className="flex items-center justify-between gap-3 px-4 py-3">
                          <div className="flex min-w-0 flex-col">
                            <AccountLink accountId={account.id} className="truncate text-sm">{accountDisplayName(account)}</AccountLink>
                            <span className="truncate text-xs text-muted-foreground">
                              {[account.membershipNumber, account.email].filter(Boolean).join(" · ")}
                            </span>
                          </div>
                          <Button onClick={() => handleSelectAccount(account)} type="button" size="sm" variant="outline">
                            Open wallet
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                {searchActive && (accountsQuery.data?.total ?? 0) > PAGE_SIZE ? (
                  <AppTablePagination
                    page={resultsPage}
                    pageSize={PAGE_SIZE}
                    total={accountsQuery.data?.total ?? 0}
                    onPageChange={setResultsPage}
                    isLoading={accountsQuery.isFetching}
                  />
                ) : null}
              </div>
            }
          />
        ) : (
          <>
            <DetailHeader
              back={back}
              title={<AccountLink accountId={selectedAccount.id}>{accountDisplayName(selectedAccount)}</AccountLink>}
              subtitle={[selectedAccount.membershipNumber, selectedAccount.email].filter(Boolean).join(" · ")}
              actions={canManage ? (
                <>
                  <Button variant="outline" onClick={() => setAdjustment("debit")}>Debit wallet</Button>
                  <Button onClick={() => setAdjustment("credit")}><HandCoins className="size-4" /> Credit wallet</Button>
                </>
              ) : null}
            >
              <dl className="px-5 py-4 sm:px-6">
                <dt className="text-xs text-muted-foreground">Available balance</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums tracking-tight text-foreground">
                  {walletBalanceQuery.isLoading ? "…" : walletBalanceQuery.isError ? "Unavailable" :
                    formatCurrency(walletBalanceQuery.data?.balance, walletBalanceQuery.data?.currency)}
                </dd>
              </dl>
            </DetailHeader>

            <AppDataTable
              columns={columns}
              data={transactionsQuery.data?.items ?? []}
              isLoading={transactionsQuery.isLoading}
              filters={
                <FilterSelect
                  label="Type"
                  value={movement}
                  onChange={(value) => {
                    setMovement(value);
                    setTxPage(1);
                  }}
                  options={MOVEMENT_OPTIONS}
                />
              }
              pagination={{ page: txPage, pageSize: PAGE_SIZE, total: transactionsQuery.data?.total ?? 0, onPageChange: setTxPage }}
              selection={{ getRowId: (t) => String(t.id ?? `${t.createdAt}:${t.amount}`), exportName: "wallet-transactions" }}
              emptyState={transactionsQuery.isError
                ? { title: "Couldn’t load transactions", action: <Button variant="outline" onClick={() => void transactionsQuery.refetch()}>Try again</Button> }
                : EMPTY_STATE}
              header={
                <div className="flex items-center justify-between gap-3">
                  <div className="flex flex-col gap-0.5">
                    <p className="text-sm font-medium text-foreground">Transaction history</p>
                  </div>
                </div>
              }
            />
          </>
        )}
      </div>

      {adjustment && selectedAccount ? (
        <WalletAdjustmentDialog
          accountId={selectedAccount.id}
          accountName={accountDisplayName(selectedAccount)}
          kind={adjustment}
          onClose={() => setAdjustment(null)}
          onCredit={setReceipt}
        />
      ) : null}

      <WalletReceipt
        credit={receipt}
        golfer={selectedAccount}
        creditedBy={adminFullName}
        open={Boolean(receipt)}
        onClose={() => setReceipt(null)}
      />
    </div>
  );
};
