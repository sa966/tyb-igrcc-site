"use client";

import { AccountLink } from "@/components/ops/account-link";

import { PageTitle, FilterMenu } from "@/components/ops/page-kit";
import { useUrlState } from "@/hooks/use-url-state";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { SelectionBar, useListSelection } from "@/components/ops/list-selection";
import { Checkbox } from "@/components/ui/checkbox";
import { useState } from "react";
import { Check, ShieldCheck, Smartphone, Globe, UserX, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { TextareaField } from "@/components/ui/form-fields";
import { StatusBadge, type StatusBadgeTone } from "@/components/ui/status-badge";
import { getErrorMessage } from "@/lib/errors";
import type { DeletionMatch, DeletionRequest, DeletionRequestStatus } from "@/api/agents/account-deletion";
import {
  useCancelAccountDeletion,
  useDeletionRequests,
  useProcessDeletionRequest,
  useRejectDeletionRequest,
} from "@/hooks/api/use-account-deletion";

import { FollowUpList } from "./FollowUpList";
import { useCanManage } from "@/hooks/use-access";

const FILTERS: { value: DeletionRequestStatus | undefined; label: string }[] = [
  { value: "pending", label: "To verify" },
  { value: "scheduled", label: "Scheduled" },
  { value: "completed", label: "Anonymised" },
  { value: "cancelled", label: "Cancelled" },
  { value: "rejected", label: "Rejected" },
  { value: undefined, label: "All" },
];

const STATUS_TONE: Record<DeletionRequestStatus, StatusBadgeTone> = {
  pending: "accent",
  scheduled: "destructive",
  completed: "neutral",
  cancelled: "success",
  rejected: "neutral",
};

const STATUS_LABEL: Record<DeletionRequestStatus, string> = {
  pending: "to verify",
  scheduled: "scheduled",
  completed: "anonymised",
  cancelled: "cancelled",
  rejected: "rejected",
};

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

function requesterLabel(r: DeletionRequest): string {
  return r.account_name || r.requester_name || r.account_email || r.requester_email || "Unknown";
}

type Action =
  | { kind: "process"; request: DeletionRequest; match: DeletionMatch | null }
  | { kind: "reject"; request: DeletionRequest }
  | { kind: "cancel"; request: DeletionRequest };

/**
 * Deletion requests from the app (already deactivated, anonymised after 30
 * days) and from the public website form (nothing happens until staff
 * verify the person and pick the matching account).
 */
export const AccountDeletionsClient = () => {
  const canManage = useCanManage();
  const [filterParam, setFilterParam] = useUrlState("status", "pending");
  const filter = filterParam === "all" ? undefined : (filterParam as DeletionRequestStatus);
  const setFilter = (value: DeletionRequestStatus | undefined) => setFilterParam(value ?? "all");
  const [action, setAction] = useState<Action | null>(null);
  const [note, setNote] = useState("");
  const [manualAccountId, setManualAccountId] = useState("");
  const [restored, setRestored] = useState<{ label: string; items: string[] } | null>(null);
  const query = useDeletionRequests(filter);
  const processMutation = useProcessDeletionRequest();
  const rejectMutation = useRejectDeletionRequest();
  const cancelMutation = useCancelAccountDeletion();
  const rows = query.data ?? [];
  const selection = useListSelection(
    rows,
    (r) => r.id,
    (r) => canManage && (r.status === "pending" || (r.status === "scheduled" && Boolean(r.account_id))),
  );
  const pendingSelected = selection.selected.filter((r) => r.status === "pending");
  const scheduledSelected = selection.selected.filter((r) => r.status === "scheduled");

  const open = (next: Action) => {
    setNote("");
    setManualAccountId("");
    setAction(next);
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!action) return;
    try {
      if (action.kind === "process") {
        const accountId = action.match?.id ?? manualAccountId.trim();
        if (!accountId) {
          toast.error("Paste the ID of the account you verified.");
          return;
        }
        await processMutation.mutateAsync({ id: action.request.id, account_id: accountId, note: note.trim() || undefined });
        toast.success("Account deactivated — personal data will be anonymised in 30 days");
      } else if (action.kind === "reject") {
        if (!note.trim()) {
          toast.error("Add a note explaining why.");
          return;
        }
        await rejectMutation.mutateAsync({ id: action.request.id, note: note.trim() });
        toast.success("Request rejected");
      } else if (action.request.account_id) {
        const result = await cancelMutation.mutateAsync(action.request.account_id);
        setRestored({ label: requesterLabel(action.request), items: result.follow_up });
        toast.success("Deletion cancelled — the account is active again");
      }
      setAction(null);
    } catch (error) {
      toast.error(getErrorMessage(error, "That didn't work"));
    }
  };

  const busy = processMutation.isPending || rejectMutation.isPending || cancelMutation.isPending;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Account deletions" />

      {restored ? (
        <div className="flex flex-col gap-2 rounded-md border border-border bg-card p-3 text-sm">
          <div className="flex items-start justify-between gap-3">
            <p className="text-foreground">
              <strong>{restored.label}</strong> is active again.
              {restored.items.length ? " Restoring didn't undo everything:" : " Nothing else needs doing."}
            </p>
            <Button variant="ghost" size="sm" onClick={() => setRestored(null)} aria-label="Dismiss">
              <X className="h-4 w-4" aria-hidden />
            </Button>
          </div>
          <FollowUpList items={restored.items} />
        </div>
      ) : null}

      <div className="rounded-lg border border-border bg-card">
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
          <FilterMenu
            label="Status"
            options={FILTERS.map((f) => ({ label: f.label, value: f.value ?? "all" }))}
            defaultValue="pending"
            value={filter ?? "all"}
            onChange={(v) => setFilter(v === "all" ? undefined : (v as DeletionRequestStatus))}
          />
        </div>
        {query.isLoading ? (
          <p className="p-6 text-sm text-muted-foreground">Loading requests…</p>
        ) : query.isError ? (
          <div className="flex flex-col items-start gap-3 p-6 text-sm">
            <p className="text-red-700">{getErrorMessage(query.error, "Couldn't load deletion requests")}</p>
            <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
              Try again
            </Button>
          </div>
        ) : rows.length === 0 ? (
          <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
            <UserX className="h-6 w-6" aria-hidden />
            {filter === "pending" ? "No requests waiting for verification." : "Nothing here."}
          </div>
        ) : (
          <>
          {canManage ? (
            <SelectionBar
              count={selection.selected.length}
              total={rows.filter(selection.canSelect).length}
              allSelected={selection.allSelected}
              onToggleAll={selection.toggleAll}
              onClear={selection.clear}
            >
              {pendingSelected.length > 0 ? (
                <BulkActionButton
                  rows={pendingSelected}
                  label="Reject"
                  done="rejected"
                  note={{ label: "Reason", required: true, placeholder: "e.g. We couldn't verify who made this request" }}
                  rowLabel={requesterLabel}
                  run={(r, note) => rejectMutation.mutateAsync({ id: r.id, note })}
                  onDone={selection.clear}
                />
              ) : null}
              {scheduledSelected.length > 0 ? (
                <BulkActionButton
                  rows={scheduledSelected}
                  label="Cancel deletion"
                  done="restored"
                  rowLabel={requesterLabel}
                  run={(r) => cancelMutation.mutateAsync(String(r.account_id))}
                  onDone={selection.clear}
                />
              ) : null}
            </SelectionBar>
          ) : null}
          <ul className="divide-y divide-border">
            {rows.map((r) => (
              <li key={r.id} className="flex flex-col gap-3 p-4">
                <div className="flex flex-col gap-3 md:flex-row md:items-start md:gap-6">
                  {selection.canSelect(r) ? (
                    <Checkbox
                      aria-label={`Select ${requesterLabel(r)}`}
                      checked={selection.isSelected(r)}
                      onCheckedChange={(on) => selection.toggle(r, on === true)}
                      className="mt-1"
                    />
                  ) : null}
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {r.source === "app" ? (
                        <Smartphone className="h-4 w-4 text-muted-foreground" aria-label="From the app" />
                      ) : (
                        <Globe className="h-4 w-4 text-muted-foreground" aria-label="From the website form" />
                      )}
                      <span className="font-medium text-foreground">{requesterLabel(r)}</span>
                      {r.account_tybid ? <span className="text-xs text-muted-foreground">{r.account_tybid}</span> : null}
                      <StatusBadge tone={STATUS_TONE[r.status]}>{STATUS_LABEL[r.status]}</StatusBadge>
                    </div>
                    {r.source === "web_form" ? (
                      <p className="mt-1 text-sm text-foreground/80">
                        {[r.requester_email, r.requester_phone, r.requester_tybid && `TYB/${r.requester_tybid}`]
                          .filter(Boolean)
                          .join(" · ") || "No contact details"}
                      </p>
                    ) : null}
                    {r.reason ? <p className="mt-1 text-sm text-foreground/80">“{r.reason}”</p> : null}
                    <p className="mt-1 text-xs text-muted-foreground">
                      Requested {formatDate(r.requested_at)}
                      {r.status === "scheduled" && r.anonymise_after ? ` · Anonymised after ${formatDate(r.anonymise_after)}` : ""}
                      {r.completed_at ? ` · Anonymised ${formatDate(r.completed_at)}` : ""}
                      {r.cancelled_at ? ` · Cancelled ${formatDate(r.cancelled_at)}` : ""}
                      {r.staff_note ? ` · Note: ${r.staff_note}` : ""}
                    </p>
                    {r.status === "cancelled" ? <FollowUpList items={r.follow_up} className="mt-2" /> : null}
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-2">
                    {r.account_id && r.status !== "completed" ? (
                      <AccountLink accountId={r.account_id} className="self-center text-sm">View account</AccountLink>
                    ) : null}
                    {r.status === "pending" ? (
                      <>
                        {canManage ? (
                          <Button variant="outline" size="sm" onClick={() => open({ kind: "reject", request: r })}>
                            <X className="h-4 w-4" aria-hidden /> Reject
                          </Button>
                        ) : null}
                        {r.matches.length === 0 ? (
                          canManage ? (
                            <Button size="sm" variant="destructive" onClick={() => open({ kind: "process", request: r, match: null })}>
                              <ShieldCheck className="h-4 w-4" aria-hidden /> Verify &amp; process
                            </Button>
                          ) : null
                        ) : null}
                      </>
                    ) : null}
                    {r.status === "scheduled" && r.account_id ? (
                      canManage ? (
                        <Button variant="outline" size="sm" onClick={() => open({ kind: "cancel", request: r })}>
                          Cancel deletion
                        </Button>
                      ) : null
                    ) : null}
                  </div>
                </div>
                {r.status === "pending" && r.matches.length > 0 ? (
                  <div className="rounded-md border border-border bg-muted/40">
                    <p className="border-b border-border px-3 py-2 font-mono text-[10px] uppercase tracking-widest text-primary/60">
                      Matching accounts — verify the person before processing
                    </p>
                    <ul className="divide-y divide-border">
                      {r.matches.map((m) => (
                        <li key={m.id} className="flex flex-col gap-2 px-3 py-2 text-sm md:flex-row md:items-center">
                          <div className="min-w-0 flex-1">
                            <AccountLink accountId={m.id}>{m.name || "Unnamed"}</AccountLink>
                            <span className="ml-2 text-xs text-muted-foreground">
                              {[m.tybid, m.email, m.phone_number, m.account_type].filter(Boolean).join(" · ")}
                              {m.deletion_pending ? " · already being deleted" : ""}
                            </span>
                          </div>
                          {!m.deletion_pending ? (
                            canManage ? (
                              <Button size="sm" variant="destructive" onClick={() => open({ kind: "process", request: r, match: m })}>
                                <Check className="h-4 w-4" aria-hidden /> Verify &amp; process
                              </Button>
                            ) : null
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
          </>
        )}
      </div>

      <AppFormDialog
        open={action != null}
        onOpenChange={(isOpen) => {
          if (!isOpen) setAction(null);
        }}
        title={
          action?.kind === "process"
            ? "Delete this account?"
            : action?.kind === "reject"
              ? "Reject deletion request"
              : "Cancel deletion"
        }
        description={
          action?.kind === "process"
            ? action.match
              ? `${action.match.name}${action.match.tybid ? ` (${action.match.tybid})` : ""}`
              : "Paste the account ID."
            : action?.kind === "reject"
              ? `${action ? requesterLabel(action.request) : ""}`
              : action
                ? `${requesterLabel(action.request)} will be able to sign in again. Anything deletion switched off (Paystack subscription, auto-renewal, booking reminders) stays off — you'll get a follow-up list.`
                : undefined
        }
        onSubmit={submit}
        submitLabel={action?.kind === "process" ? "Deactivate & schedule deletion" : action?.kind === "reject" ? "Reject" : "Restore account"}
        isSubmitting={busy}
      >
        {action?.kind === "process" && !action.match ? (
          <div className="flex flex-col gap-2">
            <label htmlFor="deletion-account-id" className="text-xs font-semibold text-foreground">
              Account ID
            </label>
            <input
              id="deletion-account-id"
              value={manualAccountId}
              onChange={(e) => setManualAccountId(e.target.value)}
              placeholder="e.g. 3f2b…"
              className="w-full rounded-md border border-primary/15 bg-card px-3 py-2 font-mono text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
        ) : null}
        {action?.kind !== "cancel" ? (
          <TextareaField
            label={action?.kind === "reject" ? "Reason (kept on the request)" : "How you verified them (optional)"}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder={action?.kind === "reject" ? "e.g. Couldn't confirm identity by phone" : "e.g. Called the member on their number on file"}
          />
        ) : null}
      </AppFormDialog>
    </div>
  );
};
