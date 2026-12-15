"use client";

import { AccountLink } from "@/components/ops/account-link";

import { PageTitle, StatusDot, type DotTone } from "@/components/ops/page-kit";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { verifyPayment } from "@/api/agents/payment";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import type { ColumnDef } from "@tanstack/react-table";
import { toast } from "sonner";

import { AppDataTable } from "@/components/ui/app-table";
import { formatDateSafe } from "@/lib/dates";
import { formatCurrencySafe } from "@/lib/currency";
import { InfoGrid } from "@/components/ui/info-grid";
import { FilterSelect } from "@/components/ui/filter-select";
import { AppDetailDialog, AppDialogActionButton } from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type {
  GetPaymentsParams,
  Payment,
  PaymentType,
} from "@/api/schemas/payment.schema";
import {
  usePaymentAllocations,
  usePaymentStatus,
  usePaymentTypes,
  usePayments,
  useVerifyPayment,
} from "@/hooks/api/use-payments";
import { getErrorMessage } from "@/lib/errors";
import Link from "next/link";
import { endOfMonth, endOfYear, format, startOfMonth, startOfWeek, startOfYear, subDays, subMonths } from "date-fns";
import { useCanManage } from "@/hooks/use-access";
import { ManualPaymentDialog } from "./ManualPaymentDialog";


const PERIOD_OPTIONS = [
  { label: "All time", value: "all" },
  { label: "Today", value: "today" },
  { label: "Yesterday", value: "yesterday" },
  { label: "This week", value: "week" },
  { label: "This month", value: "month" },
  { label: "Last month", value: "last_month" },
  { label: "This year", value: "year" },
  { label: "Custom", value: "custom" },
];

const CHANNEL_OPTIONS = [
  { label: "All", value: "all" },
  { label: "Paystack", value: "paystack" },
  { label: "Cash / transfer", value: "manual" },
  { label: "TYB wallet", value: "wallet" },
  { label: "Wallet credit by staff", value: "wallet_credit" },
];

const ymd = (d: Date) => format(d, "yyyy-MM-dd");

/** Start/end days for a period preset; custom uses the typed dates. */
function periodRange(period: string, from: string, to: string): { start?: string; end?: string } {
  const today = new Date();
  switch (period) {
    case "today":
      return { start: ymd(today), end: ymd(today) };
    case "yesterday":
      return { start: ymd(subDays(today, 1)), end: ymd(subDays(today, 1)) };
    case "week":
      return { start: ymd(startOfWeek(today, { weekStartsOn: 1 })), end: ymd(today) };
    case "month":
      return { start: ymd(startOfMonth(today)), end: ymd(today) };
    case "last_month": {
      const last = subMonths(today, 1);
      return { start: ymd(startOfMonth(last)), end: ymd(endOfMonth(last)) };
    }
    case "year":
      return { start: ymd(startOfYear(today)), end: ymd(endOfYear(today)) };
    case "custom":
      return { start: from || undefined, end: to || undefined };
    default:
      return {};
  }
}

function paymentAccountId(payment: Payment) {
  const payer = payment.metadata?.payer_account_id ?? payment.metadata?.payerAccountId;
  return typeof payer === "string" && payer ? payer : payment.accountId;
}

function PaymentPayer({ payment }: { payment: Payment }) {
  const id = paymentAccountId(payment);
  const label = payment.payerName || formatCustomerSummary(payment);
  return <AccountLink accountId={id}>{label === "—" && id ? "View account" : label}</AccountLink>;
}

type PaymentStatusFilter = NonNullable<GetPaymentsParams["status"]>;

const STATUS_FILTERS: Array<{ label: string; value: string; status?: PaymentStatusFilter }> = [
  { label: "All payments", value: "all" },
  { label: "Paid", value: "paid", status: "paid" },
  { label: "Pending", value: "pending", status: "pending_or_processing" },
  { label: "Failed", value: "failed", status: "failed" },
  { label: "Refunded", value: "refunded", status: "refunded" },
  { label: "Cancelled", value: "cancelled", status: "cancelled" },
];

const STATUSES: Record<string, { label: string; tone: DotTone }> = {
  paid: { label: "Paid", tone: "good" },
  pending: { label: "Pending", tone: "warn" },
  processing: { label: "Processing", tone: "warn" },
  failed: { label: "Failed", tone: "bad" },
  abandoned: { label: "Abandoned", tone: "muted" },
  cancelled: { label: "Cancelled", tone: "muted" },
  refund_pending: { label: "Refund pending", tone: "warn" },
  partially_refunded: { label: "Partially refunded", tone: "info" },
  refunded: { label: "Refunded", tone: "info" },
  reversed: { label: "Reversed", tone: "bad" },
};

function normalizePaymentStatus(status: string) {
  return ["completed", "success", "successful"].includes(status) ? "paid" : status;
}

export const PaymentsClient = () => {
  const canManage = useCanManage();
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 15);
  const [statusFilter, setStatusFilter] = useUrlState("status", "all");
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const [period, setPeriod] = useUrlState("period", "all");
  const [fromDate, setFromDate] = useUrlState("from", "");
  const [toDate, setToDate] = useUrlState("to", "");
  const [typeFilter, setTypeFilter] = useUrlState("type", "all");
  const [channelFilter, setChannelFilter] = useUrlState("paid_by", "all");
  const [debouncedSearch, setDebouncedSearch] = useState(searchTerm.trim());
  const [paymentId, setPaymentId] = useUrlState("payment", "");
  const [isManualDialogOpen, setIsManualDialogOpen] = useState(false);

  useEffect(() => {
    const timeout = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
    }, 250);

    return () => clearTimeout(timeout);
  }, [searchTerm]);

  const normalizedFilter = normalizePaymentStatus(statusFilter);
  const statusOption = STATUS_FILTERS.find((tab) => tab.value === normalizedFilter);
  // Old links to processing retain their narrower filter.
  const paymentStatus = statusFilter === "processing" ? "processing" : statusOption?.status;
  const selectedStatus = paymentStatus === "processing" ? "processing" : statusOption?.value ?? "all";
  const range = periodRange(period, fromDate, toDate);
  // Any filter change goes back to the first page.
  const filterKey = [statusFilter, debouncedSearch, range.start, range.end, typeFilter, channelFilter].join("|");
  const prevFilterKey = useRef(filterKey);
  useEffect(() => {
    if (prevFilterKey.current !== filterKey) {
      setPage(1);
      prevFilterKey.current = filterKey;
    }
  }, [filterKey, setPage]);

  const paymentsQuery = usePayments({
    page,
    pageSize,
    search: debouncedSearch || undefined,
    status: paymentStatus,
    start: range.start,
    end: range.end,
    type: typeFilter !== "all" ? typeFilter : undefined,
    channel:
      channelFilter !== "all"
        ? (channelFilter as NonNullable<GetPaymentsParams["channel"]>)
        : undefined,
  });

  const paymentTypesQuery = usePaymentTypes();

  const payments = useMemo(() => paymentsQuery.data?.items ?? [], [paymentsQuery.data?.items]);
  const selectedPayment = payments.find((payment) => payment.id === paymentId);
  const paymentTypes = useMemo(() => paymentTypesQuery.data ?? [], [paymentTypesQuery.data]);

  const paymentStatusQuery = usePaymentStatus(
    selectedPayment?.reference ?? undefined,
  );
  const verifyMutation = useVerifyPayment(selectedPayment?.reference ?? "");
  const paymentAllocationsQuery = usePaymentAllocations(
    selectedPayment?.id ?? undefined,
  );

  const openDetail = useCallback((payment: Payment) => setPaymentId(payment.id ?? ""), [setPaymentId]);
  const closeDialog = () => setPaymentId("");

  const columns = useMemo<ColumnDef<Payment>[]>(() => {
    return [
      {
        accessorKey: "status",
        header: "Status",
        cell: ({ row }) => <PaymentStatusBadge status={row.original.status} />,
      },
      {
        id: "amount",
        header: "Amount",
        cell: ({ row }) => (
          <span className="whitespace-nowrap font-semibold tabular-nums text-foreground">
            {formatCurrency(row.original.amount, row.original.currency)}
          </span>
        ),
      },
      {
        accessorKey: "reference",
        header: "Reference",
        cell: ({ row }) => (
          <span className="text-foreground">
            {row.original.reference ?? "—"}
          </span>
        ),
      },
      {
        id: "payer",
        header: "Paid by",
        cell: ({ row }) => <PaymentPayer payment={row.original} />,
      },
      {
        id: "entity",
        header: "Payment type",
        cell: ({ row }) => {
          const payment = row.original;
          const context = formatEntityContext(payment);
          return (
            <div className="flex flex-col text-sm text-foreground">
              <span>{payment.paymentType?.name ?? payment.paymentType?.code ?? formatEntityType(payment.entityType)}</span>
              {context ? <span className="text-xs text-muted-foreground">{context}</span> : null}
            </div>
          );
        },
      },
      {
        id: "method",
        header: "Method",
        cell: ({ row }) => {
          const payment = row.original;
          const gateway = formatGatewayName(payment);
          return (
            <div className="flex flex-col text-sm text-foreground">
              <span>{formatPaymentMethod(payment.method)}</span>
              {gateway ? <span className="text-xs text-muted-foreground">{toTitleCase(gateway)}</span> : null}
            </div>
          );
        },
      },
      {
        id: "paidAt",
        header: "Paid on",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {formatDate(row.original.paidAt, "MMM d, yyyy • p")}
          </span>
        ),
      },
      {
        id: "timestamp",
        header: "Created",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {formatDate(row.original.createdAt)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        cell: ({ row }) => (
          <div className="flex items-center gap-2">
            <AppDialogActionButton
              variant="ghost"
              className="px-3 py-1 text-[11px]"
              onClick={(e) => {
                e.stopPropagation();
                openDetail(row.original);
              }}
            >
              View
            </AppDialogActionButton>
            {paymentAccountId(row.original) ? (
              <Link
                href={`/wallet?account=${paymentAccountId(row.original)}`}
                onClick={(e) => e.stopPropagation()}
                className="rounded-md px-3 py-1 text-[11px] font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                Wallet
              </Link>
            ) : null}
          </div>
        ),
      },
    ];
  }, [openDetail]);

  const detailSections = useMemo(() => {
    if (!selectedPayment) return [];
    const statusResponse = paymentStatusQuery.data;
    const resolvedStatus = statusResponse?.status ?? selectedPayment.status;
    const paymentTypeLabel = resolvePaymentTypeLabel(selectedPayment, paymentTypes);
    const recordedByLabel = formatRecordedBy(selectedPayment);

    const sections = [
      {
        title: "Payment overview",
        content: (
          <InfoGrid
            rows={[
              { label: "Reference", value: selectedPayment.reference ?? "—" },
              {
                label: "Amount",
                value: formatCurrency(selectedPayment.amount, selectedPayment.currency),
              },
              { label: "Currency", value: (selectedPayment.currency ?? "NGN").toUpperCase() },
              {
                label: "Payment type",
                value: paymentTypeLabel,
              },
              {
                label: "Status",
                value: <PaymentStatusBadge status={resolvedStatus} />,
              },
              {
                label: "Method",
                value: formatPaymentMethod(selectedPayment.method),
              },
              {
                label: "Gateway",
                value: formatGatewayName(selectedPayment) ?? "—",
              },
              {
                label: "Paid at",
                value: formatDate(selectedPayment.paidAt, "PPP p"),
              },
              {
                label: "Created",
                value: formatDate(selectedPayment.createdAt, "PPP p"),
              },
              {
                label: "Updated",
                value: formatDate(selectedPayment.updatedAt, "PPP p"),
              },
              {
                label: "Manual entry",
                value: selectedPayment.isManual ? "Yes" : "No",
              },
            ]}
          />
        ),
        accent: true,
      },
      ...(selectedPayment.notes ? [{
        title: "Notes",
        content: <p className="whitespace-pre-wrap break-words text-sm">{selectedPayment.notes}</p>,
      }] : []),
      {
        title: "Associations",
        content: (
          <InfoGrid
            rows={[
              {
                label: "Entity type",
                value: formatEntityType(selectedPayment.entityType),
              },
              {
                label: "Customer",
                value: <PaymentPayer payment={selectedPayment} />,
              },
              {
                label: "Recorded by",
                value: <AccountLink accountId={selectedPayment.createdByAccount?.id ?? selectedPayment.createdBy}>{recordedByLabel}</AccountLink>,
              },
              {
                label: "Players",
                value:
                  typeof selectedPayment.playersCount === "number"
                    ? selectedPayment.playersCount
                    : "—",
              },
              {
                label: "Booking context",
                value: formatEntityContext(selectedPayment) || "—",
              },
            ]}
          />
        ),
      },
      ...(paymentAllocationsQuery.data && paymentAllocationsQuery.data.length > 0
        ? [
            {
              title: "Payment allocations",
              content: (
                <div className="space-y-2">
                  {paymentAllocationsQuery.data.map((allocation) => (
                    <div
                      key={allocation.id}
                      className="flex items-center justify-between rounded-xl border border-primary/15 bg-card px-4 py-3"
                    >
                      <div className="flex flex-col">
                        <span className="text-sm font-semibold text-foreground">
                          {allocation.paymentAccountName ?? "Payment account"}
                        </span>
                        {allocation.paymentAccountNumber && (
                          <span className="text-xs text-muted-foreground">
                            {allocation.paymentAccountNumber}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-sm font-semibold text-foreground">
                          {allocation.splitPercentage ?? 0}%
                        </span>
                        <span className="text-sm text-foreground">
                          {formatCurrency(allocation.allocatedAmount, selectedPayment.currency)}
                        </span>
                        {allocation.isPrimary && (
                          <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-semibold text-primary">
                            Primary
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              ),
            },
          ]
        : []),
    ];

    return sections;
  }, [selectedPayment, paymentStatusQuery.data, paymentTypes, paymentAllocationsQuery.data]);

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Payments"
        actions={canManage ? <Button onClick={() => setIsManualDialogOpen(true)}>Record payment</Button> : null}
      />



      {paymentsQuery.isError ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-sm">
          Couldn’t load payments.
          <Button variant="outline" size="sm" onClick={() => void paymentsQuery.refetch()}>Retry</Button>
        </div>
      ) : null}

      <AppDataTable<Payment>
        data={payments}
        columns={columns}
        isLoading={paymentsQuery.isLoading}
        onRowClick={(payment) => openDetail(payment)}
        selection={{
          getRowId: (payment) => String(payment.id ?? payment.reference),
          exportName: "payments",
          actions: canManage ? (rows, clear) => (
            <BulkActionButton
              rows={rows}
              label="Verify with Paystack"
              done="verified"
              rowLabel={(p) => p.reference ?? String(p.id)}
              run={(p) => verifyPayment(String(p.reference))}
              onDone={() => {
                clear();
                void paymentsQuery.refetch();
              }}
            />
          ) : undefined,
        }}
        search={{
          value: searchTerm,
          onChange: setSearchTerm,
          placeholder: "Reference, member or amount",
        }}
        filters={
          <>
            <FilterSelect
              label="Status"
              value={selectedStatus}
              onChange={setStatusFilter}
              options={paymentStatus === "processing" ? [...STATUS_FILTERS, { label: "Processing", value: "processing" }] : STATUS_FILTERS}
            />
            <FilterSelect label="Period" value={period} onChange={setPeriod} options={PERIOD_OPTIONS} />
            {period === "custom" ? (
              <>
                <Input type="date" aria-label="From" value={fromDate} onChange={(e) => setFromDate(e.target.value)} className="h-8 w-auto" />
                <Input type="date" aria-label="To" value={toDate} onChange={(e) => setToDate(e.target.value)} className="h-8 w-auto" />
              </>
            ) : null}
            <FilterSelect
              label="Type"
              value={typeFilter}
              onChange={setTypeFilter}
              options={[
                { label: "All", value: "all" },
                ...paymentTypes.filter((t) => t.code).map((t) => ({ label: t.name ?? t.code ?? "", value: String(t.code) })),
              ]}
            />
            <FilterSelect label="Paid by" value={channelFilter} onChange={setChannelFilter} options={CHANNEL_OPTIONS} />
          </>
        }
        pagination={{
          page: paymentsQuery.data?.page ?? page,
          pageSize: paymentsQuery.data?.pageSize ?? pageSize,
          total: paymentsQuery.data?.total ?? payments.length,
          onPageChange: setPage,
          onPageSizeChange: (size) => {
            setPageSize(size);
            setPage(1);
          },
          showPageSizeControl: true,
        }}
        emptyState={{
          title: "No payments found",
        }}
      />

      <AppDetailDialog
        open={Boolean(selectedPayment)}
        onOpenChange={(open) => {
          if (!open) closeDialog();
        }}
        title="Payment details"
        sections={detailSections}
        size="lg"
        actions={
          canManage ? (
            <AppDialogActionButton
              variant="secondary"
              loading={verifyMutation.isPending}
              onClick={() => {
                if (!selectedPayment?.reference) return;
                verifyMutation.mutate(undefined, {
                  onSuccess: () => {
                    toast.success("Payment confirmed");
                  },
                  onError: (error: unknown) => {
                    toast.error(getErrorMessage(error, "Unable to verify payment"));
                  },
                });
              }}
            >
              Verify payment
            </AppDialogActionButton>
          ) : null
        }
      />
      {canManage && isManualDialogOpen ? (
        <ManualPaymentDialog
          paymentTypes={paymentTypes}
          loadingTypes={paymentTypesQuery.isPending}
          typesError={paymentTypesQuery.isError}
          onRetryTypes={() => void paymentTypesQuery.refetch()}
          onClose={() => setIsManualDialogOpen(false)}
        />
      ) : null}
    </div>
  );
};

function PaymentStatusBadge({ status }: { status?: string | null }) {
  const normalized = normalizePaymentStatus(status?.trim().toLowerCase() ?? "");
  const { label, tone } = STATUSES[normalized] ?? {
    label: normalized ? toTitleCase(normalized) : "Unknown",
    tone: "muted",
  };
  return <StatusDot tone={tone}>{label}</StatusDot>;
}

function resolvePaymentTypeLabel(payment: Payment, paymentTypes: PaymentType[]) {
  if (payment.paymentType && (payment.paymentType.name || payment.paymentType.code)) {
    const codeSuffix = payment.paymentType.code ? ` (${payment.paymentType.code})` : "";
    return `${payment.paymentType.name ?? "Payment type"}${codeSuffix}`;
  }
  const matched = paymentTypes.find((type) => type.id === payment.paymentTypeId);
  if (matched) {
    const codeSuffix = matched.code ? ` (${matched.code})` : "";
    return `${matched.name}${codeSuffix}`;
  }
  if (payment.paymentTypeId) {
    return payment.paymentTypeId;
  }
  return "—";
}

function formatRecordedBy(payment: Payment) {
  const actor = payment.createdByAccount;
  if (actor) {
    const fullName = [actor.firstName, actor.lastName].filter(Boolean).join(" ").trim();
    if (fullName && actor.email) {
      return `${fullName} (${actor.email})`;
    }
    if (fullName) {
      return fullName;
    }
    if (actor.email) {
      return actor.email;
    }
  }
  return payment.createdBy ?? "—";
}

function formatCurrency(amount?: number | null, currency?: string | null) {
  return formatCurrencySafe(amount, currency ?? "NGN");
}

function formatDate(value?: string | null, pattern: string = "MMM d, yyyy") {
  return formatDateSafe(value, pattern);
}

function formatPaymentMethod(method?: string | null) {
  if (!method) return "—";
  const normalized = method.trim().toLowerCase();
  if (normalized === "bank" || normalized === "bank_transfer") return "Bank transfer";
  return toTitleCase(method);
}

function formatEntityType(entityType?: string | null) {
  if (!entityType) return "—";
  return toTitleCase(entityType);
}

function formatEntityContext(payment: Payment) {
  const bookingType =
    (payment.metadata?.booking_type as string | undefined) ??
    (payment.metadata?.bookingType as string | undefined);
  const players =
    typeof payment.playersCount === "number" && payment.playersCount > 0
      ? `${payment.playersCount} ${payment.playersCount === 1 ? "player" : "players"}`
      : undefined;

  const parts = [bookingType ? toTitleCase(bookingType) : null, players];
  return parts.filter(Boolean).join(" • ");
}

function formatGatewayName(payment: Payment) {
  if (!payment.gateway) return undefined;
  return payment.gateway.name ?? (payment.gateway.isActive === false ? "Inactive gateway" : undefined);
}

function formatCustomerSummary(payment: Payment) {
  const metadataName =
    typeof payment.metadata?.customer_name === "string"
      ? payment.metadata.customer_name
      : undefined;
  const metadataEmail =
    typeof payment.metadata?.customer_email === "string"
      ? payment.metadata.customer_email
      : undefined;

  const gateway = isRecord(payment.gatewayResponse)
    ? payment.gatewayResponse
    : undefined;
  const gatewayCustomer = isRecord(gateway?.customer) ? gateway?.customer : undefined;
  const gatewayName = [
    typeof gatewayCustomer?.first_name === "string" ? gatewayCustomer.first_name : null,
    typeof gatewayCustomer?.last_name === "string" ? gatewayCustomer.last_name : null,
  ]
    .filter(Boolean)
    .join(" ")
    .trim();
  const gatewayEmail =
    typeof gatewayCustomer?.email === "string" ? gatewayCustomer.email : undefined;

  const name = metadataName || gatewayName || undefined;
  const email = metadataEmail || gatewayEmail || undefined;

  if (name && email) return `${name} (${email})`;
  if (name) return name;
  if (email) return email;
  return "—";
}

function toTitleCase(value: string) {
  return value
    .split(/[\s_-]+/)
    .filter(Boolean)
    .map((token) => token.charAt(0).toUpperCase() + token.slice(1).toLowerCase())
    .join(" ");
}




function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

