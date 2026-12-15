"use client";

import { useState, type ReactNode } from "react";
import {
  CalendarClock,
  CalendarX2,
  CheckCircle2,
  EyeOff,
  Send,
  Trash2,
  Undo2,
  Users,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";

import type { ClubNews } from "@/api/agents/club-news";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import {
  useApproveClubNews,
  useDeleteClubNews,
  useUnpublishClubNews,
  useUnscheduleClubNews,
} from "@/hooks/api/use-club-news";
import { getErrorMessage } from "@/lib/errors";

import { AttendeesDialog, CancelEventDialog, PublishDialog, ScheduleDialog } from "./news-dialogs";
import { displayStatusOf, formatLagos, postTypeOf } from "./news-utils";
import { useCanManage } from "@/hooks/use-access";

export type NewsAction = {
  key: string;
  label: string;
  icon: ReactNode;
  run: () => void;
  /** Primary actions are shown as buttons; the rest go in the overflow menu. */
  primary?: boolean;
  danger?: boolean;
};

/**
 * Status/role-aware actions for a post, plus the dialogs they open. Mirrors
 * the API's rules (it enforces them regardless): staff draft, schedule (which
 * needs approval) and delete unpublished posts; only admins publish now,
 * approve, unpublish and set urgent.
 */
export function useNewsActions({
  isAdmin,
  onDeleted,
}: {
  isAdmin: boolean;
  onDeleted?: (item: ClubNews) => void;
}) {
  const approve = useApproveClubNews();
  const unschedule = useUnscheduleClubNews();
  const unpublish = useUnpublishClubNews();
  const remove = useDeleteClubNews();
  const { confirm, dialogProps } = useConfirm();
  const canManage = useCanManage("club_news");

  const [publishing, setPublishing] = useState<ClubNews | null>(null);
  const [scheduling, setScheduling] = useState<ClubNews | null>(null);
  const [cancelling, setCancelling] = useState<ClubNews | null>(null);
  const [attendeesOf, setAttendeesOf] = useState<ClubNews | null>(null);

  const run = async (fn: () => Promise<unknown>, success: string, failure: string) => {
    try {
      await fn();
      toast.success(success);
    } catch (error) {
      toast.error(getErrorMessage(error, failure));
    }
  };

  const actionsFor = (item: ClubNews): NewsAction[] => {
    const status = displayStatusOf(item);
    const isEvent = postTypeOf(item) === "event";
    const live = status === "published" || status === "expired";
    const actions: NewsAction[] = [];

    if (status === "pending_approval" && isAdmin) {
      actions.push({
        key: "approve",
        label: "Approve",
        icon: <CheckCircle2 />,
        primary: true,
        run: () =>
          void run(
            () => approve.mutateAsync(item.id),
            `Approved — publishes ${formatLagos(item.publish_at)}`,
            "Couldn't approve",
          ),
      });
      actions.push({
        key: "reject",
        label: "Reject (back to draft)",
        icon: <XCircle />,
        danger: true,
        run: () =>
          confirm({
            title: "Reject this post?",
            confirmLabel: "Reject",
            onConfirm: async () => {
              await unschedule.mutateAsync(item.id);
              toast.success("Sent back to draft");
            },
          }),
      });
    }
    if (!live && isAdmin) {
      actions.push({
        key: "publish",
        label: "Publish now",
        icon: <Send />,
        primary: status === "draft",
        run: () => setPublishing(item),
      });
    }
    if (status === "draft") {
      actions.push({
        key: "schedule",
        label: isAdmin ? "Schedule…" : "Submit for approval…",
        icon: <CalendarClock />,
        primary: !isAdmin,
        run: () => setScheduling(item),
      });
    }
    if (status === "scheduled" || status === "pending_approval") {
      actions.push({
        key: "reschedule",
        label: isAdmin ? "Change time…" : "Change time (needs approval)…",
        icon: <CalendarClock />,
        run: () => setScheduling(item),
      });
      if (!(status === "pending_approval" && isAdmin)) {
        actions.push({
          key: "unschedule",
          label: "Move back to draft",
          icon: <Undo2 />,
          run: () => void run(() => unschedule.mutateAsync(item.id), "Moved back to draft", "Couldn't unschedule"),
        });
      }
    }
    if (isEvent) {
      actions.push({
        key: "attendees",
        label: `Attendees${item.rsvp ? ` (${item.rsvp.going_count})` : ""}`,
        icon: <Users />,
        primary: live,
        run: () => setAttendeesOf(item),
      });
      if (live && !item.event_cancelled_at) {
        actions.push({
          key: "cancel-event",
          label: "Cancel event…",
          icon: <CalendarX2 />,
          danger: true,
          run: () => setCancelling(item),
        });
      }
    }
    if (live && isAdmin) {
      actions.push({
        key: "unpublish",
        label: "Unpublish",
        icon: <EyeOff />,
        danger: true,
        run: () =>
          confirm({
            title: "Unpublish this post?",
            confirmLabel: "Unpublish",
            onConfirm: async () => {
              await unpublish.mutateAsync(item.id);
              toast.success("Unpublished");
            },
          }),
      });
    }
    if (!live || isAdmin) {
      actions.push({
        key: "delete",
        label: "Delete",
        icon: <Trash2 />,
        danger: true,
        run: () =>
          confirm({
            title: "Delete this post?",
            description: live
              ? "It disappears from the feed. Notifications already sent stay in golfers' inboxes."
              : "This can't be undone.",
            confirmLabel: "Delete",
            onConfirm: async () => {
              await remove.mutateAsync(item.id);
              onDeleted?.(item);
              toast.success("Post deleted");
            },
          }),
      });
    }
    // View-only roles keep the read-only "attendees" list.
    return canManage ? actions : actions.filter((a) => a.key === "attendees");
  };

  const dialogs = (
    <>
      <PublishDialog item={publishing} onClose={() => setPublishing(null)} />
      <ScheduleDialog item={scheduling} isAdmin={isAdmin} onClose={() => setScheduling(null)} />
      <CancelEventDialog item={cancelling} onClose={() => setCancelling(null)} />
      <AttendeesDialog item={attendeesOf} onClose={() => setAttendeesOf(null)} />
      <ConfirmDialog {...dialogProps} />
    </>
  );

  return { actionsFor, dialogs };
}
