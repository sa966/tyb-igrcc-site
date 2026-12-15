import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Image, RefreshControl, ScrollView, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { CalendarCheck, LifeBuoy, MapPin, RotateCw, Wallet as WalletIcon } from "lucide-react-native";
import { Button, Card, Chip, Pressable, Screen, Text, dialog, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import type { Booking, BookingCancellationQuote } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { FlightRoster } from "../../features/booking/flight-roster";
import { dateLabel, dayOfMonth, monthShort } from "../../features/player/home-data";
import { bookingDisplayStatus } from "../../features/booking/status";
import { teeDateParts } from "../../lib/club-time";
import { ErrorState, loadErrorMessage } from "../../components/load-state";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

function errorMessage(err: unknown, fallback: string): string {
  if (err && typeof err === "object") {
    const e = err as { response?: { data?: { message?: string } }; message?: string };
    if (e.response?.data?.message) return e.response.data.message;
  }
  return fallback;
}

export default function BookingDetailScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { profile } = useAuth();
  const [booking, setBooking] = useState<Booking | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [cancelQuote, setCancelQuote] = useState<BookingCancellationQuote | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const fetchData = useCallback(async (isRefresh = false) => {
    if (!id) {
      setLoading(false);
      return;
    }
    if (isRefresh) setRefreshing(true);
    try {
      const list = await client().getMyBookings(undefined, "all");
      const found = list.find((b) => b.id === id) ?? null;
      setLoadError(null);
      setBooking(found);
      const state = found ? bookingDisplayStatus(found).key : null;
      if (state === "confirmed" || state === "awaiting_payment") {
        client()
          .getBookingCancellation(id)
          .then(setCancelQuote)
          .catch(() => setCancelQuote(null));
      } else {
        setCancelQuote(null);
      }
      // Only a paid booking can check in; the QR endpoint 404s otherwise.
      if (state !== "confirmed") {
        setQr(null);
      } else if (found?.qr_code) {
        setQr(found.qr_code);
      } else if (found) {
        try {
          const res = await client().getBookingQrCode(id);
          if (res.qr_code) setQr(res.qr_code);
        } catch {
          // QR unavailable until the booking payment is confirmed.
        }
      }
    } catch (e) {
      // Keep an already-shown booking on a failed refresh; with nothing
      // shown this becomes an error state (not "Booking not found").
      setLoadError(loadErrorMessage(e));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [id]);

  useEffect(() => {
    let active = true;
    void fetchData().then(() => { active = false; });
    return () => { active = false; };
  }, [fetchData]);
  useAutoRefresh(fetchData);

  const handleRefresh = useCallback(() => { void fetchData(true); }, [fetchData]);

  const display = booking ? bookingDisplayStatus(booking) : null;
  const confirmed = display?.key === "confirmed";
  const teeParts = teeDateParts(booking?.tee_date);
  const refundAmount = booking?.refund_amount != null ? Number(booking.refund_amount) : 0;

  /** Confirmation copy for a cancellation quote; `forfeits` = paid but no
   *  longer refundable, which the API only accepts with accept_no_refund. */
  function confirmCancel(q: BookingCancellationQuote, changed = false): Promise<boolean> {
    const hours = q.free_cancellation_hours;
    const refundable = q.refund_eligible;
    const forfeits = q.is_paid && !refundable;
    const lead = changed ? "The refund terms have changed since you opened this booking. " : "";
    return dialog.confirm({
      title: "Cancel this booking?",
      message:
        lead +
        (refundable
          ? `${formatNaira(q.refundable_amount)} will be refunded to your TYB Wallet straight away.`
          : forfeits
            ? `Your tee time is less than ${hours}h away, so this cancellation isn't refundable. Cancel anyway?`
            : "Your seats will be released."),
      confirmText: forfeits ? "Cancel without refund" : "Cancel booking",
      cancelText: "Keep booking",
      destructive: true,
    });
  }

  async function cancelBooking() {
    if (!id || !cancelQuote) return;
    setCancelling(true);
    try {
      // Re-check the refund terms right before confirming: the quote loaded
      // with the screen can be stale (the free-cancellation window may have
      // closed while it was open).
      let quote: BookingCancellationQuote;
      try {
        quote = await client().getBookingCancellation(id);
        setCancelQuote(quote);
      } catch (err) {
        dialog.alert("Couldn't cancel", errorMessage(err, "Couldn't check the refund terms. Please try again."), undefined, { tone: "danger" });
        return;
      }
      if (!quote.can_cancel) {
        dialog.alert("Can't cancel", quote.policy_text || "This booking can no longer be cancelled.", undefined, { tone: "danger" });
        return;
      }
      if (!(await confirmCancel(quote))) return;

      const send = (q: BookingCancellationQuote) =>
        client().cancelBooking(id, "Cancelled by golfer", q.is_paid && !q.refund_eligible ? { accept_no_refund: true } : undefined);
      let result: Awaited<ReturnType<typeof send>>;
      try {
        result = await send(quote);
      } catch (err) {
        if ((err as { response?: { status?: number } })?.response?.status !== 409) throw err;
        // 409: the refund window closed between the check and the cancel —
        // re-quote and ask again with the correct (no-refund) terms.
        quote = await client().getBookingCancellation(id);
        setCancelQuote(quote);
        if (!quote.can_cancel) {
          dialog.alert("Can't cancel", quote.policy_text || "This booking can no longer be cancelled.", undefined, { tone: "danger" });
          return;
        }
        if (!(await confirmCancel(quote, true))) return;
        result = await send(quote);
      }
      const forfeits = quote.is_paid && !quote.refund_eligible;
      dialog.alert(
        "Booking cancelled",
        result?.refunded
          ? `${formatNaira(result.refund_amount)} has been refunded to your TYB Wallet.`
          : forfeits
            ? "Your booking was cancelled. No refund applies within the cancellation window."
            : "Your booking was cancelled.",
        undefined,
        { tone: "success" },
      );
      await fetchData(true);
    } catch (err) {
      dialog.alert("Couldn't cancel", errorMessage(err, "Please try again or contact the club."), undefined, { tone: "danger" });
    } finally {
      setCancelling(false);
    }
  }

  return (
    <Screen>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton arrow onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Booking details</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <ScrollView contentContainerStyle={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl3 }} refreshControl={<RefreshControl refreshing={refreshing} onRefresh={handleRefresh} tintColor={semantic.colors.brand} />}>
        {loading ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <ActivityIndicator color={semantic.colors.brand} />
            <Text variant="body" tone="textMuted">Loading booking…</Text>
          </View>
        ) : !booking && loadError ? (
          <ErrorState
            title="Couldn't load this booking"
            message={loadError}
            onRetry={() => {
              setLoading(true);
              void fetchData();
            }}
          />
        ) : !booking ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <CalendarCheck size={24} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <Text variant="body" tone="textMuted">Booking not found</Text>
            <Pressable accessibilityRole="button" onPress={() => router.push("/player/bookings")}>
              <Text variant="body" tone="brandStrong" style={{ fontWeight: "700" }}>Back to bookings</Text>
            </Pressable>
          </View>
        ) : (
          <>
            <Card tone="brand">
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                <View style={{ width: 52, borderRadius: radius.xl, backgroundColor: "rgba(255,255,255,0.12)", paddingVertical: spacing.smd, alignItems: "center" }}>
                  <Text font="display" style={{ fontSize: 16, fontWeight: "800", color: semantic.colors.textInverse }}>{teeParts ? teeParts.day : dayOfMonth(booking.booking_date)}</Text>
                  <Text variant="meta" style={{ color: "rgba(255,255,255,0.7)", textTransform: "uppercase" }}>{teeParts ? teeParts.month : monthShort(booking.booking_date)}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                    <MapPin size={14} strokeWidth={2.4} color="rgba(255,255,255,0.7)" />
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.textInverse }}>{booking.name ?? "Tee time"}</Text>
                  </View>
                  <Text variant="caption" style={{ color: "rgba(255,255,255,0.7)", marginTop: 2 }}>
                    {dateLabel(booking.tee_date ?? booking.booking_date)} · {booking.tee_time?.slice(0, 5) ?? "—"} · {booking.players_count} {booking.players_count === 1 ? "player" : "players"}
                  </Text>
                </View>
              </View>
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderTopWidth: 1, borderTopColor: "rgba(255,255,255,0.12)", marginTop: spacing.lgx, paddingTop: spacing.lgx }}>
                <Text variant="body" style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>{formatNaira(booking.total_price)}</Text>
                {display ? <Chip tone={display.tone} label={display.label} /> : null}
              </View>
            </Card>

            {display?.key === "confirmed" || display?.key === "awaiting_payment" ? (
            <View>
              <Text variant="label" style={{ color: semantic.colors.text, fontSize: 15 }}>Check-in QR</Text>
              <Text variant="meta" tone="textMuted" style={{ marginTop: 2, lineHeight: 16 }}>
                Show this to the starter when you arrive to check in.
              </Text>
              <View style={{ marginTop: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.xl3, alignItems: "center", gap: spacing.lgx }}>
                {confirmed && qr ? (
                  <>
                    <View style={{ width: 220, height: 220, borderRadius: radius.lg, backgroundColor: "#fff", padding: spacing.mdg }}>
                      <Image source={{ uri: qr }} style={{ width: "100%", height: "100%" }} resizeMode="contain" />
                    </View>
                    <Text variant="meta" tone="textMuted" style={{ textAlign: "center" }}>{booking.booking_reference}</Text>
                  </>
                ) : (
                  <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.mdg }}>
                    <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                      <CalendarCheck size={24} strokeWidth={2.4} color={semantic.colors.textMuted} />
                    </View>
                    <Text variant="body" tone="textMuted" style={{ textAlign: "center", maxWidth: 260 }}>
                      {confirmed ? "Your QR code is being generated." : "Awaiting payment — your QR code appears once your payment is confirmed."}
                    </Text>
                    {confirmed && !qr ? (
                      <Pressable accessibilityRole="button" onPress={handleRefresh} style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, paddingHorizontal: spacing.lgx, paddingVertical: spacing.smd, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft }}>
                        <RotateCw size={14} strokeWidth={2.4} color={semantic.colors.brand} />
                        <Text variant="meta" style={{ fontWeight: "700", color: semantic.colors.brand }}>Refresh</Text>
                      </Pressable>
                    ) : null}
                  </View>
                )}
              </View>
            </View>
            ) : display?.key === "expired" ? (
              <View style={{ flexDirection: "row", gap: spacing.mdg, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, padding: spacing.lgx }}>
                <CalendarCheck size={18} strokeWidth={2.4} color={semantic.colors.textMuted} />
                <View style={{ flex: 1 }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Booking expired</Text>
                  <Text variant="caption" tone="textMuted" style={{ marginTop: 2, lineHeight: 16 }}>
                    {refundAmount > 0
                      ? `Payment wasn't completed in time, so these seats were released. ${formatNaira(refundAmount)} was refunded to your wallet.`
                      : "Payment wasn't completed in time, so these seats were released."}
                  </Text>
                </View>
              </View>
            ) : null}

            {display?.key === "cancelled" ? (
              <View style={{ flexDirection: "row", gap: spacing.mdg, borderRadius: radius.xl, backgroundColor: refundAmount > 0 ? semantic.colors.brandSoft : semantic.colors.surfaceMuted, padding: spacing.lgx }}>
                <WalletIcon size={18} strokeWidth={2.4} color={refundAmount > 0 ? semantic.colors.brand : semantic.colors.textMuted} />
                <View style={{ flex: 1 }}>
                  <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                    {refundAmount > 0 ? `${formatNaira(refundAmount)} refunded to your wallet` : "Booking cancelled"}
                  </Text>
                  {booking.cancellation_reason ? (
                    <Text variant="caption" tone="textMuted" style={{ marginTop: 2, lineHeight: 16 }}>{booking.cancellation_reason}</Text>
                  ) : null}
                </View>
              </View>
            ) : null}

            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", padding: spacing.lgx }}>
                <Text variant="body" tone="textMuted">Green fee</Text>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{formatNaira(booking.total_price)}</Text>
              </View>
              <View style={{ flexDirection: "row", justifyContent: "space-between", padding: spacing.lgx, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight }}>
                <Text variant="body" tone="textMuted">Booking reference</Text>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{booking.booking_reference}</Text>
              </View>
              <View style={{ flexDirection: "row", justifyContent: "space-between", padding: spacing.lgx, borderTopWidth: 1, borderTopColor: semantic.colors.borderLight }}>
                <Text variant="body" tone="textMuted">Players</Text>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{booking.players_count}</Text>
              </View>
            </View>

            <FlightRoster teeTimeId={booking.tee_time_id} selfAccountId={profile?.id} />

            {cancelQuote && (display?.key === "confirmed" || display?.key === "awaiting_payment") ? (
              <View style={{ gap: spacing.mdg }}>
                <Text variant="meta" tone="textMuted" style={{ lineHeight: 16 }}>
                  {cancelQuote.can_cancel
                    ? cancelQuote.refund_eligible
                      ? `Free cancellation until ${cancelQuote.free_cancellation_hours}h before tee time — ${formatNaira(cancelQuote.refundable_amount)} back to your wallet.`
                      : cancelQuote.is_paid
                        ? `Less than ${cancelQuote.free_cancellation_hours}h to tee time — cancelling now isn't refundable. Contact the club if something has come up.`
                        : "You can cancel this booking; nothing has been charged."
                    : cancelQuote.blocked_reason === "checked_in"
                      ? "You've checked in, so this booking can no longer be cancelled."
                      : "This tee time has started, so it can no longer be cancelled."}
                </Text>
                {cancelQuote.can_cancel ? (
                  <Button tone="outline" label="Cancel booking" loading={cancelling} disabled={cancelling} onPress={cancelBooking} />
                ) : null}
              </View>
            ) : null}

            <Pressable
              accessibilityRole="button"
              onPress={() => {
                const refundable = display?.key === "confirmed" || display?.key === "cancelled";
                const q = new URLSearchParams({ booking_id: booking.id, category: refundable ? "refund" : "booking" });
                if (booking.payment_id) q.set("payment_id", booking.payment_id);
                router.push(`/player/support-new?${q.toString()}` as never);
              }}
              style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.smd, paddingVertical: spacing.mdg }}
            >
              <LifeBuoy size={14} strokeWidth={2.4} color={semantic.colors.textMuted} />
              <Text variant="meta" tone="textMuted" style={{ fontWeight: "700" }}>
                {display?.key === "confirmed" || display?.key === "cancelled" ? "Report a problem / Request a refund" : "Report a problem"}
              </Text>
            </Pressable>
          </>
        )}
      </ScrollView>
    </Screen>
  );
}
