import { format } from "date-fns";

/**
 * Several pages independently hit and worked around the same quirk: the API
 * sometimes sends space-separated timestamps ("2026-01-02 10:00:00") instead
 * of ISO ("2026-01-02T10:00:00"), which `new Date()` won't parse reliably.
 * Normalizing here means every caller gets the fix instead of each page
 * needing to rediscover it.
 */
function parseFlexibleDate(value: string): Date {
  const normalized = value.includes("T") || !value.includes(" ") ? value : value.replace(" ", "T");
  return new Date(normalized);
}

/** Formats a date string, tolerating null/invalid input with a fallback instead of throwing. */
export function formatDateSafe(
  value?: string | null,
  pattern: string = "MMM d, yyyy",
  fallback: string = "—",
): string {
  if (!value) return fallback;
  const parsed = parseFlexibleDate(value);
  if (Number.isNaN(parsed.getTime())) return fallback;
  try {
    return format(parsed, pattern);
  } catch {
    return fallback;
  }
}
