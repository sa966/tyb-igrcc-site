"use client";

import { cn } from "@/lib/utils";

type StatusBadgeProps = {
  status: string;
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const statusLower = status.toLowerCase();
  // Labels like "Expired (2025)" / "Upcoming (2027)" colour by their base word.
  const baseStatus = statusLower.replace(/\s*\(\d{4}\)\s*$/, "");

  const getStatusColor = () => {
    switch (baseStatus) {
      case "active":
      case "paid":
        return "bg-[#dcfce7] text-primary border-[#86efac]/40";
      case "inactive":
      case "expired":
      case "cancelled":
      case "unpaid":
        return "bg-red-100 text-[#991b1b] border-[#fca5a5]/40";
      case "pending":
      case "new":
      case "upcoming":
        return "bg-[#fef3c7] text-[#92400e] border-[#fde68a]/40";
      default:
        return "bg-[#f3f4f6] text-[#374151] border-[#d1d5db]/40";
    }
  };

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase",
        getStatusColor()
      )}
    >
      {status}
    </span>
  );
}
