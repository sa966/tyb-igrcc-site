"use client";

import { AccountLink } from "@/components/ops/account-link";

import { useState, useMemo } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { Ban, Clock, Eye, MoreVertical, Pencil, Trash2 } from "lucide-react";
import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownItem,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
import type { MembershipAccount } from "@/api/schemas/membership.schema";
import type { DialogMode } from "../types";
import { getMemberNameParts } from "../utils";
import { StatusBadge } from "./StatusBadge";

type MemberActionsCellProps = {
  account: MembershipAccount;
  onMemberSelect: (account: MembershipAccount) => void;
  onDialogModeChange: (mode: DialogMode) => void;
  onUpdateClick: (account: MembershipAccount) => void;
  onCancelClick: (account: MembershipAccount) => void;
  onDeleteHistoryClick: (account: MembershipAccount) => void;
  onDeleteMemberClick: (account: MembershipAccount) => void;
  plansLoading: boolean;
  plansCount: number;
};

function MemberActionsCell({
  account,
  onMemberSelect,
  onDialogModeChange,
  onUpdateClick,
  onCancelClick,
  onDeleteHistoryClick,
  onDeleteMemberClick,
  plansLoading,
  plansCount,
}: MemberActionsCellProps) {
  const [isOpen, setIsOpen] = useState(false);
  const hasHistory = account.membershipStatus && Object.keys(account.membershipStatus).length > 0;

  return (
    <AppDropdown open={isOpen} onOpenChange={setIsOpen}>
      <AppDropdownTrigger asChild>
        <button
          type="button"
          className="flex items-center justify-center rounded-md p-1.5 hover:bg-muted transition-colors"
          onClick={(e) => {
            e.stopPropagation();
            setIsOpen(!isOpen);
          }}
        >
          <MoreVertical className="h-4 w-4 text-muted-foreground" />
        </button>
      </AppDropdownTrigger>
      <AppDropdownContent className="w-56 p-2">
        <AppDropdownItem
          onClick={(e) => {
            e.stopPropagation();
            onMemberSelect(account);
            onDialogModeChange("member-detail");
            setIsOpen(false);
          }}
          className="rounded-lg px-3 py-2"
        >
          <div className="flex items-center gap-2">
            <Eye className="h-3.5 w-3.5 text-muted-foreground" />
            <span>View details</span>
          </div>
        </AppDropdownItem>
        <AppDropdownItem
          onClick={(e) => {
            e.stopPropagation();
            if (plansLoading) {
              return;
            }
            if (plansCount === 0) {
              return;
            }
            onUpdateClick(account);
            setIsOpen(false);
          }}
          disabled={plansLoading || plansCount === 0}
          className="rounded-lg px-3 py-2"
        >
          <div className="flex items-center gap-2">
            <Pencil className="h-3.5 w-3.5 text-muted-foreground" />
            <span>Update member</span>
          </div>
        </AppDropdownItem>
        <AppDropdownItem
          onClick={(e) => {
            e.stopPropagation();
            onCancelClick(account);
            setIsOpen(false);
          }}
          className="rounded-lg px-3 py-2"
        >
          <div className="flex items-center gap-2">
            <Ban className="h-3.5 w-3.5 text-amber-700" />
            <span>Cancel membership</span>
          </div>
        </AppDropdownItem>
        {hasHistory && (
          <AppDropdownItem
            onClick={(e) => {
              e.stopPropagation();
              onDeleteHistoryClick(account);
              setIsOpen(false);
            }}
            className="rounded-lg px-3 py-2 text-amber-700 focus:text-amber-700"
          >
            <div className="flex items-center gap-2">
              <Clock className="h-3.5 w-3.5" />
              <span>Delete history</span>
            </div>
          </AppDropdownItem>
        )}
        <AppDropdownItem
          onClick={(e) => {
            e.stopPropagation();
            onDeleteMemberClick(account);
            setIsOpen(false);
          }}
          className="rounded-lg px-3 py-2 text-red-600 focus:text-red-600"
        >
          <div className="flex items-center gap-2">
            <Trash2 className="h-3.5 w-3.5" />
            <span>Delete member</span>
          </div>
        </AppDropdownItem>
      </AppDropdownContent>
    </AppDropdown>
  );
}

type MemberTableColumnsProps = {
  onMemberSelect: (account: MembershipAccount) => void;
  onDialogModeChange: (mode: DialogMode) => void;
  onUpdateClick: (account: MembershipAccount) => void;
  onCancelClick: (account: MembershipAccount) => void;
  onDeleteHistoryClick: (account: MembershipAccount) => void;
  onDeleteMemberClick: (account: MembershipAccount) => void;
  plansLoading: boolean;
  plansCount: number;
};

export function useMemberTableColumns({
  onMemberSelect,
  onDialogModeChange,
  onUpdateClick,
  onCancelClick,
  onDeleteHistoryClick,
  onDeleteMemberClick,
  plansLoading,
  plansCount,
}: MemberTableColumnsProps): ColumnDef<MembershipAccount>[] {
  return useMemo<ColumnDef<MembershipAccount>[]>(() => {
    return [
      {
        id: "member",
        header: "Member",
        cell: ({ row }) => {
          const nameParts = getMemberNameParts(row.original);
          return (
            <div className="flex items-center">
              <AccountLink accountId={row.original.accountId} className="text-sm">
                {nameParts.title && (
                  <span className="font-bold">{nameParts.title} </span>
                )}
                {nameParts.lastName && <span>{nameParts.lastName} </span>}
                {nameParts.firstName && <span>{nameParts.firstName} </span>}
                {nameParts.middleName && <span>{nameParts.middleName}</span>}
                {!nameParts.title && !nameParts.lastName && !nameParts.firstName && !nameParts.middleName && "—"}
              </AccountLink>
            </div>
          );
        },
      },
      {
        accessorKey: "membershipNumber",
        header: "Membership number",
        cell: ({ row }) => {
          const number = row.original.membershipNumber ?? row.original.tybNumber;
          return (
            <span className="text-sm font-semibold text-foreground">
              {number ?? "—"}
            </span>
          );
        },
      },
      {
        accessorKey: "planName",
        header: "Plan",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="text-sm text-foreground">
              {row.original.planName ?? "—"}
            </span>
            <span className="text-[11px] text-muted-foreground">
              {row.original.membershipType?.toUpperCase() ?? "—"}
            </span>
          </div>
        ),
      },
      {
        accessorKey: "status",
        enableSorting: false,
        header: "Status",
        cell: ({ row }) => (
          <StatusBadge status={row.original.displayStatus ?? row.original.status ?? "pending"} />
        ),
      },
      {
        id: "year",
        header: "Year",
        cell: ({ row }) => {
          const startDate = row.original.startDate;
          const year = startDate ? new Date(startDate).getFullYear() : null;
          return (
            <span className="text-sm font-semibold text-foreground">
              {year ? year.toString() : "—"}
            </span>
          );
        },
      },
      {
        accessorKey: "autoRenewal",
        header: "Auto renew",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.autoRenewal ? "Enabled" : "Disabled"}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        cell: ({ row }) => (
          <MemberActionsCell
            account={row.original}
            onMemberSelect={onMemberSelect}
            onDialogModeChange={onDialogModeChange}
            onUpdateClick={onUpdateClick}
            onCancelClick={onCancelClick}
            onDeleteHistoryClick={onDeleteHistoryClick}
            onDeleteMemberClick={onDeleteMemberClick}
            plansLoading={plansLoading}
            plansCount={plansCount}
          />
        ),
      },
    ];
  }, [
    onMemberSelect,
    onDialogModeChange,
    onUpdateClick,
    onCancelClick,
    onDeleteHistoryClick,
    onDeleteMemberClick,
    plansLoading,
    plansCount,
  ]);
}
