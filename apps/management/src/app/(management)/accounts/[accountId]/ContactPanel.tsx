"use client";

import { useState } from "react";
import { KeyRound, MailCheck, UserPen } from "lucide-react";
import { toast } from "sonner";

import { EmptyState, Panel } from "@/components/ops/panel";
import { OpsButton, OpsCheckbox, OpsFormDialog, OpsInput } from "@/components/ops/controls";
import { formatDateSafe } from "@/lib/dates";
import { getErrorMessage } from "@/lib/errors";
import {
  useAccountContact,
  useAccountContactAudit,
  useIssueDeskCode,
  useUpdateAccountContact,
} from "@/hooks/api/use-account-contacts";
import type { AccountContact, DeskCode } from "@/api/agents/account-contacts";
import { useCanManage } from "@/hooks/use-access";

const FIELD_LABEL: Record<string, string> = { email: "Email", phone_number: "Phone", email_verified: "Email verified" };

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 px-3 py-2">
      <dt className="shrink-0 font-mono text-[10px] uppercase tracking-widest text-primary/50">{label}</dt>
      <dd className="flex min-w-0 items-center gap-2 truncate text-sm font-medium text-foreground">{children}</dd>
    </div>
  );
}

function Tag({ tone, children }: { tone: "ok" | "warn" | "muted"; children: React.ReactNode }) {
  const cls =
    tone === "ok"
      ? "border-primary/30 text-primary"
      : tone === "warn"
        ? "border-amber-500/40 text-amber-800"
        : "border-border text-muted-foreground";
  return (
    <span className={`inline-flex shrink-0 items-center rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide ${cls}`}>
      {children}
    </span>
  );
}

const DESK_CODE_REASON: Record<string, string> = {
  already_activated: "This member already has a password. They sign in with it, or use “Forgot password”.",
  no_tybid: "This account has no Membership ID, so it can't sign in with one.",
  inactive: "This account is deactivated.",
  tybid_ambiguous: "Another account shares this Membership ID. Fix the duplicate first.",
};

const ACTIVATION_REASON: Record<string, string> = {
  already_activated: "The member already has a password, so no activation code was sent.",
  no_tybid: "This account has no Membership ID, so it can't be activated with one.",
  no_email: "There's no email on file to send an activation code to.",
  delivery_failed: "The activation email could not be sent. Try again in a moment.",
};

function UpdateContactDialog({
  open,
  onOpenChange,
  accountId,
  accountLabel,
  contact,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  accountId: string;
  accountLabel: string;
  contact: AccountContact | undefined;
}) {
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [reason, setReason] = useState("");
  const [sendActivation, setSendActivation] = useState(true);
  const mutation = useUpdateAccountContact(accountId);
  const activated = Boolean(contact?.is_activated);

  // Prefill from the current contact each time the dialog opens.
  const [wasOpen, setWasOpen] = useState(false);
  if (open !== wasOpen) {
    setWasOpen(open);
    if (open) {
      setEmail(contact?.email ?? "");
      setPhone(contact?.phone_number ?? "");
      setReason("");
      setSendActivation(!activated);
    }
  }
  const handleOpenChange = onOpenChange;

  const reasonReady = reason.trim().length >= 3;

  const handleSubmit = async () => {
    if (!reasonReady) {
      toast.error("Enter a reason for this change.");
      return;
    }
    const payload = {
      email: email.trim() && email.trim() !== (contact?.email ?? "") ? email.trim() : undefined,
      phone_number: phone.trim() && phone.trim() !== (contact?.phone_number ?? "") ? phone.trim() : undefined,
      reason: reason.trim(),
      send_activation: sendActivation && !activated,
    };
    if (!payload.email && !payload.phone_number && !payload.send_activation) {
      toast.error("Nothing to update -- change the email or phone, or tick “send activation code”.");
      return;
    }
    try {
      const result = await mutation.mutateAsync(payload);
      const changed = result.changed_fields.map((f) => FIELD_LABEL[f] ?? f).join(" and ");
      if (changed) toast.success(`${changed} updated for ${accountLabel}`);
      const activation = result.activation;
      if (payload.send_activation && activation) {
        if (activation.sent) {
          toast.success(
            `Activation code sent to ${activation.masked_destination ?? "the email on file"}. ` +
              "The member taps “Activate with your Membership ID” → “I already have a code”.",
          );
        } else if (activation.reason) {
          toast.warning(ACTIVATION_REASON[activation.reason] ?? "No activation code was sent.");
        }
      }
      onOpenChange(false);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not update the contact details"));
    }
  };

  return (
    <OpsFormDialog
      open={open}
      onOpenChange={handleOpenChange}
      title="Update contact & send activation"
      onSubmit={() => void handleSubmit()}
      isSubmitting={mutation.isPending}
      submitLabel={mutation.isPending ? "Saving…" : "Save changes"}
    >
      <div className="space-y-4">
        <div className="space-y-2">
          <label htmlFor="contact-email" className="text-xs font-semibold text-foreground">
            Email
          </label>
          <OpsInput
            id="contact-email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="member@example.com"
            autoComplete="off"
            disabled={mutation.isPending}
          />
          <p className="text-xs text-muted-foreground">
            A new email is unverified until they enter the code we send.
          </p>
        </div>

        <div className="space-y-2">
          <label htmlFor="contact-phone" className="text-xs font-semibold text-foreground">
            Phone
          </label>
          <OpsInput
            id="contact-phone"
            type="tel"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            placeholder="+234 801 234 5678"
            autoComplete="off"
            disabled={mutation.isPending}
          />
        </div>

        <div className="space-y-2">
          <label htmlFor="contact-reason" className="text-xs font-semibold text-foreground">
            Reason<span className="ml-1 text-red-500">*</span>
          </label>
          <textarea
            id="contact-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            rows={2}
            maxLength={500}
            placeholder="Member at the desk with photo ID; old email no longer used"
            disabled={mutation.isPending}
            className="w-full rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          <p className="text-xs text-muted-foreground">Saved on the audit log for this account.</p>
        </div>

        <label className="flex items-start gap-2 text-sm">
          <OpsCheckbox
            checked={sendActivation && !activated}
            disabled={activated || mutation.isPending}
            onCheckedChange={(value) => setSendActivation(value === true)}
            className="mt-0.5"
          />
          <span>
            <span className="font-medium text-foreground">Send activation code</span>
            <span className="block text-xs text-muted-foreground">
              {activated
                ? "Already activated. The member signs in with their password."
                : "Emails a 6-digit code (valid 10 minutes) to set their first password in the app."}
            </span>
          </span>
        </label>
      </div>
    </OpsFormDialog>
  );
}

/** Marks the email on file as verified once staff have confirmed it with the
 *  member, for when the verification code email never arrives. Audited. */
function VerifyEmailDialog({
  open,
  onOpenChange,
  accountId,
  email,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  accountId: string;
  email: string;
}) {
  const [reason, setReason] = useState("");
  const mutation = useUpdateAccountContact(accountId);

  const handleSubmit = async () => {
    if (reason.trim().length < 3) {
      toast.error("Enter how you confirmed this email.");
      return;
    }
    try {
      await mutation.mutateAsync({ mark_email_verified: true, send_activation: false, reason: reason.trim() });
      toast.success(`${email} marked as verified. They can sign in now.`);
      setReason("");
      onOpenChange(false);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not verify the email"));
    }
  };

  return (
    <OpsFormDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Mark email as verified"
      onSubmit={() => void handleSubmit()}
      isSubmitting={mutation.isPending}
      submitLabel={mutation.isPending ? "Saving…" : "Mark verified"}
    >
      <div className="space-y-2">
        <p className="text-sm text-muted-foreground">
          Only do this after confirming with the member that <span className="font-medium text-foreground">{email}</span> is
          theirs. They can then sign in without the email code.
        </p>
        <label htmlFor="verify-reason" className="text-xs font-semibold text-foreground">
          How you confirmed it<span className="ml-1 text-red-500">*</span>
        </label>
        <textarea
          id="verify-reason"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          rows={2}
          maxLength={500}
          placeholder="Called the member; code email never arrived"
          disabled={mutation.isPending}
          className="w-full rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
        <p className="text-xs text-muted-foreground">Saved on the audit log for this account.</p>
      </div>
    </OpsFormDialog>
  );
}

/** Contact details, first-time activation status, desk-assisted updates and
 *  the contact-change audit trail for one account. */
export function ContactPanel({ accountId, accountLabel }: { accountId: string; accountLabel: string }) {
  const canManage = useCanManage("accounts");
  const canIssueCode = useCanManage(["accounts", "starter"]);
  const [open, setOpen] = useState(false);
  const [verifyOpen, setVerifyOpen] = useState(false);
  const contactQuery = useAccountContact(accountId);
  const auditQuery = useAccountContactAudit(accountId);
  const contact = contactQuery.data;
  const audit = auditQuery.data ?? [];
  const deskCode = useIssueDeskCode(accountId);
  const [issued, setIssued] = useState<DeskCode | null>(null);

  const handleDeskCode = async () => {
    try {
      const result = await deskCode.mutateAsync();
      if (result.issued) setIssued(result);
      else toast.warning(DESK_CODE_REASON[result.reason ?? ""] ?? "No sign-in code was issued.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not issue a sign-in code"));
    }
  };

  return (
    <Panel
      title="Contact & sign-in"
      actions={
        <div className="flex flex-wrap gap-2">
          {canIssueCode && contact && !contact.is_activated ? (
            <OpsButton size="sm" className="gap-1.5" onClick={() => void handleDeskCode()} disabled={deskCode.isPending}>
              <KeyRound className="size-3.5" />
              {deskCode.isPending ? "Issuing…" : "Issue sign-in code"}
            </OpsButton>
          ) : null}
          {canManage ? (
            <OpsButton size="sm" variant="outline" className="gap-1.5" onClick={() => setOpen(true)} disabled={!contact}>
              <UserPen className="size-3.5" />
              Update contact & send activation
            </OpsButton>
          ) : null}
        </div>
      }
    >
      {issued?.code ? (
        <div className="m-3 rounded-md border border-primary/30 bg-primary/5 p-3">
          <p className="text-xs text-muted-foreground">Give this code to the member in person. It works once, until {formatDateSafe(issued.expires_at, "MMM d, p", "tomorrow")}.</p>
          <p className="my-2 font-mono text-3xl font-semibold tracking-[0.3em] text-foreground">{issued.code}</p>
          <p className="text-xs text-muted-foreground">
            In the app: <span className="font-medium text-foreground">Activate with your Membership ID</span> → enter{" "}
            <span className="font-mono font-medium text-foreground">TYB/{issued.tybid}</span> →{" "}
            <span className="font-medium text-foreground">I already have a code</span> → enter the code → set a password.
          </p>
        </div>
      ) : null}
      {!contact ? (
        <div className="p-3">
          <EmptyState label={contactQuery.isLoading ? "Loading contact details…" : "Contact details unavailable."} />
        </div>
      ) : (
        <dl className="divide-y divide-primary/10">
          <Row label="Membership ID">
            <span className="font-mono">{contact.tybid ? `TYB/${contact.tybid}` : "N/A"}</span>
          </Row>
          <Row label="Email">
            <span className="truncate">{contact.email || "N/A"}</span>
            {contact.email ? (
              <Tag tone={contact.is_verified ? "ok" : "warn"}>{contact.is_verified ? "Verified" : "Unverified"}</Tag>
            ) : null}
            {canManage && contact.email && !contact.is_verified ? (
              <OpsButton size="sm" variant="outline" className="h-6 gap-1 px-2 text-xs" onClick={() => setVerifyOpen(true)}>
                <MailCheck className="size-3" /> Mark verified
              </OpsButton>
            ) : null}
          </Row>
          <Row label="Phone">{contact.phone_number || "N/A"}</Row>
          <Row label="App sign-in">
            {contact.is_activated ? (
              <Tag tone="ok">Activated</Tag>
            ) : (
              <>
                <Tag tone="warn">Not activated</Tag>
                {contact.last_activation_sent_at ? (
                  <span className="flex items-center gap-1 text-xs text-muted-foreground">
                    <MailCheck className="size-3" />
                    code sent {formatDateSafe(contact.last_activation_sent_at, "MMM d, p", "")}
                  </span>
                ) : null}
              </>
            )}
          </Row>
        </dl>
      )}

      <div className="border-t border-primary/10">
        <p className="px-3 pt-2 font-mono text-[10px] uppercase tracking-widest text-primary/50">Contact change log</p>
        {audit.length === 0 ? (
          <p className="px-3 py-2 text-xs text-muted-foreground">
            {auditQuery.isLoading ? "Loading…" : "No contact changes recorded."}
          </p>
        ) : (
          <ul className="divide-y divide-primary/10">
            {audit.map((entry) => (
              <li key={entry.id} className="space-y-0.5 px-3 py-2">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="text-sm text-foreground">
                    <span className="font-medium">{FIELD_LABEL[entry.field] ?? entry.field}</span>{" "}
                    <span className="text-muted-foreground line-through">{entry.old_value || "none"}</span>
                    {" → "}
                    <span className="font-medium">{entry.new_value || "none"}</span>
                  </span>
                  <span className="shrink-0 font-mono text-[10px] uppercase text-primary/50">
                    {formatDateSafe(entry.created_at, "MMM d, yyyy p", "")}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">
                  {entry.changed_by && entry.changed_by === entry.account_id
                    ? "By the member in the app"
                    : `By ${entry.changed_by_name || "staff"}`}
                  {" · "}
                  {entry.reason}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>

      <UpdateContactDialog
        open={open}
        onOpenChange={setOpen}
        accountId={accountId}
        accountLabel={accountLabel}
        contact={contact}
      />
      {contact?.email ? (
        <VerifyEmailDialog open={verifyOpen} onOpenChange={setVerifyOpen} accountId={accountId} email={contact.email} />
      ) : null}
    </Panel>
  );
}
