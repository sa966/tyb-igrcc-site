import { useCallback, useState } from "react";
import * as WebBrowser from "expo-web-browser";
import { formatNaira } from "@tyb/config";
import { dialog } from "@tyb/ui-native";
import { client } from "./client";
import { blockIfUnavailable } from "./feature-flags";
import { PAYMENT_RETURN_URL } from "./payment-return";
import { serverErrorMessage } from "./errors";

/**
 * Pay another member's annual subscription for the chosen year(s). Like the
 * member's own renewal, it's Paystack only (card / bank / USSD) with the
 * subscription's own split — never the wallet. Starts the checkout, opens it,
 * then asks the server to confirm (which credits the beneficiary's year(s) and
 * notifies them).
 */
export function usePayForMember(onDone?: () => void) {
  const [paying, setPaying] = useState(false);

  const pay = useCallback(
    async (
      beneficiaryAccountId: string,
      years: number[],
      total?: number,
      memberName?: string,
    ) => {
      if (paying || !beneficiaryAccountId || years.length === 0) return;
      if (blockIfUnavailable("online_payments")) return;
      const ok = await dialog.confirm({
        title: "Pay for a member",
        message:
          `Pay ${total != null ? formatNaira(total) : "the annual subscription"}` +
          `${memberName ? ` for ${memberName}` : ""} (${years.join(", ")}) ` +
          "by card, bank transfer or USSD.",
        confirmText: "Continue to payment",
      });
      if (!ok) return;
      setPaying(true);
      try {
        const checkout = await client().payForMember(beneficiaryAccountId, years);
        if (checkout.authorization_url) {
          await WebBrowser.openAuthSessionAsync(checkout.authorization_url, PAYMENT_RETURN_URL);
        }
        const confirmed = checkout.primary_membership_id
          ? await client().confirmPayForMember(checkout.primary_membership_id).catch(() => null)
          : null;
        const status = String(confirmed?.status ?? "").toLowerCase();
        if (status === "active") {
          dialog.alert(
            "Payment complete",
            `You've covered ${(confirmed?.years ?? years).join(", ")}` +
              `${memberName ? ` for ${memberName}` : ""}.`,
            undefined,
            { tone: "success" },
          );
          onDone?.();
        } else if (["failed", "abandoned", "cancelled"].includes(status)) {
          dialog.alert("Payment not completed", "The payment wasn't completed. You can try again.");
        } else {
          dialog.alert(
            "Payment pending",
            "We haven't received confirmation yet. The member's subscription will update once it clears.",
          );
        }
      } catch (e) {
        dialog.alert("Couldn't start payment", serverErrorMessage(e) ?? "Please try again in a moment.");
      } finally {
        setPaying(false);
      }
    },
    [paying, onDone],
  );

  return { pay, paying };
}
