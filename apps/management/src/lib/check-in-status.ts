import type { StarterBooking } from "@/api/schemas/tee-times.schema";

const BLOCKERS: Record<string, string> = {
  booking_not_confirmed: "Booking not confirmed",
  payment_not_recorded: "Payment missing",
  payment_not_settled: "Payment pending",
};

export function getCheckInStatus(booking: StarterBooking) {
  if (booking.bookingStatus?.toLowerCase() === "cancelled") {
    return { kind: "cancelled", label: "Cancelled", tone: "muted" } as const;
  }
  if (booking.isStarterCheckedIn) {
    return { kind: "checked_in", label: "Checked in", tone: "good" } as const;
  }
  if (booking.teeTimeIsCancelled) {
    return { kind: "blocked", label: "Blocked", tone: "bad", reason: "Tee time cancelled" } as const;
  }
  if (booking.isEligibleForCheckIn !== true) {
    const reasons = booking.eligibilityReasons.map((reason) => BLOCKERS[reason] ?? "Booking requires review");
    return {
      kind: "blocked", label: "Blocked", tone: "warn",
      reason: reasons.join(" · ") || "Booking requires review",
    } as const;
  }
  if (booking.isCheckInWindowOpen !== true) {
    const reason = booking.checkInWindowError ?? "Check-in window unavailable";
    return {
      kind: "blocked", label: "Blocked", tone: "warn",
      reason: reason.replace(/ \(\d+ minutes .*\)$/, ""),
      windowError: booking.checkInWindowError,
    } as const;
  }
  return { kind: "ready", label: "Ready", tone: "good" } as const;
}
