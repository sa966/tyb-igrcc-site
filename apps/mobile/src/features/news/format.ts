import type { ClubNews, ClubNewsPostType } from "@tyb/schema";

/** The club is in Lagos (WAT, UTC+1, no DST). Formatting manually keeps us
 *  off Intl time-zone support, which varies across JS engines. */
const LAGOS_OFFSET_MS = 60 * 60 * 1000;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function parse(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** Wall-clock parts in Africa/Lagos. */
function lagos(d: Date) {
  const s = new Date(d.getTime() + LAGOS_OFFSET_MS);
  return {
    year: s.getUTCFullYear(),
    month: s.getUTCMonth(),
    day: s.getUTCDate(),
    weekday: s.getUTCDay(),
    hours: s.getUTCHours(),
    minutes: s.getUTCMinutes(),
  };
}

function clock(hours: number, minutes: number): string {
  const h12 = hours % 12 === 0 ? 12 : hours % 12;
  return `${h12}:${String(minutes).padStart(2, "0")} ${hours < 12 ? "am" : "pm"}`;
}

export function newsDate(iso: string | null | undefined): string {
  const d = parse(iso);
  if (!d) return "";
  const p = lagos(d);
  return `${p.day} ${MONTHS[p.month]} ${p.year}`;
}

/** "Sat 12 Oct" */
export function shortDay(iso: string | null | undefined): string {
  const d = parse(iso);
  if (!d) return "";
  const p = lagos(d);
  return `${DAYS[p.weekday]} ${p.day} ${MONTHS[p.month]}`;
}

/** "7:30 am" in Lagos time. */
export function timeOfDay(iso: string | null | undefined): string {
  const d = parse(iso);
  if (!d) return "";
  const p = lagos(d);
  return clock(p.hours, p.minutes);
}

/** Day/month for the event date badge. */
export function dateBadge(iso: string | null | undefined): { day: string; month: string } | null {
  const d = parse(iso);
  if (!d) return null;
  const p = lagos(d);
  return { day: String(p.day), month: MONTHS[p.month].toUpperCase() };
}

/** "Sat 12 Oct · 7:30 am – 1:00 pm" (end on another day shows its date). */
export function eventWhen(start: string | null | undefined, end: string | null | undefined): string {
  const s = parse(start);
  if (!s) return "";
  const head = `${shortDay(start)} · ${timeOfDay(start)}`;
  const e = parse(end);
  if (!e) return head;
  const sameDay = shortDay(start) === shortDay(end);
  return `${head} – ${sameDay ? timeOfDay(end) : `${shortDay(end)} ${timeOfDay(end)}`}`;
}

export function postType(item: ClubNews): ClubNewsPostType {
  return item.post_type ?? "announcement";
}

export const POST_TYPE_LABEL: Record<ClubNewsPostType, string> = {
  announcement: "Announcement",
  event: "Event",
  tournament: "Tournament",
  offer: "Offer",
  course_update: "Course update",
};

/** Eyebrow label: legacy category for plain announcements, else the type. */
export function typeLabel(item: ClubNews): string {
  const t = postType(item);
  if (t === "announcement") return item.category?.trim() && item.category !== "general" ? item.category : "Club news";
  return POST_TYPE_LABEL[t];
}

export function isOfferEnded(item: ClubNews, now = Date.now()): boolean {
  const d = parse(item.valid_until);
  return Boolean(d && d.getTime() < now);
}

export function isEventCancelled(item: ClubNews): boolean {
  return Boolean(item.event_cancelled_at);
}

export function isEventOver(item: ClubNews, now = Date.now()): boolean {
  const end = parse(item.event_end) ?? parse(item.event_start);
  return Boolean(end && end.getTime() < now);
}

/** Pinned first, then newest. */
export function sortNews(list: ClubNews[]): ClubNews[] {
  return [...list].sort((a, b) => {
    if (Boolean(a.is_pinned) !== Boolean(b.is_pinned)) return a.is_pinned ? -1 : 1;
    return (Date.parse(b.published_at ?? "") || 0) - (Date.parse(a.published_at ?? "") || 0);
  });
}

/** Only http(s) and mailto links ever open. */
export function safeLink(href: string | null | undefined): string | null {
  const v = (href ?? "").trim();
  if (!/^(https?:\/\/|mailto:)/i.test(v)) return null;
  return v;
}

/** The host (or mail address) we show in the "leave the app?" confirm. */
export function linkDestination(href: string): string {
  if (/^mailto:/i.test(href)) return href.replace(/^mailto:/i, "").split("?")[0];
  const m = href.match(/^https?:\/\/([^/?#]+)/i);
  return m ? m[1] : href;
}

/* ----------------------------- Calendar ----------------------------- */

function utcStamp(d: Date): string {
  return d.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

/** Google Calendar "add event" template link (works in the browser or app). */
export function googleCalendarUrl(item: ClubNews): string | null {
  const start = parse(item.event_start);
  if (!start) return null;
  const end = parse(item.event_end) ?? new Date(start.getTime() + 2 * 60 * 60 * 1000);
  const params = [
    ["action", "TEMPLATE"],
    ["text", item.title],
    ["dates", `${utcStamp(start)}/${utcStamp(end)}`],
    ["ctz", "Africa/Lagos"],
    ["location", item.location ?? ""],
    ["details", item.summary ?? ""],
  ]
    .filter(([, v]) => v)
    .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
    .join("&");
  return `https://calendar.google.com/calendar/render?${params}`;
}

/** Plain-text event details for the share sheet. */
export function eventShareText(item: ClubNews): string {
  return [
    item.title,
    eventWhen(item.event_start, item.event_end) ? `When: ${eventWhen(item.event_start, item.event_end)} (Lagos time)` : null,
    item.location ? `Where: ${item.location}` : null,
    item.summary,
    "— TYB Golf club events",
  ]
    .filter(Boolean)
    .join("\n");
}
