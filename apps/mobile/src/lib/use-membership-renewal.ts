import { useCallback, useState } from "react";
import * as WebBrowser from "expo-web-browser";
import { formatNaira } from "@tyb/config";
import { dialog } from "@tyb/ui-native";
import type { MembershipRenewal } from "@tyb/schema";
import { client } from "./client";
import { blockIfUnavailable } from "./feature-flags";
import { PAYMENT_RETURN_URL } from "./payment-return";
import { serverErrorMessage } from "./errors";

/** Pay the annual subscription (opens 1 November). Each year is a one-off Paystack
 *  payment, never from the wallet: a wallet balance was already split when it was
 *  topped up, and the subscription has its own split. Start the checkout for
 *  `renewal.year`, open it, then ask the server to confirm — it activates the
 *  row or, if that year was already covered, refunds the payment to the wallet. */
export function useMembershipRenewal(onDone?: () => void) {
  const [renewing, setRenewing] = useState(false);

  const renew = useCallback(
    async (renewal: MembershipRenewal, skipConfirm = false) => {
      if (!renewal.plan_id || renewing) return;
      if (blockIfUnavailable("online_payments")) return;
      const amount = renewal.amount != null ? Number(renewal.amount) : null;
      // The full-screen prompt has already asked: go straight to the checkout.
      const ok =
        skipConfirm ||
        (await dialog.confirm({
          title: `${renewal.year} annual subscription`,
          message:
            `Pay ${amount ? formatNaira(amount) : "your annual subscription"} by card, bank transfer or USSD. ` +
            "This is a one-off payment — nothing renews automatically.",
          confirmText: "Continue to payment",
        }));
      if (!ok) return;
      setRenewing(true);
      try {
        const checkout = await client().subscribeToMembership(renewal.plan_id, renewal.year);
        if (checkout.authorization_url) {
          await WebBrowser.openAuthSessionAsync(checkout.authorization_url, PAYMENT_RETURN_URL);
        }
        const confirmed = await client()
          .confirmMembershipPayment(checkout.membership_id)
          .catch(() => null);
        const status = String(confirmed?.status ?? "").toLowerCase();
        if (status === "success" || status === "completed" || status === "active") {
          dialog.alert(
            "Annual subscription paid",
            `You're a member for ${renewal.year}.`,
            undefined,
            { tone: "success" },
          );
        } else if (status === "refunded") {
          dialog.alert(
            "Already paid",
            confirmed?.message ?? `You're already covered for ${renewal.year}. This payment was refunded to your wallet.`,
          );
        } else if (status === "failed" || status === "abandoned" || status === "cancelled") {
          dialog.alert("Payment not completed", "Your annual subscription wasn't paid. You can try again from this screen.");
        } else {
          dialog.alert(
            "Payment pending",
            "We haven't received confirmation of this payment yet. Your annual subscription will show here as soon as it clears.",
          );
        }
      } catch (e) {
        dialog.alert("Couldn't start payment", serverErrorMessage(e) ?? "Please try again in a moment.");
      } finally {
        setRenewing(false);
        onDone?.();
      }
    },
    [renewing, onDone],
  );

  return { renew, renewing };
}
