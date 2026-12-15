import { formatDistanceToNow } from "date-fns";

import type { SupportCategory, SupportStatus } from "@/api/schemas/support.schema";
import type { StatusBadgeTone } from "@/components/ui/status-badge";

export const STATUS_LABELS: Record<SupportStatus, string> = {
  open: "Open",
  in_progress: "In progress",
  resolved: "Resolved",
  closed: "Closed",
};

export const STATUS_TONES: Record<SupportStatus, StatusBadgeTone> = {
  open: "accent",
  in_progress: "neutral",
  resolved: "success",
  closed: "neutral",
};

export const CATEGORY_LABELS: Record<SupportCategory, string> = {
  refund: "Refund",
  booking: "Booking",
  payment: "Payment",
  membership: "Membership",
  app: "App",
  other: "Other",
};

export const statusLabel = (status: string): string =>
  STATUS_LABELS[status as SupportStatus] ?? status;

export const statusTone = (status: string): StatusBadgeTone =>
  STATUS_TONES[status as SupportStatus] ?? "neutral";

export const categoryLabel = (category: string): string =>
  CATEGORY_LABELS[category as SupportCategory] ?? category;

export function formatRelative(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return formatDistanceToNow(date, { addSuffix: true });
}

export function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}
