import type { Booking } from "@tyb/schema";
import { client } from "../../lib/client";
import { clubTodayISO } from "../../lib/club-time";

/** Club-local (Lagos) date as YYYY-MM-DD (matches backend tee-time queries). */
function todayISO(d = new Date()): string {
  return clubTodayISO(d);
}

/** Statuses the backend accepts for starting a round on a booking. */
const CONFIRMED = new Set(["confirmed", "success"]);

export function isPlayableBooking(b: Pick<Booking, "booking_status"> | null | undefined): boolean {
  return Boolean(b && CONFIRMED.has(String(b.booking_status).toLowerCase()));
}

/** Confirmed bookings from today onward, earliest tee time first — the only
 *  bookings a golfer can start a round on. */
export async function fetchPlayableBookings(): Promise<Booking[]> {
  const bookings = await client().getMyBookingsFrom(todayISO());
  return (bookings ?? []).filter(isPlayableBooking);
}

/** "Sat 12 Oct · 08:30" for a booking's tee date/time. */
export function bookingTeeLabel(b: Pick<Booking, "tee_date" | "tee_time">): string {
  const date = b.tee_date
    ? new Date(`${b.tee_date}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })
    : "—";
  const time = b.tee_time ? b.tee_time.slice(0, 5) : "";
  return time ? `${date} · ${time}` : date;
}
