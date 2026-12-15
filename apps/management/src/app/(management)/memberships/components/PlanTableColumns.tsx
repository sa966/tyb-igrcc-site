"use client";

import { useMemo } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { AppDialogActionButton } from "@/components/ui/app-dialog";
import type { MembershipPlan } from "@/api/schemas/membership.schema";
import type { DialogMode } from "../types";
import { formatDate, formatCurrency } from "../utils";
import { StatusBadge } from "./StatusBadge";

type PlanTableColumnsProps = {
  onPlanSelect: (plan: MembershipPlan) => void;
  onDialogModeChange: (mode: DialogMode) => void;
};

export function usePlanTableColumns({
  onPlanSelect,
  onDialogModeChange,
}: PlanTableColumnsProps): ColumnDef<MembershipPlan>[] {
  return useMemo<ColumnDef<MembershipPlan>[]>(() => {
    return [
      {
        accessorKey: "planName",
        header: "Plan name",
        cell: ({ row }) => (
          <span className="text-sm font-semibold text-foreground">
            {row.original.planName ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "membershipType",
        header: "Type",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.membershipType?.toUpperCase() ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "durationMonths",
        header: "Duration",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.durationMonths
              ? `${row.original.durationMonths} months`
              : "—"}
          </span>
        ),
      },
      {
        accessorKey: "finalPrice",
        header: "One-time fee",
        cell: ({ row }) => (
          <span className="text-sm font-semibold text-foreground">
            {formatCurrency(row.original.finalPrice ?? row.original.basePrice)}
          </span>
        ),
      },
      {
        accessorKey: "recurringFee",
        header: "Annual subscription",
        cell: ({ row }) => (
          <span className="text-sm font-semibold text-foreground">
            {row.original.recurringFee != null ? formatCurrency(row.original.recurringFee) : "—"}
          </span>
        ),
      },
      {
        accessorKey: "discountPercentage",
        header: "Discount",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {typeof row.original.discountPercentage === "number"
              ? `${row.original.discountPercentage}%`
              : "—"}
          </span>
        ),
      },
      {
        accessorKey: "isActive",
        header: "Status",
        cell: ({ row }) => (
          <StatusBadge status={row.original.isActive ? "active" : "inactive"} />
        ),
      },
      {
        id: "created",
        header: "Created",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {formatDate(row.original.createdAt)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        cell: ({ row }) => (
          <AppDialogActionButton
            variant="ghost"
            className="px-3 py-1 text-[11px]"
            onClick={(e) => {
              e.stopPropagation();
              onPlanSelect(row.original);
              onDialogModeChange("plan-detail");
            }}
          >
            View
          </AppDialogActionButton>
        ),
      },
    ];
  }, [onPlanSelect, onDialogModeChange]);
}
