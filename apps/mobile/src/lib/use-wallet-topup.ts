import { useCallback, useState } from "react";
import * as WebBrowser from "expo-web-browser";
import { formatNaira } from "@tyb/config";
import { dialog } from "@tyb/ui-native";
import { client } from "./client";
import { blockIfUnavailable } from "./feature-flags";
import { PAYMENT_RETURN_URL } from "./payment-return";

type TopupOutcome = "added" | "pending" | "failed";

/** Map a payment status string from verify/top-up onto what the golfer
 *  should be told. Anything not clearly settled either way is "pending". */
function outcomeOf(status: unknown): TopupOutcome {
  const s = String(status ?? "").toLowerCase();
  if (s === "success" || s === "successful" || s === "completed" || s === "paid") return "added";
  if (s === "failed" || s === "abandoned" || s === "cancelled" || s === "reversed") return "failed";
  return "pending";
}

export const TOPUP_AMOUNTS = [5000, 10000, 20000, 50000];
/** Typed amounts must fall in this range (a typo can't start a huge charge). */
export const TOPUP_MIN = 1000;
export const TOPUP_MAX = 10_000_000;

export function useWalletTopup(onSuccess?: () => void) {
  const [toppingUp, setToppingUp] = useState(false);
  const [topupAmount, setTopupAmount] = useState<number | null>(null);
  const [topupBusy, setTopupBusy] = useState(false);
  const [topupError, setTopupError] = useState<string | null>(null);

  const reset = useCallback(() => {
    setToppingUp(false);
    setTopupAmount(null);
    setTopupError(null);
  }, []);

  const confirmTopup = useCallback(async () => {
    if (!topupAmount) return;
    if (blockIfUnavailable("wallet") || blockIfUnavailable("online_payments")) return;
    if (topupAmount < TOPUP_MIN || topupAmount > TOPUP_MAX) {
      setTopupError(`Enter an amount between ${formatNaira(TOPUP_MIN)} and ${formatNaira(TOPUP_MAX)}.`);
      return;
    }
    setTopupBusy(true);
    setTopupError(null);
    try {
      const result = await client().topUpWallet(topupAmount);
      let outcome = outcomeOf(result.status);
      if (result.authorization_url) {
        await WebBrowser.openAuthSessionAsync(result.authorization_url, PAYMENT_RETURN_URL);
        // Check what actually happened instead of assuming success. A
        // verify call that fails (offline, provider slow) is "pending":
        // the backend credits the wallet once the payment settles.
        const verified = await client()
          .verifyPayment(result.payment_reference)
          .catch(() => null);
        outcome = outcomeOf((verified as { status?: unknown } | null)?.status);
      }
      if (outcome === "failed") {
        // Keep the top-up panel open so they can try again.
        setTopupError("That payment didn't go through, so no funds were added. Try again.");
        return;
      }
      onSuccess?.();
      reset();
      if (outcome === "added") {
        dialog.alert("Funds added", `${formatNaira(topupAmount)} has been added to your wallet.`);
      } else {
        dialog.alert(
          "Payment pending",
          "We haven't received confirmation of this payment yet. Your balance will update as soon as it clears.",
        );
      }
    } catch {
      setTopupError("We couldn't start that top-up. Try again.");
    } finally {
      setTopupBusy(false);
    }
  }, [topupAmount, onSuccess, reset]);

  return {
    toppingUp,
    setToppingUp,
    topupAmount,
    setTopupAmount,
    topupBusy,
    topupError,
    reset,
    confirmTopup,
  };
}
