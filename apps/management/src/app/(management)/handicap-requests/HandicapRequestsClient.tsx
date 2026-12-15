"use client";

import { AccountLink } from "@/components/ops/account-link";

import { PageTitle, FilterMenu } from "@/components/ops/page-kit";
import { useUrlState } from "@/hooks/use-url-state";
import { useState } from "react";
import { ArrowRight, Check, Gauge, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { TextareaField } from "@/components/ui/form-fields";
import { StatusBadge, type StatusBadgeTone } from "@/components/ui/status-badge";
import { getErrorMessage } from "@/lib/errors";
import type { HandicapRequest, HandicapRequestStatus } from "@/api/agents/handicap-requests";
import { useHandicapRequests, useReviewHandicapRequest } from "@/hooks/api/use-handicap-requests";
import { useCanManage } from "@/hooks/use-access";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { SelectionBar, useListSelection } from "@/components/ops/list-selection";
import { Checkbox } from "@/components/ui/checkbox";

const FILTERS: { value: HandicapRequestStatus | undefined; label: string }[] = [
  { value: "pending", label: "Pending" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: undefined, label: "All" },
];

const STATUS_TONE: Record<HandicapRequestStatus, StatusBadgeTone> = {
  pending: "accent",
  approved: "success",
  rejected: "destructive",
};

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

function formatHcp(value: number | null | undefined): string {
  return value == null ? "—" : value.toFixed(1);
}

function playerName(r: HandicapRequest): string {
  return [r.first_name, r.last_name].filter(Boolean).join(" ") || r.username || r.email || "Player";
}

type Review = { request: HandicapRequest; approve: boolean };

/**
 * Players can't edit their own handicap index; they ask for a change and
 * staff decide here. Approving sets the index (and refreshes any live
 * scoreboards), rejecting needs a note — both notify the player.
 */
export const HandicapRequestsClient = () => {
  const canManage = useCanManage();
  const [filterParam, setFilterParam] = useUrlState("status", "pending");
  const filter = filterParam === "all" ? undefined : (filterParam as HandicapRequestStatus);
  const setFilter = (value: HandicapRequestStatus | undefined) => setFilterParam(value ?? "all");
  const [review, setReview] = useState<Review | null>(null);
  const [note, setNote] = useState("");
  const query = useHandicapRequests(filter);
  const reviewMutation = useReviewHandicapRequest();
  const rows = query.data ?? [];
  const selection = useListSelection(rows, (r) => r.id, (r) => canManage && r.status === "pending");

  const openReview = (request: HandicapRequest, approve: boolean) => {
    setNote("");
    setReview({ request, approve });
  };

  const submitReview = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!review) return;
    if (!review.approve && !note.trim()) {
      toast.error("Add a note so the player knows why.");
      return;
    }
    try {
      await reviewMutation.mutateAsync({
        id: review.request.id,
        approve: review.approve,
        note: note.trim() || undefined,
      });
      toast.success(
        review.approve
          ? `${playerName(review.request)}'s handicap is now ${formatHcp(review.request.requested_handicap)}`
          : "Request rejected — the player has been notified",
      );
      setReview(null);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not review the request"));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Handicap requests" />

      <div className="rounded-lg border border-border bg-card">
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
          <FilterMenu
            label="Status"
            options={FILTERS.map((f) => ({ label: f.label, value: f.value ?? "all" }))}
            defaultValue="pending"
            value={filter ?? "all"}
            onChange={(v) => setFilter(v === "all" ? undefined : (v as HandicapRequestStatus))}
          />
        </div>
        {query.isLoading ? (
          <p className="p-6 text-sm text-muted-foreground">Loading requests…</p>
        ) : query.isError ? (
          <div className="flex flex-col items-start gap-3 p-6 text-sm">
            <p className="text-red-700">{getErrorMessage(query.error, "Couldn't load handicap requests")}</p>
            <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
              Try again
            </Button>
          </div>
        ) : rows.length === 0 ? (
          <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
            <Gauge className="h-6 w-6" aria-hidden />
            {filter === "pending" ? "No requests waiting for review." : "No requests here yet."}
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
              <BulkActionButton
                rows={selection.selected}
                label="Reject"
                done="rejected"
                note={{ label: "Reason for the players", required: true, placeholder: "e.g. Not enough qualifying cards yet" }}
                rowLabel={playerName}
                run={(r, note) => reviewMutation.mutateAsync({ id: r.id, approve: false, note })}
                onDone={selection.clear}
              />
              <BulkActionButton
                rows={selection.selected}
                label="Approve"
                done="approved"
                variant="default"
                note={{ label: "Note (optional)", placeholder: "e.g. Verified against WHS record" }}
                rowLabel={(r) => `${playerName(r)}: ${formatHcp(r.current_handicap)} → ${formatHcp(r.requested_handicap)}`}
                run={(r, note) => reviewMutation.mutateAsync({ id: r.id, approve: true, note: note || undefined })}
                onDone={selection.clear}
              />
            </SelectionBar>
          ) : null}
          <ul className="divide-y divide-border">
            {rows.map((r) => (
              <li key={r.id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:gap-6">
                {selection.canSelect(r) ? (
                  <Checkbox
                    aria-label={`Select ${playerName(r)}`}
                    checked={selection.isSelected(r)}
                    onCheckedChange={(on) => selection.toggle(r, on === true)}
                  />
                ) : null}
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <AccountLink accountId={r.account_id}>{playerName(r)}</AccountLink>
                    {r.tybid ? <span className="text-xs text-muted-foreground">{r.tybid}</span> : null}
                    <StatusBadge tone={STATUS_TONE[r.status]}>{r.status}</StatusBadge>
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-sm tabular-nums">
                    <span className="text-muted-foreground">{formatHcp(r.current_handicap)}</span>
                    <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" aria-label="to" />
                    <span className="font-semibold text-foreground">{formatHcp(r.requested_handicap)}</span>
                    {r.status === "pending" &&
                    r.live_handicap != null &&
                    r.current_handicap != null &&
                    r.live_handicap !== r.current_handicap ? (
                      <span className="text-xs text-amber-700">
                        (index is now {formatHcp(r.live_handicap)})
                      </span>
                    ) : null}
                  </div>
                  {r.reason ? <p className="mt-1 text-sm text-foreground/80">“{r.reason}”</p> : null}
                  <p className="mt-1 text-xs text-muted-foreground">
                    Requested {formatDate(r.created_at)}
                    {r.reviewed_at ? ` · Reviewed ${formatDate(r.reviewed_at)}` : ""}
                    {r.review_note ? ` · Note: ${r.review_note}` : ""}
                  </p>
                </div>
                {r.status === "pending" ? (
                  <div className="flex shrink-0 gap-2">
                    {canManage ? (
                      <Button variant="outline" size="sm" onClick={() => openReview(r, false)}>
                        <X className="h-4 w-4" aria-hidden /> Reject
                      </Button>
                    ) : null}
                    {canManage ? (
                      <Button size="sm" onClick={() => openReview(r, true)}>
                        <Check className="h-4 w-4" aria-hidden /> Approve
                      </Button>
                    ) : null}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
          </>
        )}
      </div>

      <AppFormDialog
        size="sm"
        open={review != null}
        onOpenChange={(open) => {
          if (!open) setReview(null);
        }}
        title={review?.approve ? "Approve handicap change" : "Reject handicap change"}
        description={
          review
            ? `${playerName(review.request)}: ${formatHcp(review.request.current_handicap)} → ${formatHcp(review.request.requested_handicap)}`
            : undefined
        }
        onSubmit={submitReview}
        submitLabel={review?.approve ? "Approve" : "Reject"}
        isSubmitting={reviewMutation.isPending}
      >
        <TextareaField
          label={review?.approve ? "Note (optional)" : "Reason for the player"}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder={review?.approve ? "e.g. Verified against WHS record" : "e.g. Not enough qualifying cards yet"}
          required={!review?.approve}
          rows={3}
        />
      </AppFormDialog>
    </div>
  );
};
