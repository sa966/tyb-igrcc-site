"use client";

import { ConfirmShell } from "@/components/ui/app-dialog";
import { useState } from "react";
import { UserX } from "lucide-react";
import { toast } from "sonner";

import { Panel } from "@/components/ops/panel";
import { OpsButton } from "@/components/ops/controls";
import { getErrorMessage } from "@/lib/errors";
import { useAccountDeletionStatus, useCancelAccountDeletion } from "@/hooks/api/use-account-deletion";
import { FollowUpList } from "../../account-deletions/FollowUpList";
import { useCanManage } from "@/hooks/use-access";

function formatDate(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString("en-GB", { dateStyle: "medium" });
}

/**
 * Shown only while the account is being deleted (or once anonymised). During
 * the 30-day window staff can restore it with "Cancel deletion".
 */
export function DeletionPanel({ accountId, accountLabel }: { accountId: string; accountLabel: string }) {
  const canManage = useCanManage(["account_deletions", "accounts"]);
  const query = useAccountDeletionStatus(accountId);
  const cancel = useCancelAccountDeletion();
  const [open, setOpen] = useState(false);
  // Kept after the undo (the status refetch says "not pending" and would
  // otherwise hide the panel) so staff see what still needs doing.
  const [followUp, setFollowUp] = useState<string[] | null>(null);
  const status = query.data;
  if (followUp && status && !status.pending) {
    return (
      <Panel title="Account deletion cancelled">
        <div className="flex flex-col gap-2 p-3 text-sm">
          <p className="text-foreground">
            {accountLabel} is active again.
            {followUp.length ? " Restoring didn't undo everything:" : " Nothing else needs doing."}
          </p>
          <FollowUpList items={followUp} />
        </div>
      </Panel>
    );
  }
  if (!status || (!status.pending && !status.anonymized_at)) return null;

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      const result = await cancel.mutateAsync(accountId);
      setFollowUp(result.follow_up);
      toast.success(`${accountLabel} is active again`);
      setOpen(false);
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't cancel the deletion"));
    }
  };

  return (
    <Panel
      title="Account deletion"
      actions={
        status.pending && canManage ? (
          <OpsButton size="sm" variant="outline" onClick={() => setOpen(true)}>
            Cancel deletion
          </OpsButton>
        ) : null
      }
    >
      <div className="flex items-start gap-3 p-3 text-sm">
        <UserX className="mt-0.5 h-4 w-4 shrink-0 text-red-700" aria-hidden />
        {status.anonymized_at ? (
          <p className="text-foreground">
            This account was deleted and its personal data anonymised on {formatDate(status.anonymized_at)}. Payment,
            booking and score records are kept.
          </p>
        ) : (
          <p className="text-foreground">
            Deletion requested {formatDate(status.deletion_requested_at)}
            {status.request?.source === "web_form" ? " (website form)" : " (in the app)"}. The account is deactivated and
            signed out; personal data will be anonymised after <strong>{formatDate(status.anonymise_after)}</strong>.
            {status.request?.reason ? ` Reason: “${status.request.reason}”` : ""}
          </p>
        )}
      </div>
      <ConfirmShell
        open={open}
        onOpenChange={setOpen}
        title="Restore this account?"
        confirmLabel="Restore"
        busy={cancel.isPending}
        onConfirm={() => void submit({ preventDefault() {} } as React.FormEvent<HTMLFormElement>)}
      />
    </Panel>
  );
}
