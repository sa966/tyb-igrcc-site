import { clubTodayISO as sharedClubTodayISO } from "@tyb/api-client";

/**
 * Club-local time helpers. The club plays in Lagos (Africa/Lagos, WAT),
 * which is UTC+1 all year with no daylight saving, and the backend stores
 * tee dates/times as club-local wall-clock values ("2026-10-10" + "08:30").
 * Everything that asks "is this today?" or "has this tee time arrived?" must
 * use the club's clock, not the phone's — a golfer travelling (or a phone
 * set to another zone) would otherwise see the wrong day's tee sheet, start
 * rounds early/late, and get wrong watch countdowns.
 *
 * A fixed offset is used instead of `Intl` time-zone data, which isn't
 * guaranteed to be available in every Hermes build.
 */
export const CLUB_TIME_ZONE = "Africa/Lagos";
const CLUB_UTC_OFFSET_MS = 60 * 60 * 1000;

/** Club-local calendar date as YYYY-MM-DD. */
export function clubTodayISO(now: Date = new Date()): string {
  return sharedClubTodayISO(now);
}

/** True when `date` (YYYY-MM-DD, possibly with a time suffix) is the club's today. */
export function isClubToday(date: string | null | undefined, now: Date = new Date()): boolean {
  return Boolean(date) && String(date).slice(0, 10) === clubTodayISO(now);
}

/**
 * Parse a club-local tee date ("YYYY-MM-DD") and optional time ("HH:MM" or
 * "HH:MM:SS") into the absolute instant it represents. Returns null when the
 * date can't be parsed. A missing time means midnight club-local.
 */
export function parseClubDateTime(date: string | null | undefined, time?: string | null): Date | null {
  if (!date) return null;
  const dm = /^(\d{4})-(\d{2})-(\d{2})/.exec(date);
  if (!dm) return null;
  const tm = /^(\d{1,2}):(\d{2})(?::(\d{2}))?/.exec((time ?? "").trim());
  const [hh, mm, ss] = tm ? [Number(tm[1]), Number(tm[2]), Number(tm[3] ?? 0)] : [0, 0, 0];
  const utc = Date.UTC(Number(dm[1]), Number(dm[2]) - 1, Number(dm[3]), hh, mm, ss);
  if (Number.isNaN(utc)) return null;
  return new Date(utc - CLUB_UTC_OFFSET_MS);
}

/** Whole seconds from `now` until a club-local tee date/time (0 once passed,
 *  null when unparseable). */
export function secondsUntilClubTime(
  date: string | null | undefined,
  time?: string | null,
  now: Date = new Date(),
): number | null {
  const at = parseClubDateTime(date, time);
  if (!at) return null;
  return Math.max(0, Math.round((at.getTime() - now.getTime()) / 1000));
}

/** True once a club-local tee date/time has arrived (unparseable = true). */
export function hasClubTimeArrived(
  date: string | null | undefined,
  time?: string | null,
  now: Date = new Date(),
): boolean {
  const at = parseClubDateTime(date, time);
  if (!at) return true;
  return now.getTime() >= at.getTime();
}

/** True when a club-local tee date/time is still in the future. */
export function isClubTimeInFuture(
  date: string | null | undefined,
  time?: string | null,
  now: Date = new Date(),
): boolean {
  const at = parseClubDateTime(date, time);
  return at != null && at.getTime() > now.getTime();
}

/** "HH:MM" wall-clock time at the club for an absolute instant (ISO string
 *  or Date); null when unparseable. */
export function formatClubClock(at: string | Date | null | undefined): string | null {
  if (!at) return null;
  const d = at instanceof Date ? at : new Date(at);
  const ms = d.getTime();
  if (Number.isNaN(ms)) return null;
  const club = new Date(ms + CLUB_UTC_OFFSET_MS);
  return `${String(club.getUTCHours()).padStart(2, "0")}:${String(club.getUTCMinutes()).padStart(2, "0")}`;
}

/** "HH:MM" from a stored club-local tee time ("08:30:00" → "08:30"). */
export function formatTeeTime(time: string | null | undefined): string | null {
  const m = /^(\d{1,2}):(\d{2})/.exec((time ?? "").trim());
  return m ? `${m[1].padStart(2, "0")}:${m[2]}` : null;
}

/** Short club-local date label for a "YYYY-MM-DD" tee date: { day: "12", month: "Oct", weekday: "Sat" }. */
export function teeDateParts(date: string | null | undefined): { day: string; month: string; weekday: string } | null {
  const dm = /^(\d{4})-(\d{2})-(\d{2})/.exec(date ?? "");
  if (!dm) return null;
  // Calendar maths in UTC so the phone's own zone can't shift the day.
  const d = new Date(Date.UTC(Number(dm[1]), Number(dm[2]) - 1, Number(dm[3])));
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  return { day: dm[3], month: MONTHS[d.getUTCMonth()], weekday: DAYS[d.getUTCDay()] };
}
