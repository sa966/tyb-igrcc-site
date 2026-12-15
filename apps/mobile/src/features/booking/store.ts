import AsyncStorage from "@react-native-async-storage/async-storage";
import type { Booking, BookingPlayerInput, BookTeeTimeResult, TeeTimeSlot } from "@tyb/schema";

/**
 * In-memory "pending booking" store bridging the Book → BookingSummary →
 * PaymentStatus flow. The backend has no draft endpoint, so the selection
 * travels through this module store instead of router params.
 *
 * Once a booking/payment has been created for it, the pending booking is
 * also persisted, so the payment-status screen can resume checking that
 * payment after the app is killed mid-checkout (e.g. while the Paystack
 * browser was open) instead of the golfer paying again.
 */
export interface PendingBooking {
  slot: TeeTimeSlot;
  players: number;
  /** Identified players beyond the booker (slot 0, always "You") — index 0
   *  here is "Player 2", index 1 is "Player 3", etc. Sparse: a slot with no
   *  entry yet is simply absent/undefined. */
  playerDetails?: (BookingPlayerInput | undefined)[];
  booking?: Booking;
  payment?: BookTeeTimeResult;
}

const PENDING_PAYMENT_KEY = "tyb.pending_booking_payment.v1";

let pending: PendingBooking | null = null;

export function setPendingBooking(next: PendingBooking | null) {
  pending = next;
  if (next?.payment || next?.booking) {
    AsyncStorage.setItem(PENDING_PAYMENT_KEY, JSON.stringify(next)).catch(() => {});
  } else {
    AsyncStorage.removeItem(PENDING_PAYMENT_KEY).catch(() => {});
  }
}

export function getPendingBooking(): PendingBooking | null {
  return pending;
}

/** True once a booking/payment already exists for the pending booking —
 *  paying again would create a second booking. */
export function hasPendingPayment(p: PendingBooking | null = pending): boolean {
  return Boolean(p?.payment || p?.booking);
}

/** The in-memory pending booking, or the persisted one (with its payment
 *  reference) left over from a checkout the app was killed during. */
export async function restorePendingBooking(): Promise<PendingBooking | null> {
  if (pending) return pending;
  try {
    const raw = await AsyncStorage.getItem(PENDING_PAYMENT_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as PendingBooking;
    if (!parsed?.slot) return null;
    pending ??= parsed;
    return pending;
  } catch {
    return null;
  }
}

/** Sign-out / session-expiry reset. */
export async function resetPendingBooking(): Promise<void> {
  pending = null;
  await AsyncStorage.removeItem(PENDING_PAYMENT_KEY).catch(() => {});
}
