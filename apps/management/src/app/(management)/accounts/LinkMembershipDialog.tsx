"use client";

import { useEffect, useState } from "react";
import { Link2 } from "lucide-react";
import { toast } from "sonner";

import { OpsButton, OpsFormDialog, OpsInput } from "@/components/ops/controls";
import { getErrorMessage } from "@/lib/errors";
import { useLinkMembershipByStaff } from "@/hooks/api/use-broadcast";
import { useLinkCandidates, useMembershipRecord } from "@/hooks/api/use-membership-links";
import { useCanManage } from "@/hooks/use-access";
import type { LinkCandidate } from "@/api/agents/membership-links";

type LinkMembershipDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  accountId: string;
  accountLabel: string;
  /** TYBID already on the account, if any -- shown to avoid a pointless re-link. */
  existingTybid?: string | null;
  /** Membership ID to start with (e.g. from a suggested match). */
  initialTybid?: string;
};

const CONFIRM_WORD = "LINK";

function fullName(first?: string | null, last?: string | null): string {
  return [first, last].filter(Boolean).join(" ") || "No name";
}

export function matchReasons(c: Pick<LinkCandidate, "email_match" | "phone_match" | "name_match">): string {
  return [c.email_match && "same email", c.phone_match && "same phone", c.name_match && "similar name"]
    .filter(Boolean)
    .join(" · ");
}

/** Waits for typing to pause before looking the Membership ID up. */
function useDebounced(value: string, ms = 400): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

/**
 * Staff-initiated link of a club-register membership record onto this account.
 *
 * For a member who signed up again instead of activating their imported
 * record. Runs the non-destructive merge: memberships and the Membership ID
 * move to this account, the register record is deactivated rather than
 * deleted, and this account's wallet, bookings and history are never touched.
 *
 * It shows whose record the ID points at and still asks for the word LINK,
 * because a typo would merge the wrong person.
 */
export function LinkMembershipDialog({
  open,
  onOpenChange,
  accountId,
  accountLabel,
  existingTybid,
  initialTybid = "",
}: LinkMembershipDialogProps) {
  const [tybid, setTybid] = useState(initialTybid);
  const [reviewNote, setReviewNote] = useState("");
  const [confirmText, setConfirmText] = useState("");

  useEffect(() => {
    if (open) setTybid(initialTybid);
  }, [open, initialTybid]);

  const linkMutation = useLinkMembershipByStaff();
  const trimmedTybid = tybid.trim();
  const lookup = useDebounced(trimmedTybid);
  const recordQuery = useMembershipRecord(open ? lookup : "");
  const record = lookup === trimmedTybid ? recordQuery.data : undefined;
  const candidates = useLinkCandidates(open && !initialTybid ? accountId : undefined);
  const suggestions = open && !initialTybid ? candidates.data ?? [] : [];

  const confirmReady = confirmText.trim().toUpperCase() === CONFIRM_WORD;
  const isSelf = record?.id === accountId;
  const canLink = Boolean(record) && !record?.already_linked && !isSelf && confirmReady;

  const handleOpenChange = (next: boolean) => {
    if (!next) {
      setTybid("");
      setReviewNote("");
      setConfirmText("");
    }
    onOpenChange(next);
  };

  const blockedReason = !record
    ? "Enter a Membership ID that's on the club register."
    : isSelf
      ? `This account already has ${record.membership_number ?? trimmedTybid}. Nothing to link.`
      : record.already_linked
        ? "That membership is already linked to another account."
        : !confirmReady
          ? `Type ${CONFIRM_WORD} to confirm.`
          : null;

  const handleSubmit = async () => {
    if (!canLink) {
      if (blockedReason) toast.error(blockedReason);
      return;
    }

    try {
      await linkMutation.mutateAsync({
        account_id: accountId,
        tybid: trimmedTybid,
        review_note: reviewNote.trim() || undefined,
      });
      handleOpenChange(false);
      toast.success(`${record?.membership_number ?? trimmedTybid} linked to ${accountLabel}`);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not link the membership"));
    }
  };

  return (
    <OpsFormDialog
      open={open}
      onOpenChange={handleOpenChange}
      title="Link club membership"
      onSubmit={() => void handleSubmit()}
      isSubmitting={linkMutation.isPending}
      submitLabel={linkMutation.isPending ? "Linking…" : "Link membership"}
    >
      <div className="space-y-4">

        {existingTybid ? (
          <p className="text-xs text-muted-foreground">
            This account currently has ID <span className="font-mono">{existingTybid}</span>. It
            will take the club record&apos;s Membership ID instead.
          </p>
        ) : null}

        {suggestions.length > 0 ? (
          <div className="space-y-2">
            <p className="text-xs font-semibold text-foreground">Possible matches</p>
            <div className="flex flex-wrap gap-2">
              {suggestions.map((c) => (
                <button
                  key={c.record_id}
                  type="button"
                  onClick={() => setTybid(c.record_tybid)}
                  className="rounded-md border border-border bg-card px-2.5 py-1.5 text-left text-xs hover:bg-muted"
                >
                  <span className="font-medium text-foreground">
                    {fullName(c.record_first_name, c.record_last_name)}
                  </span>{" "}
                  <span className="font-mono text-muted-foreground">
                    {c.record_membership_number ?? c.record_tybid}
                  </span>
                  <span className="block text-[11px] text-muted-foreground">{matchReasons(c)}</span>
                </button>
              ))}
            </div>
          </div>
        ) : null}

        <div className="space-y-2">
          <label htmlFor="membership-tybid" className="text-xs font-semibold text-foreground">
            Membership ID<span className="ml-1 text-red-500">*</span>
          </label>
          <OpsInput
            id="membership-tybid"
            value={tybid}
            onChange={(event) => setTybid(event.target.value)}
            placeholder="TYB/K030"
            autoComplete="off"
            disabled={linkMutation.isPending}
          />
          {trimmedTybid.length >= 2 && lookup === trimmedTybid ? (
            recordQuery.isLoading ? (
              <p className="text-xs text-muted-foreground">Looking it up…</p>
            ) : recordQuery.isError ? (
              <p className="text-xs text-red-700">
                {getErrorMessage(recordQuery.error, "No membership found for this Membership ID")}
              </p>
            ) : record ? (
              <div className="space-y-1 rounded-md border border-border bg-muted/40 p-3 text-xs">
                <p className="font-medium text-foreground">
                  {fullName(record.first_name, record.last_name)}{" "}
                  <span className="font-mono text-muted-foreground">
                    {record.membership_number ?? record.tybid}
                  </span>
                </p>
                <p className="text-muted-foreground">
                  {[record.plan_name, record.membership_status].filter(Boolean).join(" · ") ||
                    "No membership plan on file"}
                </p>
                <p className="text-muted-foreground">
                  {[record.email, record.phone_number].filter(Boolean).join(" · ") || "No email or phone on file"}
                </p>
                {isSelf ? (
                  <p className="font-medium text-red-700">
                    This account already has this Membership ID. Nothing to link.
                  </p>
                ) : record.already_linked ? (
                  <p className="font-medium text-red-700">This membership is already linked to an account.</p>
                ) : record.has_login ? (
                  <p className="font-medium text-red-700">
                    Someone signs in with this record. Linking signs them out. Only continue if it’s the same person.
                  </p>
                ) : null}
              </div>
            ) : null
          ) : null}
        </div>

        <div className="space-y-2">
          <label htmlFor="membership-review-note" className="text-xs font-semibold text-foreground">
            Review note
          </label>
          <textarea
            id="membership-review-note"
            value={reviewNote}
            onChange={(event) => setReviewNote(event.target.value)}
            rows={2}
            maxLength={500}
            placeholder="Confirmed by phone with the member"
            disabled={linkMutation.isPending}
            className="w-full rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          <p className="text-xs text-muted-foreground">
            Stored on the audit row. Defaults to &quot;Linked by staff&quot;.
          </p>
        </div>

        <div className="space-y-2">
          <label htmlFor="membership-confirm" className="text-xs font-semibold text-foreground">
            Type {CONFIRM_WORD} to confirm
            <span className="ml-1 text-red-500">*</span>
          </label>
          <OpsInput
            id="membership-confirm"
            value={confirmText}
            onChange={(event) => setConfirmText(event.target.value)}
            placeholder={CONFIRM_WORD}
            autoComplete="off"
            disabled={linkMutation.isPending}
            className="font-mono"
          />
        </div>
      </div>
    </OpsFormDialog>
  );
}

/** Button that opens {@link LinkMembershipDialog}. */
export function LinkMembershipButton({
  accountId,
  accountLabel,
  existingTybid,
  initialTybid,
  disabled,
  label = "Link membership",
}: Omit<LinkMembershipDialogProps, "open" | "onOpenChange"> & {
  disabled?: boolean;
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  const canManage = useCanManage(["accounts", "memberships"]);
  if (!canManage) return null;

  return (
    <>
      <OpsButton
        variant="outline"
        size="sm"
        className="gap-1.5"
        disabled={disabled}
        onClick={(e) => {
          e.stopPropagation();
          setOpen(true);
        }}
      >
        <Link2 className="size-3.5" />
        {label}
      </OpsButton>

      <LinkMembershipDialog
        open={open}
        onOpenChange={setOpen}
        accountId={accountId}
        accountLabel={accountLabel}
        existingTybid={existingTybid}
        initialTybid={initialTybid}
      />
    </>
  );
}
