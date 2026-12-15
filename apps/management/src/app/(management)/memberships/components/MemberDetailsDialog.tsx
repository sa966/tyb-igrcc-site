"use client";

import { useMemo } from "react";
import { toast } from "sonner";
import { AppDetailDialog, AppDialogActionButton } from "@/components/ui/app-dialog";
import type { MembershipAccount, MembershipPlan } from "@/api/schemas/membership.schema";
import type { MemberDetailSection } from "../types";
import { getMemberFullName, formatDate, formatCurrency } from "../utils";
import { InfoGrid } from "./InfoGrid";
import { StatusBadge } from "./StatusBadge";
import { useCanManage } from "@/hooks/use-access";

type MemberDetailsDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  memberDetail: MembershipAccount | null;
  plans: MembershipPlan[];
  plansLoading: boolean;
  onUpdateClick: () => void;
  onPaySubscription?: () => void;
  onCancelClick: () => void;
  onDeleteHistoryClick: () => void;
  onDeleteMemberClick: () => void;
  updateLoading: boolean;
  cancelLoading: boolean;
  deleteHistoryLoading: boolean;
  deleteMemberLoading: boolean;
};

export function MemberDetailsDialog({
  open,
  onOpenChange,
  memberDetail,
  plans,
  plansLoading,
  onUpdateClick,
  onPaySubscription,
  onCancelClick,
  onDeleteHistoryClick,
  onDeleteMemberClick,
  updateLoading,
  cancelLoading,
  deleteHistoryLoading,
  deleteMemberLoading,
}: MemberDetailsDialogProps) {
  const canManage = useCanManage("memberships");
  const sections = useMemo<MemberDetailSection[]>(() => {
    if (!memberDetail) return [];
    
    const fullName = getMemberFullName(memberDetail);
    
    return [
      {
        title: "Membership summary",
        content: (
          <InfoGrid
            rows={[
              { label: "Membership #", value: memberDetail.membershipNumber ?? "—" },
              { label: "Member", value: fullName },
              { label: "Email", value: memberDetail.email ?? "—" },
              { label: "Plan", value: memberDetail.planName ?? "—" },
              {
                label: "Membership type",
                value: memberDetail.membershipType?.toUpperCase() ?? "—",
              },
              {
                label: "Gender",
                value: memberDetail.gender ? memberDetail.gender.toUpperCase() : "—",
              },
              {
                label: "Date of birth",
                value: formatDate(memberDetail.dateOfBirth, "PPP"),
              },
              {
                label: "Status",
                value: <StatusBadge status={memberDetail.displayStatus ?? memberDetail.status ?? "pending"} />,
              },
              {
                label: "Auto renewal",
                value: memberDetail.autoRenewal ? "Enabled" : "Disabled",
              },
            ]}
          />
        ),
        accent: true,
      },
      {
        title: "Timeline",
        content: (
          <InfoGrid
            rows={[
              { label: "Start date", value: formatDate(memberDetail.startDate) },
              { label: "End date", value: formatDate(memberDetail.endDate) },
              {
                label: "Created",
                value: formatDate(memberDetail.createdAt, "PPP p"),
              },
              {
                label: "Updated",
                value: formatDate(memberDetail.updatedAt, "PPP p"),
              },
              {
                label: "Renewal date",
                value: formatDate(memberDetail.renewalDate),
              },
              {
                label: "Joined",
                value: formatDate(memberDetail.joinedDate, "PPP p"),
              },
            ]}
          />
        ),
      },
      {
        title: "Billing",
        content: (
          <InfoGrid
            rows={[
              { label: "Base price", value: formatCurrency(memberDetail.basePrice ?? 0) },
              {
                label: "Final price",
                value: formatCurrency(memberDetail.finalPrice ?? memberDetail.basePrice ?? 0),
              },
              {
                label: "Discount",
                value:
                  typeof memberDetail.discountPercentage === "number"
                    ? `${memberDetail.discountPercentage}%`
                    : "—",
              },
            ]}
          />
        ),
      },
      ...(memberDetail.membershipStatus && Object.keys(memberDetail.membershipStatus).length > 0
        ? [
            {
              title: "Membership History",
              content: (
                <div className="space-y-2">
                  <div className="grid grid-cols-2 gap-2 text-sm">
                    {Object.entries(memberDetail.membershipStatus)
                      .sort(([a], [b]) => Number(b) - Number(a))
                      .map(([year, status]) => (
                        <div
                          key={year}
                          className="flex items-center justify-between rounded-[8px] border border-primary/12 bg-white/85 px-3 py-2"
                        >
                          <span className="font-medium text-foreground">{year}</span>
                          <StatusBadge status={status as string} />
                        </div>
                      ))}
                  </div>
                </div>
              ),
            },
          ]
        : []),
    ];
  }, [memberDetail]);

  const actions = memberDetail && canManage ? (
    <div className="flex flex-wrap gap-2">
      {onPaySubscription ? (
        <AppDialogActionButton variant="primary" onClick={onPaySubscription}>
          Pay subscription
        </AppDialogActionButton>
      ) : null}
      <AppDialogActionButton
        variant="secondary"
        loading={updateLoading || plansLoading}
        disabled={plansLoading || plans.length === 0}
        onClick={() => {
          if (plansLoading) {
            toast.error("Membership plans are still loading");
            return;
          }
          if (plans.length === 0) {
            toast.error("No membership plans. Create one first.");
            return;
          }
          onUpdateClick();
        }}
      >
        Edit membership
      </AppDialogActionButton>
      <AppDialogActionButton
        variant="secondary"
        loading={cancelLoading}
        onClick={onCancelClick}
      >
        Cancel membership
      </AppDialogActionButton>
        <AppDialogActionButton
          variant="secondary"
          className="border border-[#f59e0b]/40 bg-[#fef3c7] text-[#92400e]"
          loading={deleteHistoryLoading}
          onClick={onDeleteHistoryClick}
        >
          Delete history
        </AppDialogActionButton>
      <AppDialogActionButton
        variant="secondary"
        className="border border-[#f87171]/40 bg-red-100 text-[#991b1b]"
        loading={deleteMemberLoading}
        onClick={onDeleteMemberClick}
      >
        Delete member
      </AppDialogActionButton>
    </div>
  ) : undefined;

  return (
    <AppDetailDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Member details"
      sections={sections}
      size="lg"
      actions={actions}
    />
  );
}
