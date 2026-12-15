"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { AppDialogActionButton } from "@/components/ui/app-dialog";
import { useRenewalSettings, useUpdateRenewalSettings } from "@/hooks/api/use-memberships";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/** The server's own wording of the date, so the preview matches what members see. */
function longDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return y && m && d ? `${d} ${MONTHS[m - 1]} ${y}` : iso;
}

function fill(template: string, deadline: string, daysLeft: number): string {
  const year = deadline ? Number(deadline.slice(0, 4)) : "";
  return template
    .replaceAll("{year}", String(year))
    .replaceAll("{deadline}", longDate(deadline))
    .replaceAll("{days_left}", String(daysLeft));
}

/**
 * The annual-subscription deadline: until this date last year's members keep
 * member tee-time prices; after it they pay the non-member rate until they pay.
 * Also sets how often reminders go out and what the membership screen says.
 */
export function RenewalSettingsCard({ canManage }: { canManage: boolean }) {
  const query = useRenewalSettings();
  const save = useUpdateRenewalSettings();
  const [paymentsOn, setPaymentsOn] = useState(true);
  const [deadline, setDeadline] = useState("");
  const [interval, setIntervalDays] = useState("7");
  const [reminders, setReminders] = useState(true);
  const [message, setMessage] = useState("");
  const [after, setAfter] = useState("");

  useEffect(() => {
    const s = query.data;
    if (!s) return;
    setPaymentsOn(s.paymentsEnabled);
    setDeadline(s.deadline);
    setIntervalDays(String(s.reminderIntervalDays));
    setReminders(s.remindersEnabled);
    setMessage(s.message);
    setAfter(s.messageAfterDeadline);
  }, [query.data]);

  const today = new Date();
  const daysLeft = deadline ? Math.max(Math.ceil((new Date(`${deadline}T23:59:59`).getTime() - today.getTime()) / 86_400_000), 0) : 0;
  const passed = Boolean(deadline) && new Date(`${deadline}T23:59:59`).getTime() < today.getTime();

  const onSave = () => {
    const days = Number(interval);
    if (!deadline) return toast.error("Choose a deadline date");
    if (!Number.isInteger(days) || days < 1 || days > 60) return toast.error("Reminders go out every 1 to 60 days");
    save.mutate(
      { paymentsEnabled: paymentsOn, deadline, reminderIntervalDays: days, remindersEnabled: reminders, message, messageAfterDeadline: after },
      {
        onSuccess: () => toast.success("Renewal settings saved"),
        onError: () => toast.error("Couldn't save the renewal settings"),
      },
    );
  };

  const input = "h-10 w-full rounded-md border border-input bg-background px-3 text-sm";
  const area = "min-h-[72px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm";
  return (
    <section className="space-y-4 rounded-xl border border-border bg-card p-4">
      <div>
        <h2 className="text-sm font-semibold text-foreground">Annual subscription deadline</h2>
        <p className="text-xs text-muted-foreground">
          Until this date, members from last year who haven&apos;t paid yet keep member tee-time prices. After it they pay the
          non-member rate until they pay. Reminders go out until the deadline.
        </p>
      </div>
      <label className="flex items-start gap-2 rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground">
        <input type="checkbox" className="mt-1" checked={paymentsOn} disabled={!canManage} onChange={(e) => setPaymentsOn(e.target.checked)} />
        <span>
          <span className="font-semibold">Accept annual subscription payments</span>
          <span className="block text-xs text-muted-foreground">
            Off: members don&apos;t see the pay card, yearly payments are refused and reminders stop. Members who already paid keep their
            membership. Yearly payments also need the &quot;Annual Subscription&quot; split rules to be set up.
          </span>
        </span>
      </label>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-xs font-semibold text-muted-foreground">
          Deadline
          <input type="date" className={input} value={deadline} disabled={!canManage} onChange={(e) => setDeadline(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-muted-foreground">
          Remind every (days)
          <input type="number" min={1} max={60} className={input} value={interval} disabled={!canManage} onChange={(e) => setIntervalDays(e.target.value)} />
        </label>
        <label className="flex items-center gap-2 self-end pb-2 text-sm text-foreground">
          <input type="checkbox" checked={reminders} disabled={!canManage} onChange={(e) => setReminders(e.target.checked)} />
          Send reminders
        </label>
      </div>
      <label className="flex flex-col gap-1 text-xs font-semibold text-muted-foreground">
        Message before the deadline
        <textarea className={area} maxLength={300} value={message} disabled={!canManage} onChange={(e) => setMessage(e.target.value)} />
        <span className="font-normal">Use {"{year}"}, {"{deadline}"} and {"{days_left}"}. This is also the reminder text.</span>
      </label>
      <label className="flex flex-col gap-1 text-xs font-semibold text-muted-foreground">
        Message after the deadline
        <textarea className={area} maxLength={300} value={after} disabled={!canManage} onChange={(e) => setAfter(e.target.value)} />
      </label>
      <div className="rounded-md bg-muted px-3 py-2 text-sm text-foreground">
        <span className="text-xs font-semibold text-muted-foreground">What members see now: </span>
        {fill(passed ? after : message, deadline, daysLeft)}
      </div>
      {canManage ? (
        <AppDialogActionButton variant="primary" loading={save.isPending} onClick={onSave}>
          Save deadline
        </AppDialogActionButton>
      ) : null}
    </section>
  );
}
