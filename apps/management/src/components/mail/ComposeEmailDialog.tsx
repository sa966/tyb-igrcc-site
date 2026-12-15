"use client";

import { useState } from "react";
import { toast } from "sonner";

import { emptyDraft, draftToMessage, MAIL_LIMITS, type MailAudience, type MailDraft } from "@/api/schemas/mail.schema";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { useSendMail, useSendMailBroadcast } from "@/hooks/api/use-mail";
import { getErrorMessage } from "@/lib/errors";
import { EmailComposer } from "./EmailComposer";
import { EmailPreview } from "./EmailPreview";

export type MailRecipient = { accountId?: string | null; email?: string | null; name: string };

export type ComposeTarget =
  | { kind: "direct"; recipients: MailRecipient[] }
  | { kind: "broadcast"; audience: MailAudience; count: number | null; audienceLabel: string };

const plural = (n: number, one: string, many: string) => `${n.toLocaleString()} ${n === 1 ? one : many}`;

/**
 * Write a structured email, review it, then send: to the given people, or to
 * a broadcast audience. The second step names exactly how many get it.
 */
export function ComposeEmailDialog({
  open,
  onOpenChange,
  target,
  onSent,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  target: ComposeTarget;
  onSent?: () => void;
}) {
  const [draft, setDraft] = useState<MailDraft>(emptyDraft);
  const [step, setStep] = useState<"write" | "review">("write");
  const sendMail = useSendMail();
  const sendBroadcast = useSendMailBroadcast();
  const busy = sendMail.isPending || sendBroadcast.isPending;

  const direct = target.kind === "direct" ? target.recipients : [];
  const reachable = direct.filter((r) => r.accountId || r.email);
  const skipped = direct.length - reachable.length;
  const count = target.kind === "direct" ? reachable.length : target.count;
  const tooMany = target.kind === "direct" && reachable.length > MAIL_LIMITS.recipients;

  const reset = () => {
    setStep("write");
    setDraft(emptyDraft());
    sendMail.reset();
    sendBroadcast.reset();
  };

  const close = (next: boolean) => {
    if (busy) return;
    onOpenChange(next);
    if (!next) reset();
  };

  const review = () => {
    const result = draftToMessage(draft);
    if (!result.ok) return toast.error(result.error);
    if (!count) return toast.error("There is nobody to send this to");
    if (tooMany) return toast.error(`You can email up to ${MAIL_LIMITS.recipients} people at once. Use a broadcast for more.`);
    setStep("review");
  };

  const send = async () => {
    const result = draftToMessage(draft);
    if (!result.ok) return toast.error(result.error);
    try {
      if (target.kind === "direct") {
        const accountIds = reachable.filter((r) => r.accountId).map((r) => r.accountId as string);
        const emails = reachable.filter((r) => !r.accountId && r.email).map((r) => r.email as string);
        const outcome = await sendMail.mutateAsync({ accountIds, emails, message: result.message });
        if (outcome.failed.length === 0) {
          toast.success(`Sent to ${plural(outcome.sent, "person", "people")}`);
        } else {
          const first = outcome.failed[0];
          toast.error(
            `${outcome.sent} sent, ${outcome.failed.length} failed. ${first.recipient}: ${first.error}`,
            { duration: 15000 },
          );
        }
      } else {
        const outcome = await sendBroadcast.mutateAsync({ audience: target.audience, message: result.message });
        toast.success(`Queued for ${plural(outcome.recipients, "person", "people")}. Follow it under History.`);
      }
      onSent?.();
      reset();
      onOpenChange(false);
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't send the email"));
    }
  };

  const who =
    target.kind === "direct"
      ? plural(reachable.length, "person", "people")
      : `${count === null ? "the selected" : plural(count, "account", "accounts")} (${target.audienceLabel})`;

  return (
    <AppFormDialog
      open={open}
      onOpenChange={close}
      size="3xl"
      title={step === "write" ? (target.kind === "direct" ? "Email" : "New broadcast email") : "Review and send"}
      description={
        step === "write"
          ? target.kind === "direct"
            ? reachable.length === 1
              ? `To ${reachable[0].name}`
              : `To ${plural(reachable.length, "person", "people")}${skipped ? `. ${skipped} without an email address will be skipped` : ""}`
            : `To ${who}`
          : `This goes to ${who} and can't be recalled.`
      }
      onSubmit={step === "write" ? review : () => void send()}
      submitLabel={step === "write" ? "Review" : `Send to ${count === null ? "all" : count.toLocaleString()}`}
      isSubmitting={busy}
      secondaryAction={
        step === "review" ? (
          <Button type="button" variant="outline" onClick={() => setStep("write")} disabled={busy}>
            Back
          </Button>
        ) : undefined
      }
    >
      {step === "write" ? (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)]">
          <EmailComposer draft={draft} onChange={setDraft} disabled={busy} />
          <div className="lg:sticky lg:top-0 lg:self-start">
            <p className="mb-2 text-xs font-semibold text-foreground">Preview</p>
            <EmailPreview draft={draft} firstName={target.kind === "direct" ? reachable[0]?.name.split(" ")[0] : undefined} />
          </div>
        </div>
      ) : (
        <div className="mx-auto w-full max-w-md">
          <EmailPreview draft={draft} firstName={target.kind === "direct" ? reachable[0]?.name.split(" ")[0] : undefined} />
        </div>
      )}
    </AppFormDialog>
  );
}
