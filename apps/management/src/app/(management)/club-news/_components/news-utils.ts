import type {
  ClubNews,
  ClubNewsDisplayStatus,
  ClubNewsPostType,
  RichBlock,
  RichDoc,
  RichInline,
} from "@/api/agents/club-news";

/*
 * The club is in Lagos (Africa/Lagos: UTC+1 all year, no DST). Every
 * date/time picker on these pages is Lagos wall-clock time regardless of the
 * browser's own zone, so values carry an explicit +01:00 offset to the API.
 */
export const CLUB_TIME_ZONE = "Africa/Lagos";
const LAGOS_OFFSET_MS = 60 * 60 * 1000;

/** ISO instant -> "YYYY-MM-DDTHH:mm" in Lagos time (for <input type="datetime-local">). */
export function isoToLagosInput(iso?: string | null): string {
  if (!iso) return "";
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "";
  return new Date(t + LAGOS_OFFSET_MS).toISOString().slice(0, 16);
}

/** "YYYY-MM-DDTHH:mm" Lagos wall-clock -> ISO 8601 with +01:00, or null. */
export function lagosInputToIso(value?: string | null): string | null {
  if (!value || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null;
  return `${value}:00+01:00`;
}

export function formatLagos(iso?: string | null, opts?: Intl.DateTimeFormatOptions): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", {
    timeZone: CLUB_TIME_ZONE,
    ...(opts ?? { dateStyle: "medium", timeStyle: "short" }),
  });
}

export const POST_TYPE_LABEL: Record<ClubNewsPostType, string> = {
  announcement: "Announcement",
  event: "Event",
  tournament: "Tournament",
  offer: "Offer",
  course_update: "Course update",
};

export const POST_TYPE_CLASS: Record<ClubNewsPostType, string> = {
  announcement: "border-sky-200 bg-sky-50 text-sky-700",
  event: "border-violet-200 bg-violet-50 text-violet-700",
  tournament: "border-emerald-200 bg-emerald-50 text-emerald-700",
  offer: "border-amber-200 bg-amber-50 text-amber-800",
  course_update: "border-orange-200 bg-orange-50 text-orange-700",
};

export const STATUS_LABEL: Record<ClubNewsDisplayStatus, string> = {
  draft: "Draft",
  pending_approval: "Pending approval",
  scheduled: "Scheduled",
  published: "Published",
  expired: "Expired",
};

export const STATUS_CLASS: Record<ClubNewsDisplayStatus, string> = {
  draft: "border-border bg-muted text-muted-foreground",
  pending_approval: "border-amber-300 bg-amber-50 text-amber-800",
  scheduled: "border-sky-200 bg-sky-50 text-sky-700",
  published: "border-primary/30 bg-primary/10 text-primary",
  expired: "border-zinc-200 bg-zinc-100 text-zinc-500",
};

export function postTypeOf(item: Pick<ClubNews, "post_type">): ClubNewsPostType {
  return item.post_type ?? "announcement";
}

export function displayStatusOf(item: Pick<ClubNews, "display_status" | "status">): ClubNewsDisplayStatus {
  return item.display_status ?? (item.status as ClubNewsDisplayStatus | undefined) ?? "draft";
}

/** Same allow-list the API enforces for links. */
export function isAllowedHref(href: string): boolean {
  const value = href.trim();
  if (!value) return false;
  try {
    const url = new URL(value);
    if (url.protocol === "mailto:") return url.pathname.length > 0;
    return (url.protocol === "http:" || url.protocol === "https:") && Boolean(url.hostname);
  } catch {
    return false;
  }
}

export function isHttpUrl(href: string): boolean {
  return isAllowedHref(href) && /^https?:/i.test(href.trim());
}

function inlineText(content?: RichInline[]): string {
  return (content ?? []).map((n) => (n.type === "text" ? n.text : "\n")).join("");
}

function blockText(block: RichBlock): string {
  switch (block.type) {
    case "paragraph":
    case "heading":
      return inlineText(block.content);
    case "blockquote":
      return block.content.map(blockText).join("\n");
    case "bulletList":
    case "orderedList":
      return block.content.map((li) => li.content.map(blockText).join("\n")).join("\n");
    default:
      return "";
  }
}

/** True when the document has no visible text. */
export function isDocEmpty(doc?: RichDoc | null): boolean {
  if (!doc || !Array.isArray(doc.content)) return true;
  return doc.content.map(blockText).join("").trim().length === 0;
}
