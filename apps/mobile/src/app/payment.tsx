import { useEffect } from "react";
import { router, useLocalSearchParams } from "expo-router";

// payment-status can resume a checkout from its persisted payment reference
// (features/booking/store.ts), even after the app was killed mid-payment.
const ALLOWED_PATHS = ["/player", "/player/bookings", "/player/payment-status", "/player/transactions", "/player/profile", "/player/live-scoring", "/player/scoreboard"];

/**
 * Handles incoming payment-callback deep links:
 *   tyb://payment
 *   tyb://payment?deeplink=%2Fbooking
 *   tyb://payment?deeplink=%2Fplayer%2Ftransactions
 *
 * Extracts the `deeplink` query param (a URL-encoded path) and navigates
 * there. Falls back to the player home if no deeplink is provided.
 */
export default function PaymentCallbackScreen() {
  const { deeplink } = useLocalSearchParams<{ deeplink?: string }>();

  useEffect(() => {
    const target = deeplink ? decodeURIComponent(deeplink) : "/player";
    const safe = ALLOWED_PATHS.includes(target) ? target : "/player";
    router.replace(safe as "/");
  }, [deeplink]);

  return null;
}
