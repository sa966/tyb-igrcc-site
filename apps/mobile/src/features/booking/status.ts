import type { ChipTone } from "@tyb/ui-native";
import type { Booking } from "@tyb/schema";
import { hasClubTimeArrived } from "../../lib/club-time";

export type BookingDisplayKey = "confirmed" | "awaiting_payment" | "expired" | "cancelled";

export interface BookingDisplayStatus {
  key: BookingDisplayKey;
  label: string;
  tone: ChipTone;
}

const PAID = new Set(["paid", "confirmed", "success"]);
// Written by the API's expiry sweep (rows from before cancellation_source).
const EXPIRY_REASON = "Payment not completed within time limit";

type StatusFields = Pick<
  Booking,
  "booking_status" | "payment_expires_at" | "cancellation_source" | "cancellation_reason" | "tee_date" | "tee_time"
>;

/** One status wording for a booking everywhere it's shown. An unpaid hold
 *  whose payment window (or tee time) has passed reads as "Expired" even if
 *  the API's expiry sweep hasn't relabelled the row yet. */
export function bookingDisplayStatus(b: StatusFields, now: Date = new Date()): BookingDisplayStatus {
  const status = String(b.booking_status ?? "").toLowerCase();
  if (PAID.has(status)) return { key: "confirmed", label: "Confirmed", tone: "paid" };
  if (status === "cancelled") {
    const expired = b.cancellation_source === "payment_expiry" || b.cancellation_reason === EXPIRY_REASON;
    return expired
      ? { key: "expired", label: "Expired", tone: "muted" }
      : { key: "cancelled", label: "Cancelled", tone: "danger" };
  }
  const holdEnds = b.payment_expires_at ? new Date(b.payment_expires_at).getTime() : NaN;
  const lapsed = (!Number.isNaN(holdEnds) && holdEnds <= now.getTime()) || (Boolean(b.tee_date) && hasClubTimeArrived(b.tee_date, b.tee_time, now));
  return lapsed
    ? { key: "expired", label: "Expired", tone: "muted" }
    : { key: "awaiting_payment", label: "Awaiting payment", tone: "accent" };
}
