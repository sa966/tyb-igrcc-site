import type { StarterBooking } from "@tyb/schema";
import { formatClubClock, parseClubDateTime } from "../../lib/club-time";

/** The tee time as an absolute instant on the club's clock (Lagos), or null. */
function bookingTeeTime(b: StarterBooking): Date | null {
  return parseClubDateTime(b.tee_date || b.booking_date, b.tee_time);
}

/** Check-in window around the tee time (System Settings -> Booking). */
export interface CheckInRules {
  opensMinutesBefore: number;
  closesMinutesAfter: number;
}

export const DEFAULT_CHECK_IN_RULES: CheckInRules = { opensMinutesBefore: 60, closesMinutesAfter: 30 };

/**
 * Where a booking stands at the starter desk, on the club's clock:
 * - upcoming:  not checked in, check-in hasn't opened yet
 * - ready:     can be checked in now
 * - checked-in: checked in, its game hasn't finished its check-in window
 * - used:      checked in and the tee time's window is over (the slot was played)
 * - no-show:   never checked in and check-in has closed
 * - blocked:   can't be checked in (unpaid / not confirmed)
 * A booking is never "used" before its tee time has come and gone.
 */
export type StarterStatus = "upcoming" | "ready" | "checked-in" | "used" | "no-show" | "blocked";

export function starterStatus(
  b: StarterBooking,
  rules: CheckInRules = DEFAULT_CHECK_IN_RULES,
  now: Date = new Date(),
): StarterStatus {
  const tee = bookingTeeTime(b);
  const opensAt = tee ? tee.getTime() - rules.opensMinutesBefore * 60_000 : null;
  const closesAt = tee ? tee.getTime() + rules.closesMinutesAfter * 60_000 : null;
  const t = now.getTime();
  if (b.is_starter_checked_in) return closesAt !== null && t > closesAt ? "used" : "checked-in";
  if (closesAt !== null && t > closesAt) return "no-show";
  if (!b.is_eligible_for_check_in) return "blocked";
  if (opensAt !== null && t < opensAt) return "upcoming";
  return "ready";
}

/** When check-in opens for a booking, as club-clock "HH:MM" (null if unknown). */
export function checkInOpensAt(b: StarterBooking, rules: CheckInRules = DEFAULT_CHECK_IN_RULES): string | null {
  const tee = bookingTeeTime(b);
  return tee ? formatClubClock(new Date(tee.getTime() - rules.opensMinutesBefore * 60_000)) : null;
}
