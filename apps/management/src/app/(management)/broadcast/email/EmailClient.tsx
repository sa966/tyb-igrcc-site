"use client";

import { useMemo, useState } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { Mail } from "lucide-react";

import { PageTitle, TabNav } from "@/components/ops/page-kit";
import { AppDataTable } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { FilterSelect } from "@/components/ui/filter-select";
import { MultiSelect } from "@/components/ui/multi-select";
import { StatusBadge, type StatusBadgeTone } from "@/components/ui/status-badge";
import { ComposeEmailDialog } from "@/components/mail/ComposeEmailDialog";
import {
  MAIL_ACCOUNT_TYPES,
  MEMBERSHIP_STATUSES,
  type MailAudience,
  type MailHistoryItem,
} from "@/api/schemas/mail.schema";
import { useMailAudience, useMailHistory } from "@/hooks/api/use-mail";
import { useMembershipPlans } from "@/hooks/api/use-memberships";
import { useCanManage } from "@/hooks/use-access";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { getErrorMessage } from "@/lib/errors";

const TABS = [
  { label: "Send broadcast", value: "send" },
  { label: "History", value: "history" },
];

const STATUS_TONE: Record<string, StatusBadgeTone> = {
  sending: "accent",
  queued: "accent",
  sent: "success",
  partial: "accent",
  failed: "destructive",
};

const formatDateTime = (value?: string | null) => {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
};

/**
 * Structured email to a group of people: pick who (account types, plans,
 * membership status), see the live count, write the email, review, send.
 * Each send is recorded under History.
 */
export const EmailClient = () => {
  const canManage = useCanManage("broadcasts");
  const [tab, setTab] = useUrlState("tab", "send");
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 20);

  const [everyone, setEveryone] = useState(true);
  const [types, setTypes] = useState<string[]>([]);
  const [planIds, setPlanIds] = useState<string[]>([]);
  const [membershipStatus, setMembershipStatus] = useState("any");
  const [composing, setComposing] = useState(false);

  const audience = useMemo<MailAudience>(
    () => ({ accountTypes: everyone ? [] : types, planIds, membershipStatus }),
    [everyone, types, planIds, membershipStatus],
  );
  const audienceQuery = useMailAudience(audience, tab === "send");
  const plansQuery = useMembershipPlans({ isActive: true });
  const historyQuery = useMailHistory({ page, pageSize });

  const planOptions = (plansQuery.data?.items ?? []).map((p) => ({ id: p.id, name: p.planName }));
  const recipients = audienceQuery.data?.recipients ?? null;
  const audienceLabel = [
    everyone ? "Everyone" : types.length ? MAIL_ACCOUNT_TYPES.filter((t) => types.includes(t.value)).map((t) => t.label).join(", ") : "No account types",
    planIds.length ? `${planIds.length} ${planIds.length === 1 ? "plan" : "plans"}` : null,
    membershipStatus !== "any" ? MEMBERSHIP_STATUSES.find((s) => s.value === membershipStatus)?.label : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const ready = canManage && (everyone || types.length > 0) && (recipients ?? 0) > 0;

  const columns = useMemo<ColumnDef<MailHistoryItem>[]>(
    () => [
      {
        id: "subject",
        header: "Email",
        cell: ({ row }) => (
          <div className="flex max-w-[24rem] flex-col text-sm">
            <span className="truncate font-medium text-foreground">{row.original.subject}</span>
            {row.original.name ? <span className="truncate text-xs text-muted-foreground">{row.original.name}</span> : null}
          </div>
        ),
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => (
          <StatusBadge tone={STATUS_TONE[row.original.status] ?? "neutral"}>{row.original.status}</StatusBadge>
        ),
      },
      {
        id: "delivery",
        header: "Delivered",
        cell: ({ row }) => (
          <span className="text-sm tabular-nums text-foreground">
            {row.original.sentCount.toLocaleString()} / {row.original.recipientCount.toLocaleString()}
            {row.original.failedCount > 0 ? (
              <span className="ml-2 text-xs text-red-700">{row.original.failedCount.toLocaleString()} failed</span>
            ) : null}
          </span>
        ),
      },
      {
        id: "by",
        header: "Sent by",
        cell: ({ row }) => <span className="text-sm text-muted-foreground">{row.original.createdByName || "—"}</span>,
      },
      {
        id: "when",
        header: "When",
        cell: ({ row }) => <span className="text-sm text-muted-foreground">{formatDateTime(row.original.createdAt)}</span>,
      },
    ],
    [],
  );

  const toggleType = (value: string) =>
    setTypes((prev) => (prev.includes(value) ? prev.filter((t) => t !== value) : [...prev, value]));

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Email" />
      <TabNav label="Email" tabs={TABS} value={tab} onChange={setTab} />

      {tab === "history" ? (
        historyQuery.isError ? (
          <div className="flex flex-col items-start gap-3 rounded-lg border border-border bg-card p-6 text-sm">
            <p className="text-red-700">{getErrorMessage(historyQuery.error, "Couldn't load the history")}</p>
            <Button variant="outline" size="sm" onClick={() => void historyQuery.refetch()}>
              Try again
            </Button>
          </div>
        ) : (
          <AppDataTable<MailHistoryItem>
            data={historyQuery.data?.items ?? []}
            columns={columns}
            isLoading={historyQuery.isLoading}
            pagination={{
              page: historyQuery.data?.page ?? page,
              pageSize: historyQuery.data?.pageSize ?? pageSize,
              total: historyQuery.data?.total ?? 0,
              onPageChange: setPage,
              onPageSizeChange: (size) => {
                setPageSize(size);
                setPage(1);
              },
              showPageSizeControl: true,
            }}
            emptyState={{ title: "No emails sent yet", description: "Broadcasts you send appear here." }}
          />
        )
      ) : (
        <div className="flex max-w-3xl flex-col gap-5 rounded-lg border border-border bg-card p-5">
          <div className="flex flex-col gap-3">
            <p className="text-sm font-semibold text-foreground">Who gets it</p>
            <div className="flex items-center gap-2">
              <Checkbox id="mail-everyone" checked={everyone} onCheckedChange={(on) => setEveryone(on === true)} />
              <Label htmlFor="mail-everyone" className="text-sm font-normal">
                Every active account with an email address
              </Label>
            </div>
            {everyone ? null : (
              <div className="flex flex-wrap gap-x-5 gap-y-2 pl-6">
                {MAIL_ACCOUNT_TYPES.map((t) => (
                  <div key={t.value} className="flex items-center gap-2">
                    <Checkbox id={`mail-type-${t.value}`} checked={types.includes(t.value)} onCheckedChange={() => toggleType(t.value)} />
                    <Label htmlFor={`mail-type-${t.value}`} className="text-sm font-normal">
                      {t.label}
                    </Label>
                  </div>
                ))}
              </div>
            )}
          </div>

          <MultiSelect
            label="Membership plans (optional)"
            selected={planIds}
            onChange={setPlanIds}
            options={planOptions}
            placeholder="Any plan"
            searchPlaceholder="Search plans"
            emptyMessage="No plans"
          />
          <div className="flex items-center gap-2">
            <FilterSelect label="Membership" value={membershipStatus} onChange={setMembershipStatus} options={MEMBERSHIP_STATUSES.map((s) => ({ label: s.label, value: s.value }))} />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {!everyone && types.length === 0
                ? "Choose at least one account type."
                : audienceQuery.isError
                  ? "Couldn't count the audience."
                  : recipients === null
                    ? "Counting…"
                    : `${recipients.toLocaleString()} ${recipients === 1 ? "person" : "people"} will get this.`}
            </p>
            {canManage ? (
              <Button onClick={() => setComposing(true)} disabled={!ready}>
                <Mail className="size-4" aria-hidden /> Write email
              </Button>
            ) : (
              <p className="text-xs text-muted-foreground">You can view but not send.</p>
            )}
          </div>
        </div>
      )}

      <ComposeEmailDialog
        open={composing}
        onOpenChange={setComposing}
        target={{ kind: "broadcast", audience, count: recipients, audienceLabel }}
        onSent={() => setTab("history")}
      />
    </div>
  );
};
