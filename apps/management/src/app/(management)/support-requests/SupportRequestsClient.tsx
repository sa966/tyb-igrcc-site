"use client";

import { AccountLink } from "@/components/ops/account-link";

import { PageTitle } from "@/components/ops/page-kit";
import { useListDetailHref } from "@/hooks/use-list-navigation";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useMemo } from "react";
import { useRouter } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";

import { AppDataTable } from "@/components/ui/app-table";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { updateSupportRequest } from "@/api/agents/support";
import { useCanManage } from "@/hooks/use-access";
import { FilterSelect } from "@/components/ui/filter-select";
import { StatusBadge } from "@/components/ui/status-badge";
import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/errors";
import {
  SUPPORT_CATEGORIES,
  SUPPORT_STATUSES,
  type SupportCategory,
  type SupportRequest,
  type SupportStatus,
} from "@/api/schemas/support.schema";
import { useSupportRequests } from "@/hooks/api/use-support-requests";
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  categoryLabel,
  formatDateTime,
  formatRelative,
  statusLabel,
  statusTone,
} from "./support-labels";

const COUNT_KEYS: Record<SupportStatus, "open" | "inProgress" | "resolved" | "closed"> = {
  open: "open",
  in_progress: "inProgress",
  resolved: "resolved",
  closed: "closed",
};

export const SupportRequestsClient = () => {
  const router = useRouter();
  const requestHref = useListDetailHref("/support-requests");
  const canManage = useCanManage();
  const [status, setStatus] = useUrlState<SupportStatus>("status", "open");
  const [category, setCategory] = useUrlState("category", "all");
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const q = useDebouncedValue(searchTerm.trim());
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 20);

  const query = useSupportRequests({
    status,
    category: category === "all" ? undefined : (category as SupportCategory),
    q: q || undefined,
    page,
    pageSize,
  });
  const rows = query.data?.items ?? [];
  const counts = query.data?.counts;

  const columns = useMemo<ColumnDef<SupportRequest>[]>(
    () => [
      {
        accessorKey: "reference",
        header: "Reference",
        cell: ({ row }) => (
          <span className="font-semibold text-foreground">{row.original.reference || "—"}</span>
        ),
      },
      {
        id: "golfer",
        header: "Golfer",
        cell: ({ row }) => {
          const golfer = row.original.golfer;
          return (
            <div className="flex flex-col text-sm">
              <AccountLink accountId={golfer?.id ?? row.original.accountId}>{golfer?.name || golfer?.email || "Golfer"}</AccountLink>
              {golfer?.tybid ? <span className="text-xs text-muted-foreground">{golfer.tybid}</span> : null}
            </div>
          );
        },
      },
      {
        id: "category",
        header: "Category",
        cell: ({ row }) => <span className="text-sm text-foreground">{categoryLabel(row.original.category)}</span>,
      },
      {
        id: "subject",
        header: "Subject",
        cell: ({ row }) => {
          const r = row.original;
          const linked = r.booking?.bookingReference ?? r.payment?.reference;
          return (
            <div className="flex max-w-[22rem] flex-col text-sm">
              <span className="truncate text-foreground">{r.subject || "—"}</span>
              {linked ? (
                <span className="text-xs text-muted-foreground">
                  {r.booking?.bookingReference ? "Booking" : "Payment"} {linked}
                </span>
              ) : null}
            </div>
          );
        },
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => (
          <StatusBadge tone={statusTone(row.original.status)}>{statusLabel(row.original.status)}</StatusBadge>
        ),
      },
      {
        id: "lastActivity",
        header: "Last activity",
        cell: ({ row }) => {
          const at = row.original.lastMessageAt ?? row.original.updatedAt ?? row.original.createdAt;
          return (
            <span className="text-sm text-muted-foreground" title={formatDateTime(at)}>
              {formatRelative(at)}
            </span>
          );
        },
      },
    ],
    [],
  );

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Support requests" />

      {query.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-border bg-card p-6 text-sm">
          <p className="text-red-700">{getErrorMessage(query.error, "Couldn't load support requests")}</p>
          <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <AppDataTable<SupportRequest>
          data={rows}
          columns={columns}
          isLoading={query.isLoading}
          onRowClick={(r) => router.push(requestHref(`/support-requests/${encodeURIComponent(r.id)}`))}
          selection={{
            getRowId: (r) => r.id,
            exportName: "support-requests",
            actions: canManage
              ? (selected, clear) => (
                  <>
                    {(
                      [
                        ["in_progress", "Mark in progress", "marked in progress"],
                        ["resolved", "Resolve", "resolved"],
                        ["closed", "Close", "closed"],
                      ] as const
                    ).map(([next, label, done]) => (
                      <BulkActionButton
                        key={next}
                        rows={selected}
                        label={label}
                        done={done}
                        rowLabel={(r) => r.reference ?? r.subject ?? r.id}
                        run={(r) => updateSupportRequest(r.id, { status: next })}
                        onDone={() => {
                          clear();
                          void query.refetch();
                        }}
                      />
                    ))}
                  </>
                )
              : undefined,
          }}
          search={{
            value: searchTerm,
            onChange: (value) => {
              setSearchTerm(value);
              setPage(1);
            },
            placeholder: "Search requests",
          }}
          filters={
            <>
              <FilterSelect
                label="Status"
                value={status}
                defaultValue="open"
                onChange={(value) => {
                  setStatus(value as SupportStatus);
                  setPage(1);
                }}
                options={SUPPORT_STATUSES.map((value) => {
                  const total = counts?.[COUNT_KEYS[value]];
                  return { value, label: total == null ? STATUS_LABELS[value] : `${STATUS_LABELS[value]} (${total})` };
                })}
              />
              <FilterSelect
                label="Category"
                value={category}
                onChange={(value) => {
                  setCategory(value);
                  setPage(1);
                }}
                options={[
                  { label: "All", value: "all" },
                  ...SUPPORT_CATEGORIES.map((c) => ({ label: CATEGORY_LABELS[c], value: c })),
                ]}
              />
            </>
          }
          pagination={{
            page: query.data?.page ?? page,
            pageSize: query.data?.pageSize ?? pageSize,
            total: query.data?.total ?? rows.length,
            onPageChange: setPage,
            onPageSizeChange: (size) => {
              setPageSize(size);
              setPage(1);
            },
            showPageSizeControl: true,
          }}
          emptyState={{
            title: status === "open" ? "No open requests" : `No ${STATUS_LABELS[status].toLowerCase()} requests`,
            description: q || category !== "all" ? "Nothing matches the current search or filter." : undefined,
          }}
        />
      )}
    </div>
  );
};
