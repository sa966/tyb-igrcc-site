"use client";

import { useState } from "react";
import { toast } from "sonner";
import type { MembershipPlan } from "@/api/schemas/membership.schema";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import { AppDialogActionButton } from "@/components/ui/app-dialog";
import { useUpdateMembershipPlanFees } from "@/hooks/api/use-memberships";

/** Edits one plan's two fees: the one-time joining fee and the yearly subscription. */
export function PlanFeesEditor({ plan }: { plan: MembershipPlan }) {
  const update = useUpdateMembershipPlanFees();
  const { confirm, dialogProps } = useConfirm();
  const [joining, setJoining] = useState(String(plan.basePrice ?? 0));
  const [annual, setAnnual] = useState(plan.recurringFee != null ? String(plan.recurringFee) : "");

  const save = () => {
    const basePrice = Number(joining);
    const recurringFee = annual.trim() === "" ? null : Number(annual);
    if (
      !Number.isFinite(basePrice) || basePrice < 0 ||
      (recurringFee !== null && (!Number.isFinite(recurringFee) || recurringFee < 0))
    ) {
      toast.error("Enter amounts of zero or more");
      return;
    }
    update.mutate(
      { planId: plan.id, data: { basePrice, recurringFee } },
      {
        onSuccess: () => toast.success(recurringFee === null ? "Annual subscription removed" : "Fees updated"),
        onError: () => toast.error("Unable to update the fees"),
      },
    );
  };

  const removeAnnual = () => {
    confirm({
      title: "Remove annual subscription?",
      description: `Members on ${plan.planName} will lose the yearly subscription payment option until a new fee is set.`,
      confirmLabel: "Remove subscription",
      onConfirm: async () => {
        await update.mutateAsync({ planId: plan.id, data: { recurringFee: null } });
        setAnnual("");
        toast.success("Annual subscription removed");
      },
    });
  };

  const input = "h-10 w-full rounded-md border border-input bg-background px-3 text-sm";
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-xs font-semibold text-muted-foreground">
          One-time membership fee (₦)
          <input type="number" step="any" min={0} className={input} value={joining} onChange={(e) => setJoining(e.target.value)} />
          <span className="font-normal">Charged once, when someone first joins.</span>
        </label>
        <label className="flex flex-col gap-1 text-xs font-semibold text-muted-foreground">
          Annual subscription (₦)
          <input type="number" step="any" min={0} className={input} value={annual} onChange={(e) => setAnnual(e.target.value)} />
          <span className="font-normal">Charged every year after joining. Leave empty for no annual subscription.</span>
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <AppDialogActionButton variant="primary" loading={update.isPending} onClick={save}>
          Save fees
        </AppDialogActionButton>
        {plan.recurringFee != null ? (
          <AppDialogActionButton
            variant="secondary"
            className="border border-red-200 bg-red-100 text-red-700"
            disabled={update.isPending}
            onClick={removeAnnual}
          >
            Remove annual subscription
          </AppDialogActionButton>
        ) : null}
      </div>
      <ConfirmDialog {...dialogProps} />
    </div>
  );
}
