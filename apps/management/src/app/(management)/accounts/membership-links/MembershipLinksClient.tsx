"use client";

import { AccountLink } from "@/components/ops/account-link";

import { PageTitle } from "@/components/ops/page-kit";
import { useState } from "react";
import { ArrowRight, Check, Link2, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { OpsInput } from "@/components/ops/controls";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { StatusBadge } from "@/components/ui/status-badge";
import { getErrorMessage } from "@/lib/errors";
import type { LinkCandidate, SyncRequest } from "@/api/agents/membership-links";
import {
  useDismissLinkCandidate,
  useLinkCandidates,
  usePendingSyncRequests,
  useReviewSyncRequest,
} from "@/hooks/api/use-membership-links";
import { useCanManage } from "@/hooks/use-access";
import { useLinkMembershipByStaff } from "@/hooks/api/use-broadcast";
import { LinkMembershipButton, matchReasons } from "../LinkMembershipDialog";

function name(first?: string | null, last?: string | null): string {
  return [first, last].filter(Boolean).join(" ") || "No name";
}

function contact(email?: string | null, phone?: string | null): string {
  return [email, phone].filter(Boolean).join(" · ") || "No email or phone";
}

function Person({
  label,
  title,
  id,
  detail,
  accountId,
}: {
  label: string;
  title: string;
  id?: string | null;
  detail: string;
  accountId?: string | null;
}) {
  return (
    <div className="min-w-0 flex-1">
      <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="truncate font-medium text-foreground">
        <AccountLink accountId={accountId}>{title}</AccountLink>{" "}
        {id ? <span className="font-mono text-xs text-muted-foreground">{id}</span> : null}
      </p>
      <p className="truncate text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}

function Section({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="text-base font-medium text-foreground">{title}</h2>
        {subtitle ? <p className="text-sm text-muted-foreground">{subtitle}</p> : null}
      </div>
      <div className="rounded-lg border border-border bg-card">{children}</div>
    </section>
  );
}

const pairKey = (c: LinkCandidate) => `${c.account_id}:${c.record_id}`;

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="p-6 text-center text-sm text-muted-foreground">{children}</p>;
}

/**
 * Golfers who signed up again instead of activating their imported club
 * record end up with no membership and pay non-member prices. This page
 * finds them and links them to the record they already have:
 * - claims members made in the app whose club record has no email (so no
 *   code could prove it), waiting for staff to confirm;
 * - sign-ups that look like an unclaimed club record (same email, phone or
 *   name), for staff to link or dismiss.
 */
export const MembershipLinksClient = () => {
  const canManage = useCanManage(["accounts", "memberships"]);
  const requests = usePendingSyncRequests();
  const candidates = useLinkCandidates();
  const review = useReviewSyncRequest();
  const dismiss = useDismissLinkCandidate();
  const [confirming, setConfirming] = useState<{ request: SyncRequest; approve: boolean } | null>(null);
  const link = useLinkMembershipByStaff();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulk, setBulk] = useState<"link" | "dismiss" | null>(null);
  const [bulkConfirm, setBulkConfirm] = useState("");
  const [bulkRunning, setBulkRunning] = useState(false);

  const submitReview = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!confirming) return;
    try {
      await review.mutateAsync({ id: confirming.request.id, approve: confirming.approve });
      toast.success(confirming.approve ? "Membership linked" : "Claim rejected");
      setConfirming(null);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not review the claim"));
    }
  };

  const dismissPair = async (c: LinkCandidate) => {
    try {
      await dismiss.mutateAsync({ accountId: c.account_id, tybid: c.record_tybid });
      toast.success("Hidden from suggestions");
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not dismiss the suggestion"));
    }
  };

  const pending = requests.data ?? [];
  const pairs = candidates.data ?? [];
  const chosen = pairs.filter((c) => selected.has(pairKey(c)));

  // A sign-up links to one club record and a record to one sign-up, so a
  // pair can't be picked alongside another that shares either side.
  const clashes = (c: LinkCandidate) =>
    !selected.has(pairKey(c)) &&
    chosen.some((x) => x.account_id === c.account_id || x.record_id === c.record_id);

  const toggle = (c: LinkCandidate, on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (on) next.add(pairKey(c));
      else next.delete(pairKey(c));
      return next;
    });

  const selectStrongMatches = () => {
    const next = new Set<string>();
    const used = new Set<string>();
    for (const c of pairs) {
      if (!(c.email_match || c.phone_match)) continue;
      if (used.has(c.account_id) || used.has(c.record_id)) continue;
      used.add(c.account_id);
      used.add(c.record_id);
      next.add(pairKey(c));
    }
    setSelected(next);
  };

  const runBulk = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!bulk || (bulk === "link" && bulkConfirm.trim().toUpperCase() !== "LINK")) return;
    setBulkRunning(true);
    const failed: string[] = [];
    // One at a time: each link is a merge, and the server checks each pair.
    for (const c of chosen) {
      try {
        if (bulk === "link") {
          await link.mutateAsync({
            account_id: c.account_id,
            tybid: c.record_tybid,
            review_note: "Linked in bulk from Membership links",
          });
        } else {
          await dismiss.mutateAsync({ accountId: c.account_id, tybid: c.record_tybid });
        }
      } catch (error) {
        failed.push(`${name(c.account_first_name, c.account_last_name)}: ${getErrorMessage(error, "failed")}`);
      }
    }
    setBulkRunning(false);
    setBulk(null);
    setBulkConfirm("");
    setSelected(new Set());
    const done = chosen.length - failed.length;
    const verb = bulk === "link" ? "linked" : "dismissed";
    if (failed.length === 0) toast.success(`${done} ${done === 1 ? "pair" : "pairs"} ${verb}`);
    else toast.error(`${done} ${verb}, ${failed.length} failed: ${failed.join("; ")}`, { duration: 15000 });
  };

  return (
    <div className="flex flex-col gap-8">
      <PageTitle title="Membership links" />

      <Section
        title="To approve"
      >
        {requests.isLoading ? (
          <Empty>Loading…</Empty>
        ) : requests.isError ? (
          <Empty>{getErrorMessage(requests.error, "Couldn't load claims")}</Empty>
        ) : pending.length === 0 ? (
          <Empty>Nothing to approve.</Empty>
        ) : (
          <ul className="divide-y divide-border">
            {pending.map((r) => (
              <li key={r.id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:gap-6">
                <Person
                  label="Signed up as"
                  title={name(r.requester_first_name, r.requester_last_name)}
                  detail={contact(r.requester_email_current, r.requester_phone)}
                  accountId={r.requester_account_id}
                />
                <ArrowRight className="hidden h-4 w-4 shrink-0 text-muted-foreground md:block" aria-hidden />
                <Person
                  label="Club record"
                  title={name(r.target_first_name, r.target_last_name)}
                  id={r.tybid}
                  detail={contact(r.target_email_current, r.target_phone)}
                />
                {canManage ? (
                  <div className="flex shrink-0 gap-2">
                    <Button variant="outline" size="sm" onClick={() => setConfirming({ request: r, approve: false })}>
                      <X className="h-4 w-4" aria-hidden /> Reject
                    </Button>
                    <Button size="sm" onClick={() => setConfirming({ request: r, approve: true })}>
                      <Check className="h-4 w-4" aria-hidden /> Approve
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section
        title="Possible matches"
      >
        {candidates.isLoading ? (
          <Empty>Loading…</Empty>
        ) : candidates.isError ? (
          <Empty>{getErrorMessage(candidates.error, "Couldn't load suggestions")}</Empty>
        ) : pairs.length === 0 ? (
          <Empty>No matches.</Empty>
        ) : (
          <>
          {canManage ? (
            <div className="flex flex-wrap items-center gap-2 border-b border-border p-3 text-sm">
              <span className="text-muted-foreground">
                {chosen.length > 0 ? `${chosen.length} selected` : "Select to link or dismiss in bulk."}
              </span>
              <div className="ml-auto flex flex-wrap gap-2">
                <Button variant="outline" size="sm" onClick={selectStrongMatches}>
                  Select same email/phone
                </Button>
                {chosen.length > 0 ? (
                  <>
                    <Button variant="outline" size="sm" onClick={() => setSelected(new Set())}>
                      Clear
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => setBulk("dismiss")}>
                      Not the same person ({chosen.length})
                    </Button>
                    <Button size="sm" onClick={() => setBulk("link")}>
                      <Link2 className="h-4 w-4" aria-hidden /> Link selected ({chosen.length})
                    </Button>
                  </>
                ) : null}
              </div>
            </div>
          ) : null}
          <ul className="divide-y divide-border">
            {pairs.map((c) => {
              const accountLabel = name(c.account_first_name, c.account_last_name);
              return (
                <li
                  key={`${c.account_id}:${c.record_id}`}
                  className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:gap-6"
                >
                  {canManage ? (
                    <Checkbox
                      aria-label={`Select ${accountLabel}`}
                      checked={selected.has(pairKey(c))}
                      disabled={clashes(c)}
                      onCheckedChange={(on) => toggle(c, on === true)}
                    />
                  ) : null}
                  <Person
                    label="Signed up as"
                    title={accountLabel}
                    id={c.account_tybid}
                    detail={contact(c.account_email, c.account_phone)}
                    accountId={c.account_id}
                  />
                  <ArrowRight className="hidden h-4 w-4 shrink-0 text-muted-foreground md:block" aria-hidden />
                  <Person
                    label="Club record"
                    title={name(c.record_first_name, c.record_last_name)}
                    id={c.record_membership_number ?? c.record_tybid}
                    detail={contact(c.record_email, c.record_phone)}
                  />
                  <StatusBadge tone={c.email_match || c.phone_match ? "success" : "accent"}>
                    {matchReasons(c)}
                  </StatusBadge>
                  {canManage ? (
                    <div className="flex shrink-0 gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={dismiss.isPending}
                        onClick={() => void dismissPair(c)}
                      >
                        Not the same person
                      </Button>
                      <LinkMembershipButton
                        accountId={c.account_id}
                        accountLabel={accountLabel}
                        existingTybid={c.account_tybid}
                        initialTybid={c.record_tybid}
                        label="Link"
                      />
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
          </>
        )}
      </Section>

      <AppFormDialog
        size="sm"
        open={bulk != null}
        onOpenChange={(open) => {
          if (!open && !bulkRunning) {
            setBulk(null);
            setBulkConfirm("");
          }
        }}
        title={bulk === "link" ? `Link ${chosen.length} memberships?` : `Dismiss ${chosen.length} suggestions?`}
        onSubmit={runBulk}
        submitLabel={bulkRunning ? "Working…" : bulk === "link" ? "Link all" : "Dismiss all"}
        isSubmitting={bulkRunning}
      >
        <ul className="max-h-48 space-y-1 overflow-y-auto text-sm">
          {chosen.map((c) => (
            <li key={pairKey(c)} className="text-muted-foreground">
              {name(c.account_first_name, c.account_last_name)} →{" "}
              <span className="text-foreground">{name(c.record_first_name, c.record_last_name)}</span>{" "}
              <span className="font-mono text-xs">{c.record_membership_number ?? c.record_tybid}</span>
            </li>
          ))}
        </ul>
        {bulk === "link" ? (
          <div className="space-y-1 pt-2">
            <label htmlFor="bulk-confirm" className="text-xs font-semibold text-foreground">
              Type LINK to confirm
            </label>
            <OpsInput
              id="bulk-confirm"
              value={bulkConfirm}
              onChange={(e) => setBulkConfirm(e.target.value)}
              placeholder="LINK"
              autoComplete="off"
              className="font-mono"
            />
          </div>
        ) : null}
      </AppFormDialog>

      <AppFormDialog
        size="sm"
        open={confirming != null}
        onOpenChange={(open) => {
          if (!open) setConfirming(null);
        }}
        title={confirming?.approve ? "Link this membership?" : "Reject this claim?"}
        description={
          confirming
            ? confirming.approve
              ? `${name(confirming.request.target_first_name, confirming.request.target_last_name)} (${confirming.request.tybid}) moves onto ${name(confirming.request.requester_first_name, confirming.request.requester_last_name)}'s account. The club record is deactivated, nothing is deleted.` : undefined
            : undefined
        }
        onSubmit={submitReview}
        submitLabel={confirming?.approve ? "Link membership" : "Reject"}
        isSubmitting={review.isPending}
      >
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Link2 className="h-4 w-4" aria-hidden />
          Only approve if you&apos;ve confirmed it&apos;s the same person.
        </p>
      </AppFormDialog>
    </div>
  );
};
