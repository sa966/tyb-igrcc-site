import React from "react";
import { format } from "date-fns";
import type { MembershipAccount } from "@/api/schemas/membership.schema";

/**
 * Get account ID from membership account
 * Handles both camelCase and snake_case properties
 */
export const getAccountId = (account: MembershipAccount | null): string | undefined => {
  if (!account) return undefined;
  return account.accountId ?? account.id;
};

/**
 * Get member name parts for display
 */
export const getMemberNameParts = (member: MembershipAccount) => {
  return {
    title: member.title ?? "",
    firstName: member.firstName ?? "",
    middleName: member.middleName ?? "",
    lastName: member.lastName ?? "",
  };
};

/**
 * Get full member name for display
 */
export const getMemberFullName = (member: MembershipAccount): string => {
  const parts = getMemberNameParts(member);
  const nameParts = [
    parts.title,
    parts.lastName,
    parts.firstName,
    parts.middleName,
  ].filter(Boolean);
  return nameParts.join(" ") || "Unknown";
};

/**
 * Format currency value
 */
export const formatCurrency = (value: number | null | undefined): string => {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("en-NG", {
    style: "currency",
    currency: "NGN",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(value);
};

/**
 * Format date value
 */
export const formatDate = (
  date: string | null | undefined,
  formatStr: string = "PPP"
): string => {
  if (!date) return "—";
  try {
    return format(new Date(date), formatStr);
  } catch {
    return date;
  }
};

/**
 * Render record list (benefits/restrictions)
 */
export const renderRecordList = (
  record: Record<string, unknown> | null | undefined
): React.ReactNode => {
  if (!record || Object.keys(record).length === 0) {
    return (
      <p className="rounded-[14px] border border-primary/12 bg-white/85 px-3 py-3 text-sm text-foreground">
        No items provided.
      </p>
    );
  }

  return (
    <ul className="space-y-2">
      {Object.entries(record).map(([key, value]) => (
        <li
          key={key}
          className="flex items-start gap-2 rounded-[8px] border border-primary/12 bg-white/85 px-3 py-2"
        >
          <span className="text-[11px] uppercase text-primary/60 font-medium">
            {key}:
          </span>
          <span className="text-sm text-foreground flex-1">
            {typeof value === "object" ? JSON.stringify(value) : String(value)}
          </span>
        </li>
      ))}
    </ul>
  );
};

/**
 * Parse map text (key:value format) into record
 */
export const parseMapText = (text: string): Record<string, unknown> | undefined => {
  if (!text.trim()) return undefined;
  return text.split("\n").reduce<Record<string, unknown>>((acc, line) => {
    const [key, ...rest] = line.split(":");
    if (!key) return acc;
    const value = rest.join(":").trim();
    if (!value) return acc;
    try {
      acc[key.trim()] = JSON.parse(value);
    } catch {
      acc[key.trim()] = value;
    }
    return acc;
  }, {});
};
