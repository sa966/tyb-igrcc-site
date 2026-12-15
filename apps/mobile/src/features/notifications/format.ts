/** "Just now", "5m ago", "3h ago", "2d ago", then a date. */
export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const mins = Math.floor((Date.now() - d.getTime()) / 60_000);
  if (mins < 1) return "Just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** "Sat 12 Oct 2026, 08:30". */
export function absoluteTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Relative + absolute time ("3h ago · Sat 12 Oct 2026, 08:30"); just the
 *  absolute time once the relative form would itself be a date. */
export function detailTime(iso: string | null | undefined): string {
  const abs = absoluteTime(iso);
  if (!abs || !iso) return abs;
  const ageMs = Date.now() - new Date(iso).getTime();
  return ageMs < 7 * 24 * 60 * 60_000 ? `${relativeTime(iso)} · ${abs}` : abs;
}

export type DateGroup = "Today" | "This week" | "Earlier";
export const DATE_GROUPS: DateGroup[] = ["Today", "This week", "Earlier"];

export function dateGroup(iso: string): DateGroup {
  const d = new Date(iso);
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  if (d >= startOfToday) return "Today";
  const weekAgo = new Date(startOfToday);
  weekAgo.setDate(weekAgo.getDate() - 6);
  if (d >= weekAgo) return "This week";
  return "Earlier";
}

/** Local date as YYYY-MM-DD. */
export function isoDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
