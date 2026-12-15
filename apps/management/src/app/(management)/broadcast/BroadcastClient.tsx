"use client";

import { PageTitle } from "@/components/ops/page-kit";
import { useMemo, useState } from "react";
import { History, Link2, Mail, Megaphone, Send, TriangleAlert, Users } from "lucide-react";
import { toast } from "sonner";

import { FormField, TextareaField } from "@/components/ui/form-fields";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { AppFormDialog } from "@/components/ui/app-dialog";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { BROADCAST_ACCOUNT_TYPES, type BroadcastAccountType } from "@/api/schemas/broadcast.schema";
import {
  useBroadcastAudience,
  useBroadcastClubNews,
  useBroadcastHistory,
} from "@/hooks/api/use-broadcast";
import { useCanManage } from "@/hooks/use-access";

const TITLE_LIMIT = 120;
const MESSAGE_LIMIT = 500;

const ACCOUNT_TYPE_LABELS: Record<string, string> = {
  golfer: "Golfers",
  staff: "Staff",
  starter: "Starters",
  marshal: "Marshals",
  admin: "Admins",
};

function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

/**
 * Admin console for "club news & offers".
 *
 * `POST /notifications/broadcast/` writes a `club_news` row for every
 * targeted account and cannot be recalled. So the page deliberately does
 * not send on submit -- it stages the copy, shows exactly who will get it
 * (an accurate, server-computed count for the chosen targeting), and only
 * fires from a second, explicit confirmation that requires typing the word
 * SEND. A history panel below shows every past send, since the backend now
 * records one row per broadcast instead of only the per-recipient fan-out.
 */
export const BroadcastClient = () => {
  const canManage = useCanManage();
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [actionUrl, setActionUrl] = useState("");
  const [sendEmail, setSendEmail] = useState(false);
  const [targetEveryone, setTargetEveryone] = useState(true);
  const [selectedTypes, setSelectedTypes] = useState<BroadcastAccountType[]>([]);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const [acknowledgeNoRecall, setAcknowledgeNoRecall] = useState(false);

  const audienceTypes = targetEveryone ? undefined : selectedTypes;
  const audienceQuery = useBroadcastAudience(audienceTypes);
  const historyQuery = useBroadcastHistory();
  const broadcastMutation = useBroadcastClubNews();

  const trimmedTitle = title.trim();
  const trimmedMessage = message.trim();
  const isDraftReady =
    Boolean(trimmedTitle && trimmedMessage) && (targetEveryone || selectedTypes.length > 0);
  const tooLong = trimmedTitle.length > TITLE_LIMIT || trimmedMessage.length > MESSAGE_LIMIT;

  const recipients = audienceQuery.data?.recipients ?? null;
  const recipientsLabel = useMemo(() => {
    if (recipients === null) return "counting…";
    return `${recipients.toLocaleString()} ${recipients === 1 ? "account" : "accounts"}`;
  }, [recipients]);

  const audienceSummary = targetEveryone
    ? "Everyone"
    : selectedTypes.length > 0
      ? selectedTypes.map((type) => ACCOUNT_TYPE_LABELS[type] ?? type).join(", ")
      : "No audience selected";

  const resetForm = () => {
    setTitle("");
    setMessage("");
    setActionUrl("");
    setSendEmail(false);
    setTargetEveryone(true);
    setSelectedTypes([]);
    setConfirmText("");
    setAcknowledgeNoRecall(false);
  };

  const toggleType = (type: BroadcastAccountType) => {
    setSelectedTypes((prev) =>
      prev.includes(type) ? prev.filter((entry) => entry !== type) : [...prev, type],
    );
  };

  const handleOpenConfirm = () => {
    if (!isDraftReady || tooLong) return;
    setConfirmText("");
    setAcknowledgeNoRecall(false);
    setConfirmOpen(true);
  };

  const handleSend = async () => {
    if (!isDraftReady) return;
    try {
      const result = await broadcastMutation.mutateAsync({
        title: trimmedTitle,
        message: trimmedMessage,
        accountTypes: targetEveryone ? undefined : selectedTypes,
        actionUrl: actionUrl.trim() || undefined,
        sendPush: true,
        sendEmail,
      });
      setConfirmOpen(false);
      resetForm();
      toast.success(
        `Broadcast sent to ${(result.data?.recipients ?? 0).toLocaleString()} accounts`,
      );
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not send the broadcast"));
    }
  };

  const confirmReady = confirmText.trim().toUpperCase() === "SEND" && acknowledgeNoRecall;
  const history = historyQuery.data ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Notifications" />

      <div className="flex flex-col gap-6 rounded-lg border border-border bg-card p-6">
        <div className="flex flex-col gap-2 rounded-md border border-amber-500/30 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="flex items-center gap-2 font-semibold">
            <TriangleAlert className="h-4 w-4" aria-hidden />
            This cannot be recalled
          </div>
          <p>
            Every recipient gets it in their inbox and as a push, plus email if ticked. There is
            no undo.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
          <FormField
            label="Title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="🇳🇬 Independence Kitty is live"
            required
            helperText={`${trimmedTitle.length}/${TITLE_LIMIT} characters`}
          />

          <TextareaField
            label="Message"
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            placeholder="It's Independence Day and the Kitty is on. Morning tees from 5:30am — book your slot and let's play for it."
            required
            rows={4}
            helperText={`${trimmedMessage.length}/${MESSAGE_LIMIT}`}
          />
        </div>

        <FormField
          label="Link (optional)"
          value={actionUrl}
          onChange={(event) => setActionUrl(event.target.value)}
          placeholder="/tournaments"
          helperText="Where tapping it goes, e.g. a tournament or tee-time page."
        />

        <div className="flex flex-col gap-3 rounded-md border border-border p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Users className="h-4 w-4" aria-hidden />
            Audience
          </div>
          <label className="flex cursor-pointer items-center gap-2 text-sm text-foreground">
            <Checkbox
              checked={targetEveryone}
              onCheckedChange={(checked) => setTargetEveryone(checked === true)}
            />
            Everyone (every active, non-guest account)
          </label>
          {!targetEveryone && (
            <div className="flex flex-wrap gap-3 pl-6">
              {BROADCAST_ACCOUNT_TYPES.map((type) => (
                <label
                  key={type}
                  className="flex cursor-pointer items-center gap-2 text-sm text-foreground"
                >
                  <Checkbox
                    checked={selectedTypes.includes(type)}
                    onCheckedChange={() => toggleType(type)}
                  />
                  {ACCOUNT_TYPE_LABELS[type] ?? type}
                </label>
              ))}
            </div>
          )}

          <label className="flex cursor-pointer items-center gap-2 text-sm text-foreground">
            <Checkbox checked={sendEmail} onCheckedChange={(checked) => setSendEmail(checked === true)} />
            <Mail className="h-3.5 w-3.5" aria-hidden />
            Also send email (in addition to push and in-app)
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Megaphone className="h-4 w-4" aria-hidden />
            <span>
              Reaches:{" "}
              {audienceQuery.isError ? (
                <span className="text-red-600">unavailable</span>
              ) : (
                <span className="font-medium text-foreground">{recipientsLabel}</span>
              )}
            </span>
          </div>

          {canManage ? (
            <Button
              type="button"
              onClick={handleOpenConfirm}
              disabled={!isDraftReady || tooLong || broadcastMutation.isPending}
              className={cn(
                "inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground transition",
                (!isDraftReady || tooLong) && "cursor-not-allowed opacity-60",
              )}
            >
              <Send className="h-4 w-4" aria-hidden />
              Review and send
            </Button>
          ) : null}
        </div>
      </div>

      <div className="flex flex-col gap-3 rounded-lg border border-border bg-card p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <History className="h-4 w-4" aria-hidden />
          Send history
        </div>
        {historyQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : history.length === 0 ? (
          <p className="text-sm text-muted-foreground">No broadcasts sent yet.</p>
        ) : (
          <div className="divide-y divide-border">
            {history.map((item) => (
              <div key={item.id} className="flex flex-col gap-1 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-medium text-foreground">{item.title}</p>
                  <span className="text-xs text-muted-foreground">
                    {formatDateTime(item.createdAt)}
                  </span>
                </div>
                <p className="text-sm text-muted-foreground">{item.message}</p>
                <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                  <span>
                    {item.recipientCount.toLocaleString()}{" "}
                    {item.recipientCount === 1 ? "recipient" : "recipients"}
                  </span>
                  <span>
                    {item.accountTypes && item.accountTypes.length > 0
                      ? item.accountTypes
                          .map((type) => ACCOUNT_TYPE_LABELS[type] ?? type)
                          .join(", ")
                      : "Everyone"}
                  </span>
                  {item.sendEmail && <span>Email sent</span>}
                  {item.actionUrl && (
                    <span className="inline-flex items-center gap-1">
                      <Link2 className="h-3 w-3" aria-hidden />
                      {item.actionUrl}
                    </span>
                  )}
                  {item.createdByName && <span>by {item.createdByName}</span>}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <AppFormDialog
        size="sm"
        open={confirmOpen}
        onOpenChange={(open) => {
          setConfirmOpen(open);
          if (!open) {
            setConfirmText("");
            setAcknowledgeNoRecall(false);
          }
        }}
        title="Send this broadcast?"
        description={`${audienceSummary} · ${recipientsLabel}`}
        icon={<Megaphone className="h-4 w-4" aria-hidden />}
        onSubmit={(event) => {
          event.preventDefault();
          if (confirmReady) void handleSend();
        }}
        isSubmitting={broadcastMutation.isPending}
        submitLabel={broadcastMutation.isPending ? "Sending…" : "Send now"}
        footerNote={
          <span className="text-xs text-muted-foreground">
            Type <span className="font-mono font-semibold text-foreground">SEND</span> to enable
            the button.
          </span>
        }
      >
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-2 rounded-md border border-border bg-muted/40 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Preview
            </p>
            <p className="text-base font-semibold text-foreground">{trimmedTitle}</p>
            <p className="text-sm whitespace-pre-wrap text-foreground">{trimmedMessage}</p>
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="broadcast-confirm" className="text-xs font-semibold text-foreground">
              Type SEND to confirm
              <span className="ml-1 text-red-500">*</span>
            </Label>
            <input
              id="broadcast-confirm"
              value={confirmText}
              onChange={(event) => setConfirmText(event.target.value)}
              placeholder="SEND"
              autoComplete="off"
              className="w-full rounded-xl border border-primary/15 bg-card px-3 py-2 font-mono text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>

          <label className="flex cursor-pointer items-start gap-3 rounded-md border border-border p-3">
            <Checkbox
              checked={acknowledgeNoRecall}
              onCheckedChange={(checked) => setAcknowledgeNoRecall(checked === true)}
              className="mt-0.5"
            />
            <span className="text-sm text-foreground">
              I understand this can’t be taken back.
            </span>
          </label>
        </div>
      </AppFormDialog>
    </div>
  );
};
