/**
 * In-memory hand-off from the starter's in-app QR scanner to the check-in
 * screen. A scan the starter just made in the app may auto-check-in an
 * eligible booking; a URL (deep link `tyb://starter/check-in?booking=…&auto=1`)
 * never may — anyone can craft one, so `auto` in URL params is ignored and
 * only this flag, which can't be set from outside the app, enables it.
 */
let scannedRef: { ref: string; at: number } | null = null;

/** How long a scan stays valid for the check-in screen to consume. */
const SCAN_TTL_MS = 30_000;

/** Called by app/starter/scan.tsx right before navigating to check-in. */
export function markScannedBooking(ref: string): void {
  scannedRef = { ref, at: Date.now() };
}

/** True (once) when `ref` was just scanned with the in-app scanner. */
export function consumeScannedBooking(ref: string | undefined): boolean {
  const scanned = scannedRef;
  scannedRef = null;
  return Boolean(ref && scanned && scanned.ref === ref && Date.now() - scanned.at < SCAN_TTL_MS);
}
