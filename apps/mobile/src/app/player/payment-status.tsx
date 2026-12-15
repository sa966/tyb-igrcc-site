import React, { useEffect, useRef, useState } from "react";
import { Animated, Easing, View } from "react-native";
import { router } from "expo-router";
import * as Clipboard from "expo-clipboard";
import { AlertTriangle, Check, Copy, Loader, Wallet as WalletIcon, X } from "lucide-react-native";
import { BottomAction, Button, Chip, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import { client } from "../../lib/client";
import { getPendingBooking, restorePendingBooking, setPendingBooking } from "../../features/booking/store";
import { watchPushTeeCountdown } from "../../lib/watch-relay";
import { formatClubClock } from "../../lib/club-time";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

type Phase = "pending" | "verifying" | "confirmed" | "failed" | "refunded" | "refund_pending";

const steps: { id: Exclude<Phase, "failed" | "refunded" | "refund_pending">; label: string; detail: string }[] = [
  { id: "pending", label: "Payment initiated", detail: "Transfer of the green fee to TYB Golf" },
  { id: "verifying", label: "Verifying with the club", detail: "Usually takes a few seconds" },
  { id: "confirmed", label: "Booking confirmed", detail: "Tee time locked and receipt issued" },
];

/** Why a payment ended without a booking — drives the failure copy so an
 *  abandoned or expired checkout isn't described as a bank decline. */
type FailReason = "declined" | "abandoned" | "expired" | "missing";

function failReasonFor(status: string | null | undefined): FailReason | null {
  switch ((status ?? "").toLowerCase()) {
    case "failed":
    case "declined":
      return "declined";
    case "abandoned":
      return "abandoned";
    case "expired":
    case "cancelled":
      return "expired";
    default:
      return null;
  }
}

const FAIL_COPY: Record<FailReason, { body: string; step: string }> = {
  declined: {
    body: "The payment didn't go through — it was declined or failed at the provider. You can retry or pay at the pro shop.",
    step: "Payment declined or failed",
  },
  abandoned: {
    body: "The payment wasn't completed — checkout was closed before paying. You can retry or pay at the pro shop.",
    step: "Payment not completed",
  },
  expired: {
    body: "The time to pay for this booking ran out, so the tee time was released. Book again to pick a time.",
    step: "Payment window expired",
  },
  missing: {
    body: "We couldn't find this payment. You can retry or pay at the pro shop.",
    step: "Payment reference not found",
  },
};

const order: Exclude<Phase, "failed" | "refunded" | "refund_pending">[] = ["pending", "verifying", "confirmed"];

export default function PaymentStatusScreen() {
  const [phase, setPhase] = useState<Phase>("verifying");
  const [copied, setCopied] = useState(false);
  const [pollKey, setPollKey] = useState(0);
  const [checking, setChecking] = useState(false);
  const [failReason, setFailReason] = useState<FailReason>("declined");
  // Polling gave up without a final answer — the payment is still pending.
  const [stalled, setStalled] = useState(false);
  // A payment that landed after the booking expired and its seats were
  // taken is refunded straight to the golfer's wallet by the server.
  const [refundMessage, setRefundMessage] = useState<string | null>(null);
  const [refundAmount, setRefundAmount] = useState<number | null>(null);
  // After an app kill mid-checkout the in-memory pending booking is gone;
  // its persisted copy (with the payment reference) lets this screen resume
  // checking that payment instead of sending the golfer to pay again.
  const [pending, setPending] = useState(() => getPendingBooking());
  const [restoring, setRestoring] = useState(() => getPendingBooking() == null);
  const booking = pending?.booking;
  const payment = pending?.payment;
  const bookingId = payment?.booking_id ?? booking?.id;

  // Only an actual wallet payment is "paid from your wallet" — an instantly
  // successful card/Paystack payment is not.
  const isWallet = payment?.provider === "wallet";
  // The booking's hold deadline, when the server sent one. Never guessed.
  const paymentExpiresAt =
    payment?.payment_expires_at ??
    (booking as { payment_expires_at?: string | null } | undefined)?.payment_expires_at ??
    null;

  // When the failure became known — the hold time is only shown if the
  // server's deadline was still ahead at that moment. Never guessed.
  const [failedAtMs, setFailedAtMs] = useState<number | null>(null);

  function fail(reason: FailReason) {
    setFailReason(reason);
    setFailedAtMs(Date.now());
    setPhase("failed");
  }

  useEffect(() => {
    if (!restoring) return;
    let active = true;
    void restorePendingBooking().then((restored) => {
      if (!active) return;
      if (restored) setPending(restored);
      setRestoring(false);
    });
    return () => {
      active = false;
    };
  }, [restoring]);

  useEffect(() => {
    if (!pending && !restoring) router.replace("/player/bookings");
  }, [pending, restoring]);

  // Actively verifies with the payment provider (not just a status read) —
  // deep-linking back into the app already means the transfer likely
  // completed, so this runs immediately on arrival instead of waiting for
  // the user to tap a button. The button below stays as a manual re-check
  // for the edge case where this first attempt doesn't land.
  async function verifyPayment(): Promise<boolean> {
    const id = payment?.booking_id ?? booking?.id;
    if (!id) {
      fail("missing");
      return true;
    }
    try {
      const res = await client().confirmBookingPayment(id, "paystack", {});
      if (res?.status === "success") {
        setPhase("confirmed");
        return true;
      }
      if (res?.status === "refunded" || res?.status === "refund_pending") {
        setRefundMessage(res.message ?? null);
        setRefundAmount(res.refund_amount ?? null);
        setPhase(res.status);
        return true;
      }
    } catch {
      // Provider not ready to confirm yet — background polling below covers it.
    }
    return false;
  }

  // Coming back from the bank app / pulling down re-checks a payment still in flight.
  async function recheck() {
    if (phase !== "pending" && phase !== "verifying") return;
    const done = await verifyPayment();
    if (!done) setPollKey((k) => k + 1);
  }
  useAutoRefresh(recheck);

  useEffect(() => {
    if (!pending) return; // still restoring
    if (payment?.status === "success") {
      setPhase("confirmed");
      return;
    }
    if (payment?.status === "failed") {
      fail("declined");
      return;
    }
    void verifyPayment();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pollKey, pending]);

  useEffect(() => {
    if (!pending) return; // still restoring
    if (payment?.status === "success") {
      setPhase("confirmed");
      return;
    }
    // Setters only (stable), so the effect's deps stay accurate.
    const failWith = (reason: FailReason) => {
      setFailReason(reason);
      setFailedAtMs(Date.now());
      setPhase("failed");
    };
    if (payment?.status === "failed") {
      failWith("declined");
      return;
    }
    setStalled(false);
    let attempts = 0;
    const timer = setInterval(async () => {
      attempts += 1;
      const ref = payment?.payment_reference ?? booking?.id;
      if (!ref) {
        failWith("missing");
        clearInterval(timer);
        return;
      }
      try {
        const res = await client().paymentStatus(ref);
        if (res.status === "success") {
          setPhase("confirmed");
          clearInterval(timer);
        } else if (res.status === "refunded" || res.status === "partially_refunded") {
          setPhase("refunded");
          clearInterval(timer);
        } else if (res.status === "refund_pending") {
          setPhase("refund_pending");
          clearInterval(timer);
        } else if (failReasonFor(res.status)) {
          failWith(failReasonFor(res.status) as FailReason);
          clearInterval(timer);
        } else if (attempts >= 90) {
          setPhase("verifying");
          setStalled(true);
          clearInterval(timer);
        }
      } catch {
        if (attempts >= 90) {
          setStalled(true);
          clearInterval(timer);
        }
      }
    }, 4000);
    return () => clearInterval(timer);
  }, [pending, booking, payment, pollKey]);

  useEffect(() => {
    if (phase !== "confirmed") return;
    if (!pending) return;
    const bookingId = payment?.booking_id ?? booking?.id ?? pending.slot.id;
    watchPushTeeCountdown({
      bookingId,
      title: pending.slot.name ?? "Tee time",
      teeDate: pending.slot.date,
      teeTime: pending.slot.start_time,
    });
  }, [phase, booking, payment, pending]);

  const spin = useRef(new Animated.Value(0)).current;
  const spinning = phase === "pending" || phase === "verifying";
  useEffect(() => {
    if (!spinning) return;
    spin.setValue(0);
    const anim = Animated.loop(
      Animated.timing(spin, { toValue: 1, duration: 900, easing: Easing.linear, useNativeDriver: true }),
    );
    anim.start();
    return () => anim.stop();
  }, [spinning, spin]);
  const spinDeg = spin.interpolate({ inputRange: [0, 1], outputRange: ["0deg", "360deg"] });

  if (!pending) return null;

  const failed = phase === "failed";
  const refunded = phase === "refunded";
  const refundPending = phase === "refund_pending";
  const refundOutcome = refunded || refundPending;
  const activeIndex = failed || refundOutcome ? 1 : order.indexOf(phase as (typeof order)[number]);
  // The server-priced total (per-seat member/non-member rates), not the
  // slot's headline per-player price.
  const total = payment?.total_amount ?? (pending ? (pending.slot.price ?? 0) * pending.players : 0);
  const ref = payment?.payment_reference ?? booking?.id ?? "—";

  async function copyRef() {
    await Clipboard.setStringAsync(ref);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  const walletConfirmed = isWallet && phase === "confirmed";
  const holdUntil =
    paymentExpiresAt && failedAtMs != null && new Date(paymentExpiresAt).getTime() > failedAtMs
      ? formatClubClock(paymentExpiresAt)
      : null;
  const provider = payment?.provider?.toLowerCase();
  const methodLabel = isWallet
    ? "TYB Wallet"
    : !provider || provider === "paystack"
      ? "Paystack"
      : provider.charAt(0).toUpperCase() + provider.slice(1);
  const failedHint =
    failReason === "expired"
      ? "The payment window has closed for this booking."
      : holdUntil
        ? `Your tee time is held until ${holdUntil}. Retry before then to keep it.`
        : "Retry the payment, or pay at the pro shop.";

  return (
    <Screen
      onRefresh={recheck}
      footer={
        <BottomAction
          hint={
            failed
              ? failedHint
              : refunded
                ? "Your money is back in your TYB Wallet — use it to book another tee time."
                : refundPending
                  ? "The club has been notified and will refund you."
                  : walletConfirmed
                ? "Your tee time is confirmed."
                : phase === "confirmed"
                  ? "Your tee time is confirmed."
                  : stalled
                  ? "Still pending with the payment provider. If you paid, it will confirm on its own. You can also check again below."
                  : "Checking your payment. Taking a while? Check again below."
          }
        >
          {refundOutcome ? (
            <Button
              label="Book another tee time"
              onPress={() => {
                setPendingBooking(null);
                router.replace("/player/book");
              }}
            />
          ) : failed && failReason === "expired" ? (
            <Button
              label="Book another tee time"
              onPress={() => {
                setPendingBooking(null);
                router.replace("/player/book");
              }}
            />
          ) : failed ? (
            <Button
              label="Retry payment"
              onPress={() => {
                // The failed booking/payment is finished with — drop it so
                // the summary offers a fresh payment, not a status check.
                if (pending) {
                  setPendingBooking({ slot: pending.slot, players: pending.players, playerDetails: pending.playerDetails });
                }
                router.replace("/player/book-summary");
              }}
            />
          ) : walletConfirmed || phase === "confirmed" ? (
            <Button label="View booking" onPress={() => bookingId ? router.replace({ pathname: "/player/booking-detail", params: { id: bookingId } }) : router.replace("/player")} />
          ) : (
            <Button
              tone="outline"
              label="Check again"
              loading={checking}
              onPress={async () => {
                setChecking(true);
                try {
                  const done = await verifyPayment();
                  if (!done) setPollKey((k) => k + 1);
                } finally {
                  setChecking(false);
                }
              }}
            />
          )}
        </BottomAction>
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, alignItems: "center" }}>
        <View
          style={{
            width: 64,
            height: 64,
            borderRadius: radius.full,
            backgroundColor: failed ? semantic.colors.dangerSoft : phase === "confirmed" || refundOutcome ? semantic.colors.brandSoft : semantic.colors.accentSoft,
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {refundOutcome ? (
            <WalletIcon size={30} strokeWidth={2.6} color={semantic.colors.brand} />
          ) : failed ? (
            <X size={32} strokeWidth={3} color={semantic.colors.danger} />
          ) : phase === "confirmed" ? (
            <Check size={32} strokeWidth={3} color={semantic.colors.brand} />
          ) : (
            <Animated.View style={{ transform: [{ rotate: spinDeg }] }}>
              <Loader size={32} strokeWidth={2.6} color={semantic.colors.accentStrong} />
            </Animated.View>
          )}
        </View>
        <Text variant="display" style={{ fontSize: 22, marginTop: spacing.lgx, color: semantic.colors.text, textAlign: "center" }}>
          {refunded
            ? "Refunded to your wallet"
            : refundPending
              ? "Tee time no longer available"
              : failed
            ? failReason === "expired"
              ? "Payment window expired"
              : failReason === "abandoned"
                ? "Payment not completed"
                : "Payment failed"
            : walletConfirmed
              ? "You're confirmed"
              : phase === "confirmed"
                ? "You're confirmed"
                : stalled
                  ? "Payment still pending"
                  : "Verifying your payment"}
        </Text>
        <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd, maxWidth: 250, textAlign: "center", lineHeight: 20 }}>
          {refunded
            ? refundMessage ??
              `Your payment arrived after this booking expired and the tee time was taken, so ${formatNaira(refundAmount ?? total)} was refunded to your TYB Wallet.`
            : refundPending
              ? refundMessage ?? "We received your payment, but the tee time is no longer available. The club will refund you."
              : failed
            ? FAIL_COPY[failReason].body
            : walletConfirmed
              ? "Paid from your TYB Wallet."
              : phase === "confirmed"
                ? `${pending?.slot.name ?? "Golf Course"} · ${pending?.slot.start_time.slice(0, 5)}`
                : "Keep this screen open, or leave — we'll notify you either way."}
        </Text>

        {walletConfirmed || refundOutcome ? null : (
          <View style={{ alignSelf: "stretch", marginTop: spacing.xl5 }}>
            {steps.map((s, i) => {
              const done = i < activeIndex;
              const current = i === activeIndex;
              const errored = failed && current;
              const last = i === steps.length - 1;
              const circleBg = errored ? semantic.colors.danger : done ? semantic.colors.brand : current ? semantic.colors.accent : semantic.colors.surface;
              const circleBorder = errored ? semantic.colors.danger : done ? semantic.colors.brand : current ? semantic.colors.accent : semantic.colors.borderLight;
              return (
                <View key={s.id} style={{ flexDirection: "row", gap: spacing.lgx }}>
                  <View style={{ alignItems: "center" }}>
                    <View style={{ width: 28, height: 28, borderRadius: radius.full, borderWidth: 2, borderColor: circleBorder, backgroundColor: circleBg, alignItems: "center", justifyContent: "center" }}>
                      {errored ? (
                        <AlertTriangle size={14} strokeWidth={3} color={semantic.colors.textInverse} />
                      ) : done ? (
                        <Check size={14} strokeWidth={3.5} color={semantic.colors.textInverse} />
                      ) : (
                        <Text variant="caption" font="display" style={{ fontWeight: "800", color: current ? semantic.colors.accentStrong : semantic.colors.textMuted }}>
                          {i + 1}
                        </Text>
                      )}
                    </View>
                    {!last ? <View style={{ width: 2, flex: 1, minHeight: 34, backgroundColor: done ? semantic.colors.brand : semantic.colors.borderLight }} /> : null}
                  </View>
                  <View style={{ paddingBottom: last ? 0 : spacing.xl }}>
                    <Text variant="body" style={{ fontWeight: "700", color: errored ? semantic.colors.danger : done || current ? semantic.colors.text : semantic.colors.textMuted }}>
                      {errored ? "Payment not confirmed" : s.label}
                    </Text>
                    <Text variant="meta" tone="textMuted" style={{ marginTop: 2, lineHeight: 16 }}>
                      {errored ? FAIL_COPY[failReason].step : s.detail}
                    </Text>
                    {current && !failed ? (
                      <Chip tone="accent" label="In progress" style={{ marginTop: spacing.smd }} />
                    ) : null}
                  </View>
                </View>
              );
            })}
          </View>
        )}

        <View style={{ alignSelf: "stretch", marginTop: spacing.xl, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
            <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1, fontWeight: "700" }}>Reference</Text>
            <Text variant="caption" tone="brandStrong" style={{ fontWeight: "700" }} onPress={copyRef}>
              {copied ? "Copied ✓" : "Copy"} <Copy size={12} strokeWidth={2.8} />
            </Text>
          </View>
          <Text font="display" style={{ fontSize: 16, fontWeight: "800", color: semantic.colors.text, marginTop: spacing.smd }}>{ref}</Text>
          <View style={{ flexDirection: "row", gap: spacing.xl, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight, marginTop: spacing.mdg, paddingTop: spacing.mdg }}>
            <View style={{ flex: 1 }}>
              <Text variant="caption" tone="textMuted">Amount</Text>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{formatNaira(total)}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text variant="caption" tone="textMuted">Method</Text>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{methodLabel}</Text>
            </View>
          </View>
        </View>
      </View>
    </Screen>
  );
}
