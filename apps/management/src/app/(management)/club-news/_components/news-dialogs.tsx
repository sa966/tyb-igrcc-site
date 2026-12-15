"use client";

import { AccountLink } from "@/components/ops/account-link";

import { useState } from "react";
import { CalendarClock, CalendarX2, Download, Megaphone, Users, X } from "lucide-react";
import { toast } from "sonner";

import { downloadClubNewsAttendeesCsv, type ClubNews } from "@/api/agents/club-news";
import { AppDialogClose, AppFormDialog } from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { TextareaField } from "@/components/ui/form-fields";
import {
  useCancelClubNewsEvent,
  useClubNewsAttendees,
  usePublishClubNews,
  useScheduleClubNews,
} from "@/hooks/api/use-club-news";
import { getErrorMessage } from "@/lib/errors";

import { formatLagos, isoToLagosInput, lagosInputToIso } from "./news-utils";

type DialogBase = { item: ClubNews | null; onClose: () => void; onDone?: (item: ClubNews) => void };

/** Admin: publish now. Push respects golfers' opt-outs + the 4h cap unless urgent. */
export function PublishDialog({ item, onClose, onDone }: DialogBase) {
  const publish = usePublishClubNews();
  const [sendPush, setSendPush] = useState(true);
  // Reset the checkbox each time a different post opens the dialog.
  const [forId, setForId] = useState<string | null>(null);
  if (item && item.id !== forId) {
    setForId(item.id);
    setSendPush(true);
  }

  const submit = async () => {
    if (!item) return;
    try {
      const result = await publish.mutateAsync({ id: item.id, sendPush });
      toast.success(
        result.recipients
          ? `Published — in ${result.recipients.toLocaleString()} golfers' inboxes`
          : "Published (golfers were already notified about this post)",
      );
      onDone?.(result);
      onClose();
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't publish"));
    }
  };

  return (
    <AppFormDialog
      size="sm"
      open={Boolean(item)}
      onOpenChange={(open) => !open && onClose()}
      title="Publish now?"
      icon={<Megaphone className="h-4 w-4" aria-hidden />}
      onSubmit={() => void submit()}
      isSubmitting={publish.isPending}
      submitLabel={publish.isPending ? "Publishing…" : "Publish"}
    >
      {item ? (
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1 rounded-md border border-border bg-muted/40 p-4">
            <p className="text-base font-semibold text-foreground">{item.title}</p>
            {item.summary ? <p className="text-sm text-muted-foreground">{item.summary}</p> : null}
          </div>
          {item.is_urgent ? (
            <p className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-800">
              Urgent: a push goes to <strong>every</strong> active golfer, including those who turned club-news
              push off, and ignores the one-push-per-4-hours limit.
            </p>
          ) : null}
          <label className="flex cursor-pointer items-start gap-3 text-sm text-foreground">
            <Checkbox className="mt-0.5" checked={sendPush} onCheckedChange={(checked) => setSendPush(checked === true)} />
            <span>
              Also send a push notification
              <span className="block text-xs text-muted-foreground">
                {item.is_urgent
                  ? "Use for urgent notices."
                  : "Skipped for golfers who turned club-news push off, and for anyone who got a club-news push in the last 4 hours."}
              </span>
            </span>
          </label>
          {!sendPush ? (
            <p className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              In-app only. A push can&apos;t be sent for this post later, even if you edit and re-publish it.
            </p>
          ) : null}
        </div>
      ) : null}
    </AppFormDialog>
  );
}

/** Staff: submit a time for admin approval. Admin: schedule directly. */
export function ScheduleDialog({ item, onClose, onDone, isAdmin }: DialogBase & { isAdmin: boolean }) {
  const schedule = useScheduleClubNews();
  const [value, setValue] = useState("");
  const [inPast, setInPast] = useState(false);
  const [forId, setForId] = useState<string | null>(null);
  if (item && item.id !== forId) {
    setForId(item.id);
    setValue(isoToLagosInput(item.publish_at));
    setInPast(false);
  }
  const iso = lagosInputToIso(value);
  const isPast = (v: string) => {
    const at = lagosInputToIso(v);
    return at ? Date.parse(at) <= Date.now() : false;
  };

  const submit = async () => {
    if (!item || !iso) return;
    if (isPast(value)) {
      setInPast(true);
      return;
    }
    try {
      const result = await schedule.mutateAsync({ id: item.id, publishAt: iso });
      toast.success(
        result.status === "pending_approval"
          ? "Sent for admin approval"
          : `Scheduled for ${formatLagos(result.publish_at ?? iso)}`,
      );
      onDone?.(result);
      onClose();
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't schedule"));
    }
  };

  return (
    <AppFormDialog
      open={Boolean(item)}
      onOpenChange={(open) => !open && onClose()}
      title={isAdmin ? "Schedule publishing" : "Submit for approval"}
      icon={<CalendarClock className="h-4 w-4" aria-hidden />}
      onSubmit={() => void submit()}
      isSubmitting={schedule.isPending}
      submitLabel={schedule.isPending ? "Saving…" : isAdmin ? "Schedule" : "Submit"}
    >
      <div className="flex flex-col gap-2">
        <label className="flex flex-col gap-1.5 text-xs font-semibold text-foreground">
          Publish at (Lagos time)
          <input
            type="datetime-local"
            required
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              setInPast(isPast(e.target.value));
            }}
            className="h-10 rounded-xl border border-primary/15 bg-card px-3 text-sm font-normal"
          />
        </label>
        {inPast ? <p className="text-xs text-red-600">Pick a time in the future.</p> : null}
      </div>
    </AppFormDialog>
  );
}

export function CancelEventDialog({ item, onClose, onDone }: DialogBase) {
  const cancel = useCancelClubNewsEvent();
  const [reason, setReason] = useState("");
  const [forId, setForId] = useState<string | null>(null);
  if (item && item.id !== forId) {
    setForId(item.id);
    setReason("");
  }
  const going = item?.rsvp?.going_count ?? 0;

  const submit = async () => {
    if (!item) return;
    try {
      const result = await cancel.mutateAsync({ id: item.id, reason: reason.trim() || null });
      toast.success(going ? `Event cancelled — ${going} going notified` : "Event cancelled");
      onDone?.(result);
      onClose();
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't cancel the event"));
    }
  };

  return (
    <AppFormDialog
      tone="danger"
      size="sm"
      open={Boolean(item)}
      onOpenChange={(open) => !open && onClose()}
      title="Cancel this event?"
      icon={<CalendarX2 className="h-4 w-4" aria-hidden />}
      onSubmit={() => void submit()}
      isSubmitting={cancel.isPending}
      submitLabel={cancel.isPending ? "Cancelling…" : "Cancel event"}
    >
      <TextareaField
        label="Reason (optional, shown to golfers)"
        rows={3}
        value={reason}
        onChange={(e) => setReason(e.target.value.slice(0, 300))}
        placeholder="e.g. Heavy rain forecast — we'll reschedule soon."
        helperText={`${reason.length}/300`}
      />
    </AppFormDialog>
  );
}

export function AttendeesDialog({ item, onClose }: { item: ClubNews | null; onClose: () => void }) {
  const attendees = useClubNewsAttendees(item?.id);
  const [downloading, setDownloading] = useState(false);
  const rows = attendees.data ?? [];

  const exportCsv = async () => {
    if (!item) return;
    setDownloading(true);
    try {
      const blob = await downloadClubNewsAttendeesCsv(item.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const slug = item.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "event";
      a.download = `${slug}-attendees.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't export attendees"));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <AppFormDialog
      as="sheet"
      open={Boolean(item)}
      onOpenChange={(open) => !open && onClose()}
      title="Attendees"
      description={
        item
          ? `${item.title}${item.event_start ? ` · ${formatLagos(item.event_start)}` : ""}${
              item.capacity ? ` · capacity ${item.capacity}` : ""
            }`
          : undefined
      }
      icon={<Users className="h-4 w-4" aria-hidden />}
      size="xl"
      hideFooter
      onSubmit={() => undefined}
      headerActions={
        <>
          <Button type="button" size="sm" variant="outline" onClick={() => void exportCsv()} disabled={downloading || rows.length === 0}>
          <Download /> {downloading ? "Exporting…" : "Export CSV"}
          </Button>
          <AppDialogClose
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border text-muted-foreground hover:bg-muted"
            aria-label="Close"
          >
            <X className="h-4 w-4" aria-hidden />
          </AppDialogClose>
        </>
      }
    >
      {attendees.isLoading ? (
        <p className="py-6 text-sm text-muted-foreground">Loading…</p>
      ) : attendees.isError ? (
        <p className="py-6 text-sm text-red-600">{getErrorMessage(attendees.error, "Couldn't load attendees")}</p>
      ) : rows.length === 0 ? (
        <p className="py-6 text-sm text-muted-foreground">Nobody has RSVP&apos;d yet.</p>
      ) : (
        <div className="overflow-x-auto pb-4">
          <p className="mb-2 text-xs font-semibold text-muted-foreground">{rows.length} going</p>
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-muted-foreground">
              <tr className="border-b border-border">
                <th className="py-2 pr-3 font-semibold">Name</th>
                <th className="py-2 pr-3 font-semibold">Email</th>
                <th className="py-2 pr-3 font-semibold">Phone</th>
                <th className="py-2 font-semibold">RSVP&apos;d</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((r) => (
                <tr key={r.account_id}>
                  <td className="py-2 pr-3 font-medium text-foreground">
                    <AccountLink accountId={r.account_id}>{[r.first_name, r.last_name].filter(Boolean).join(" ") || "—"}</AccountLink>
                  </td>
                  <td className="py-2 pr-3 text-muted-foreground">{r.email || "—"}</td>
                  <td className="py-2 pr-3 text-muted-foreground">{r.phone || "—"}</td>
                  <td className="py-2 text-muted-foreground">{formatLagos(r.rsvp_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </AppFormDialog>
  );
}
