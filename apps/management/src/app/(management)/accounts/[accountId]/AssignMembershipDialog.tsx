"use client";

import { useMemo, useState } from "react";
import { BadgeCheck } from "lucide-react";
import { toast } from "sonner";

import { OpsButton, OpsFormDialog, OpsSelectContent, OpsSelectTrigger } from "@/components/ops/controls";
import { Label } from "@/components/ui/label";
import { Select, SelectItem, SelectValue } from "@/components/ui/select";
import { getErrorMessage } from "@/lib/errors";
import { useMembershipPlans, useUpdateMembershipAccount } from "@/hooks/api/use-memberships";
import { useCanManage } from "@/hooks/use-access";

/**
 * Mirrors the lifecycle values the rest of the app treats `account_memberships.status`
 * as holding (the Memberships page's status filter, and the member-pricing check in
 * tee_time/repository.py which requires exactly "active"). This is deliberately a
 * different, smaller set than the "paid/new/outstanding" per-year payment labels used
 * on the Memberships page's own update-membership form -- those drive history display
 * for past years, not whether this account currently gets member pricing.
 */
const STATUS_OPTIONS = [
  { value: "active", label: "Active" },
  { value: "pending", label: "Pending" },
  { value: "cancelled", label: "Cancelled" },
] as const;

type AssignMembershipDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  accountId: string;
  accountLabel: string;
  currentPlanId?: string | null;
  onAssigned: () => void;
};

/**
 * Converts an account to a member by assigning it a membership plan (or
 * changes the plan on an existing membership). The backend endpoint resolves
 * its id param as a membership_id first, then falls back to account_id -- so
 * this same call creates a brand new membership record when the account has
 * none, and otherwise updates the current one.
 */
export function AssignMembershipDialog({
  open,
  onOpenChange,
  accountId,
  accountLabel,
  currentPlanId,
  onAssigned,
}: AssignMembershipDialogProps) {
  const [planId, setPlanId] = useState<string>(currentPlanId ?? "");
  const [status, setStatus] = useState<string>("active");

  const plansQuery = useMembershipPlans({ isActive: true }, { enabled: open });
  const plans = useMemo(() => plansQuery.data?.items ?? [], [plansQuery.data?.items]);

  const assignMutation = useUpdateMembershipAccount();

  const handleOpenChange = (next: boolean) => {
    if (!next) {
      setPlanId(currentPlanId ?? "");
      setStatus("active");
    }
    onOpenChange(next);
  };

  const handleSubmit = async () => {
    if (!planId) return;

    try {
      await assignMutation.mutateAsync({
        id: accountId,
        data: { membership_plan_id: planId, status: status as (typeof STATUS_OPTIONS)[number]["value"] },
      });
      handleOpenChange(false);
      toast.success(`Membership plan linked to ${accountLabel}`);
      onAssigned();
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not link the membership plan"));
    }
  };

  return (
    <OpsFormDialog
      open={open}
      onOpenChange={handleOpenChange}
      title="Link to a membership plan"
      onSubmit={(event) => {
        event.preventDefault();
        void handleSubmit();
      }}
      isSubmitting={assignMutation.isPending}
      submitLabel={assignMutation.isPending ? "Linking…" : "Link plan"}
    >
      <div className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="assign-membership-plan">
            Membership plan<span className="ml-1 text-red-500">*</span>
          </Label>
          <Select value={planId} onValueChange={setPlanId}>
            <OpsSelectTrigger id="assign-membership-plan" className="h-9 text-sm">
              <SelectValue placeholder={plansQuery.isLoading ? "Loading plans…" : "Select a plan"} />
            </OpsSelectTrigger>
            <OpsSelectContent>
              {plans.map((plan) => (
                <SelectItem key={plan.id} value={plan.id}>
                  {plan.planName}
                </SelectItem>
              ))}
            </OpsSelectContent>
          </Select>
          {!plansQuery.isLoading && plans.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No plans yet. Add one under Memberships.
            </p>
          ) : null}
        </div>

        <div className="space-y-2">
          <Label htmlFor="assign-membership-status">Status</Label>
          <Select value={status} onValueChange={setStatus}>
            <OpsSelectTrigger id="assign-membership-status" className="h-9 text-sm">
              <SelectValue />
            </OpsSelectTrigger>
            <OpsSelectContent>
              {STATUS_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </OpsSelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            Covers the current calendar year. &quot;Active&quot; is what gets this account
            the member tee-time rate immediately; change it later from the Memberships
            page.
          </p>
        </div>
      </div>
    </OpsFormDialog>
  );
}

/** Button that opens {@link AssignMembershipDialog}. Rendered on the account detail page. */
export function AssignMembershipButton({
  accountId,
  accountLabel,
  currentPlanId,
  onAssigned,
  label = "Link membership plan",
}: Omit<AssignMembershipDialogProps, "open" | "onOpenChange"> & { label?: string }) {
  const [open, setOpen] = useState(false);
  const canManage = useCanManage(["memberships", "accounts"]);
  if (!canManage) return null;

  return (
    <>
      <OpsButton
        variant="outline"
        size="sm"
        className="gap-1.5"
        onClick={() => setOpen(true)}
      >
        <BadgeCheck className="size-3.5" />
        {label}
      </OpsButton>

      <AssignMembershipDialog
        open={open}
        onOpenChange={setOpen}
        accountId={accountId}
        accountLabel={accountLabel}
        currentPlanId={currentPlanId}
        onAssigned={onAssigned}
      />
    </>
  );
}
