import { FlightPlayerRow } from "../../features/booking/flight-roster";
import React, { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Keyboard, View } from "react-native";
import { BottomSheetBackdrop, BottomSheetModal, BottomSheetModalProvider, BottomSheetScrollView, BottomSheetTextInput, type BottomSheetBackdropProps } from "@gorhom/bottom-sheet";
import { router } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { ArrowLeft, Check, ChevronRight, CreditCard, Search, ShieldCheck, UserPlus, Wallet as WalletIcon, X } from "lucide-react-native";
import { Avatar, BottomAction, Button, IconButton, Pressable, Screen, Text, dialog } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Account, BookingPlayerInput, BookTeeTimePayload, SeatPrice, TeeTimeFlightPlayer, TeeTimeQuote } from "@tyb/schema";
import { formatNaira } from "@tyb/config";
import { client } from "../../lib/client";
import { blockIfUnavailable } from "../../lib/feature-flags";
import { useAuth } from "../../lib/auth-context";
import { getPendingBooking, hasPendingPayment, setPendingBooking } from "../../features/booking/store";
import { ladiesMorningErrorMessage } from "../../lib/errors";
import { slotBand } from "../../lib/gender";
import { PAYMENT_RETURN_URL } from "../../lib/payment-return";

type PayMethod = "paystack" | "wallet";

function extractErrorMessage(err: unknown, fallback: string): string {
  if (err && typeof err === "object") {
    const axiosErr = err as { response?: { data?: { message?: string } }; message?: string };
    if (axiosErr.response?.data?.message) return axiosErr.response.data.message;
    if (axiosErr.message) return axiosErr.message;
  }
  return fallback;
}

type AddedPlayer = { entry: BookingPlayerInput; name: string };

export default function BookingSummaryScreen() {
  const { profile } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paying, setPaying] = useState(false);
  /** The method the golfer explicitly picked (null = not chosen yet). The
   *  method actually used is derived from it and the current quote below. */
  const [pickedMethod, setPickedMethod] = useState<PayMethod | null>(null);
  const [walletBalance, setWalletBalance] = useState<number | null>(null);
  function pickMethod(m: PayMethod) {
    setPickedMethod(m);
  }
  // Players added here beyond the booker (who is always seat 1). Each is a
  // member (priced at their own rate) or a named guest (non-member rate).
  const [added, setAdded] = useState<AddedPlayer[]>(() =>
    (getPendingBooking()?.playerDetails ?? [])
      .filter((p): p is BookingPlayerInput => Boolean(p))
      .map((entry) => ({ entry, name: entry.name ?? "Player" })),
  );
  const playerDetails = added.map((a) => a.entry);
  /** Index into `added` being edited; `added.length` = adding a new player. */
  const [editingSlot, setEditingSlot] = useState<number | null>(null);
  const [guestsConfirmedWomen, setGuestsConfirmedWomen] = useState(false);
  const mountedRef = useRef(true);
  useEffect(() => () => { mountedRef.current = false; }, []);

  function setPlayerAt(index: number, entry: BookingPlayerInput, name: string) {
    setAdded((prev) => {
      const next = [...prev];
      next[index] = { entry, name };
      return next;
    });
    setEditingSlot(null);
  }

  function removePlayerAt(index: number) {
    setAdded((prev) => prev.filter((_, i) => i !== index));
  }

  useEffect(() => {
    client()
      .getWallet()
      .then((w) => setWalletBalance(w.balance))
      .catch(() => setWalletBalance(null));
  }, []);

  // Who's already booked on this tee time, so the golfer sees their flight
  // before paying. Members show their membership ID; guests are flagged.
  const [flight, setFlight] = useState<TeeTimeFlightPlayer[]>([]);
  useEffect(() => {
    const slotId = getPendingBooking()?.slot.id;
    if (!slotId) return;
    let active = true;
    client()
      .getTeeTimeFlight(slotId)
      .then((list) => active && setFlight(Array.isArray(list) ? list : []))
      .catch(() => active && setFlight([]));
    return () => {
      active = false;
    };
  }, []);

  const pending = getPendingBooking();
  useEffect(() => {
    if (!pending) router.replace("/player/book");
  }, [pending]);

  // Per-seat price from the server (the same computation the booking
  // charges): members at the member rate, guests at the non-member rate.
  // Re-quoted whenever a player is added or removed.
  const quoteSlotId = pending?.slot.id;
  const quotePlayers = 1 + added.length;
  const memberIdsKey = playerDetails
    .map((p) => p?.account_id)
    .filter((id): id is string => Boolean(id))
    .join(",");
  const [quoteAttempt, setQuoteAttempt] = useState(0);
  // Each result is tagged with the request it answers, so a quote for a
  // previous player selection is never shown (or charged) as current.
  const quoteKey = `${quoteSlotId ?? ""}|${quotePlayers}|${memberIdsKey}|${quoteAttempt}`;
  const [quoteResult, setQuoteResult] = useState<{ key: string; quote: TeeTimeQuote | null; error: string | null } | null>(null);
  useEffect(() => {
    if (!quoteSlotId) return;
    let active = true;
    client()
      .getTeeTimeQuote(quoteSlotId, quotePlayers, memberIdsKey ? memberIdsKey.split(",") : [])
      .then((q) => {
        if (active) setQuoteResult({ key: quoteKey, quote: q, error: null });
      })
      .catch((err) => {
        if (active) setQuoteResult({ key: quoteKey, quote: null, error: extractErrorMessage(err, "Couldn't price this booking.") });
      });
    return () => {
      active = false;
    };
  }, [quoteSlotId, quotePlayers, memberIdsKey, quoteKey]);
  const quoteCurrent = quoteResult?.key === quoteKey ? quoteResult : null;
  const quoteLoading = quoteCurrent == null;
  const quote = quoteCurrent?.quote ?? null;
  const quoteError = quoteCurrent?.error ?? null;

  // The payment method follows the quoted total: the wallet is only usable
  // while it covers the current quote (falling back to Paystack when a
  // re-quote pushes the total above the balance), and is pre-selected when
  // it covers it and the golfer hasn't chosen.
  const walletCovers = walletBalance != null && quote != null && walletBalance >= quote.total;
  const method: PayMethod = walletCovers ? (pickedMethod ?? "wallet") : "paystack";

  if (!pending) return null;
  const { slot } = pending;
  const players = quotePlayers;
  // Seats left on this tee time (the booker's included), at most a four-ball.
  const maxPlayers = Math.max(1, Math.min(4, slot.capacity - (slot.booked ?? 0)));
  // Only the server quote is ever shown as the charge; while it is loading
  // or failed there is no total and Pay is disabled.
  const quoteReady = quote != null && !quoteLoading;
  const total = quote?.total ?? null;
  const totalLabel = quoteReady && total != null ? formatNaira(total) : quoteLoading ? "…" : "—";
  const freeCancelHours = quote?.cancellation_policy?.free_cancellation_hours ?? 24;

  /** The quoted seat for row `i` (0 = the booker). */
  function seatFor(i: number): SeatPrice | undefined {
    if (!quote) return undefined;
    if (i === 0) return quote.seats[0];
    const entry = playerDetails[i - 1];
    if (entry?.account_id) return quote.seats.find((s) => s.account_id === entry.account_id);
    return quote.non_member_price != null
      ? { position: i + 1, kind: "guest", price_tier: "non_member", price: quote.non_member_price }
      : undefined;
  }

  function seatCaption(seat: SeatPrice | undefined): string | null {
    if (!seat) return null;
    const label = seat.price_tier === "member" ? "Member rate" : seat.price_tier === "override" ? "Special rate" : "Non-member rate";
    return `${label} · ${formatNaira(seat.price)}`;
  }

  const tierRows = quote
    ? (["member", "non_member", "override"] as const)
        .map((tier) => {
          const seats = quote.seats.filter((s) => s.price_tier === tier);
          return {
            tier,
            count: seats.length,
            sum: seats.reduce((acc, s) => acc + s.price, 0),
            label: tier === "member" ? "Member green fee" : tier === "override" ? "Special-rate green fee" : "Non-member green fee",
          };
        })
        .filter((row) => row.count > 0)
    : [];
  const walletCoversTotal = walletBalance != null && total != null && walletBalance >= total;
  // A booking/payment already exists for this selection (e.g. the golfer
  // came back from the Paystack browser): paying again would create a
  // second booking, so the only action is to check the existing one.
  const alreadyBooked = hasPendingPayment(pending);
  // Ladies' morning: guests have no account to check, so the booker vouches
  // for them.
  const band = slotBand(slot);
  const hasGuests = playerDetails.some((p) => !p.account_id);
  const needsGuestConfirm = band.womenOnly && hasGuests;
  const guestConfirmMissing = needsGuestConfirm && !guestsConfirmedWomen;
  // A golfer can't hold two places in one tee time (e.g. they already booked
  // it themselves): the quote names them, and Pay stays off until removed.
  const doubleBooked = quote?.already_booked ?? [];
  const doubleBookedIds = new Set(doubleBooked.map((p) => p.account_id));
  const youAreBooked = profile?.id ? doubleBookedIds.has(profile.id) : false;
  const othersBooked = doubleBooked.filter((p) => p.account_id !== profile?.id).map((p) => p.name);

  function checkPaymentStatus() {
    router.replace("/player/payment-status");
  }

  async function confirmAndPay() {
    if (!pending) return;
    if (!quoteReady) return;
    if (guestConfirmMissing) return;
    if (doubleBooked.length > 0) return;
    if (method === "wallet" && !walletCoversTotal) return;
    if (method !== "wallet" && blockIfUnavailable("online_payments")) return;
    if (hasPendingPayment(getPendingBooking())) {
      checkPaymentStatus();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const booked = { ...pending, players, playerDetails };
      const payload: BookTeeTimePayload & { guests_confirmed_women?: boolean } = {
        players_count: players,
        provider: method,
        ...(playerDetails.length ? { players: playerDetails } : {}),
        ...(needsGuestConfirm ? { guests_confirmed_women: true } : {}),
      };
      const result = await client().bookTeeTime(pending.slot.id, payload);
      setBusy(false);
      if (result.authorization_url) {
        setPendingBooking({ ...booked, payment: result });
        setPaying(true);
        const browser = await WebBrowser.openAuthSessionAsync(result.authorization_url, PAYMENT_RETURN_URL);
        setPaying(false);
        if (browser.type !== "success" && result.booking_id) {
          // Closed the payment screen without finishing: give the tee time
          // back straight away rather than holding it until the hold lapses.
          // (The API confirms instead if the payment actually went through.)
          try {
            const outcome = await client().releaseBooking(result.booking_id);
            if (outcome?.released) {
              setPendingBooking(null);
              dialog.alert("Payment not completed", "We've released this tee time so it's free again. You can book it again any time.");
              router.replace("/player/book");
              return;
            }
          } catch {
            // Fall through to the status screen, which keeps checking.
          }
        }
        // A completed payment redirects via tyb://payment?deeplink=..., which
        // apps/mobile/src/app/payment.tsx handles and navigates from — that
        // should win. But openAuthSessionAsync also resolves when the user
        // just closes the browser with no redirect (cancelled/backgrounded),
        // in which case nothing else will ever navigate. This waits a beat
        // for the deep link to land first, then only pushes as a fallback if
        // we're still sitting on this screen (i.e. it never arrived).
        setTimeout(() => {
          if (mountedRef.current) router.replace("/player/payment-status");
        }, 800);
      } else {
        setPendingBooking({ ...booked, payment: result });
        router.replace("/player/payment-status");
      }
    } catch (err) {
      setBusy(false);
      setError(ladiesMorningErrorMessage(err) ?? extractErrorMessage(err, method === "wallet"
        ? "We couldn't complete this booking. Please try again or pay with Paystack."
        : "We couldn't place your booking. Please try again."));
    }
  }

  return (
    <Screen
      footer={
        <BottomAction
          hint={
            doubleBooked.length > 0 && quoteReady
              ? youAreBooked
                ? "You already have a booking for this tee time"
                : "Remove players who are already booked to continue"
              : guestConfirmMissing && quoteReady
              ? "Confirm all your guests are women to continue"
              : quoteReady
              ? `${players} ${players === 1 ? "seat" : "seats"} · priced per player`
              : quoteLoading
                ? "Getting the latest price…"
                : "Price unavailable — retry above"
          }
        >
          {alreadyBooked ? (
            <Button label="Check payment status" disabled={paying} onPress={checkPaymentStatus} />
          ) : (
            <Button
              label={
                !quoteReady
                  ? quoteLoading ? "Getting price…" : "Price unavailable"
                  : method === "wallet" ? `Pay from wallet · ${totalLabel}` : `Pay ${totalLabel}`
              }
              loading={busy || paying}
              disabled={busy || paying || !quoteReady || guestConfirmMissing || doubleBooked.length > 0}
              onPress={confirmAndPay}
            />
          )}
        </BottomAction>
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl }}>
        <IconButton
          icon={ArrowLeft}
          label="Back"
          onPress={() => router.back()}
          background={semantic.colors.surface}
          style={{ borderWidth: 1, borderColor: semantic.colors.borderLight, marginBottom: spacing.xl5 }}
        />

        <Text variant="display" style={{ fontSize: 26, color: semantic.colors.text }}>Confirm booking</Text>
        <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd }}>
          {slot.name ?? "Golf Course"} · {slot.start_time.slice(0, 5)} on {slot.date}
        </Text>
        {band.label ? (
          <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.xs }}>
            {band.label}{band.womenOnly ? " · women only" : ""}
          </Text>
        ) : band.womenOnly ? (
          <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.xs }}>Ladies&apos; morning · women only</Text>
        ) : null}

        {doubleBooked.length > 0 ? (
          <View style={{ marginTop: spacing.xl3, borderRadius: radius.xl, borderLeftWidth: 4, borderLeftColor: semantic.colors.danger, backgroundColor: semantic.colors.dangerSoft, padding: spacing.lgx, gap: spacing.xs }}>
            <Text variant="label" tone="danger">Already booked that day</Text>
            {youAreBooked ? (
              <>
                <Text variant="caption" tone="danger">You already have a booking that day (one booking per player per day).</Text>
                <Pressable accessibilityRole="link" onPress={() => router.push("/player/bookings")}>
                  <Text variant="caption" tone="danger" style={{ fontWeight: "800", textDecorationLine: "underline" }}>Check your bookings</Text>
                </Pressable>
              </>
            ) : null}
            {othersBooked.length > 0 ? (
              <Text variant="caption" tone="danger">
                {othersBooked.join(", ")} {othersBooked.length === 1 ? "already has" : "already have"} a booking that day. Remove them below to continue.
              </Text>
            ) : null}
          </View>
        ) : null}

        <View style={{ marginTop: spacing.xl5, gap: spacing.mdg }}>
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700" }}>
            Players · {players}
          </Text>
          <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg }}>
            <Avatar name={[profile?.first_name, profile?.last_name].filter(Boolean).join(" ") || "You"} source={profile?.avatar_url} size={32} />
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>You</Text>
              <Text variant="caption" tone="textMuted">
                {seatCaption(seatFor(0)) ?? (quoteLoading ? "Getting price…" : "")}
              </Text>
            </View>
          </View>
          {added.map(({ entry, name }, idx) => (
            <Pressable
              key={`${entry.account_id ?? entry.name}-${idx}`}
              accessibilityRole="button"
              onPress={() => setEditingSlot(idx)}
              style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg }}
            >
              <Avatar name={name} size={32} />
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{name}</Text>
                {entry.account_id && doubleBookedIds.has(entry.account_id) ? (
                  <Text variant="caption" tone="danger" style={{ fontWeight: "700" }}>Already booked that day · tap to change</Text>
                ) : (
                  <Text variant="caption" tone="textMuted">
                    {/* The rate is the server's verdict on membership; a picked account isn't necessarily a member. */}
                    {[entry.account_id ? null : "Guest", seatCaption(seatFor(idx + 1)) ?? (quoteLoading ? "Getting price…" : null)].filter(Boolean).join(" · ")}
                  </Text>
                )}
              </View>
              <IconButton icon={X} label={`Remove ${name}`} onPress={() => removePlayerAt(idx)} size={32} background={semantic.colors.surfaceMuted} />
            </Pressable>
          ))}
          {players < maxPlayers && !alreadyBooked ? (
            <Pressable
              accessibilityRole="button"
              onPress={() => setEditingSlot(added.length)}
              style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderStyle: "dashed", borderColor: semantic.colors.borderLight, padding: spacing.mdg }}
            >
              <View style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
                <UserPlus size={14} strokeWidth={2.4} color={semantic.colors.brand} />
              </View>
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.brand }}>Add a player</Text>
                <Text variant="caption" tone="textMuted">Search a member or add a guest · {maxPlayers - players} {maxPlayers - players === 1 ? "seat" : "seats"} left</Text>
              </View>
              <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
            </Pressable>
          ) : null}
        </View>

        {(() => {
          // Everyone already on this tee time, minus the booker (shown above).
          const flightOthers = flight.filter((p) => !p.account_id || p.account_id !== profile?.id);
          if (flightOthers.length === 0) return null;
          return (
            <View style={{ marginTop: spacing.xl5, gap: spacing.mdg }}>
              <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700" }}>
                Already in this flight · {flightOthers.length}
              </Text>
              <Text variant="caption" tone="textMuted" style={{ marginTop: -spacing.xs }}>
                The golfers you&apos;d share this tee time with.
              </Text>
              {flightOthers.map((player, index) => (
                <FlightPlayerRow key={player.account_id ?? `guest-${index}`} player={player} />
              ))}
            </View>
          );
        })()}

        {needsGuestConfirm ? (
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: guestsConfirmedWomen }}
            onPress={() => setGuestsConfirmedWomen((v) => !v)}
            style={{ marginTop: spacing.lgx, flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: guestsConfirmedWomen ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
          >
            <View style={{ width: 22, height: 22, borderRadius: radius.sm, borderWidth: guestsConfirmedWomen ? 0 : 1.5, borderColor: semantic.colors.borderLight, backgroundColor: guestsConfirmedWomen ? semantic.colors.brand : semantic.colors.surface, alignItems: "center", justifyContent: "center" }}>
              {guestsConfirmedWomen ? <Check size={14} strokeWidth={3} color={semantic.colors.textInverse} /> : null}
            </View>
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>All my guests are women</Text>
              <Text variant="caption" tone="textMuted">Ladies&apos; morning is for women only.</Text>
            </View>
          </Pressable>
        ) : null}

        <View style={{ marginTop: spacing.xl5, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, overflow: "hidden" }}>
          {tierRows.length > 0 ? (
            tierRows.map((row, idx) => (
              <View key={row.tier} style={{ flexDirection: "row", justifyContent: "space-between", padding: spacing.lgx, ...(idx > 0 ? { borderTopWidth: 1, borderTopColor: semantic.colors.borderLight } : {}) }}>
                <Text variant="body" tone="textMuted">{row.label} × {row.count}</Text>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{formatNaira(row.sum)}</Text>
              </View>
            ))
          ) : (
            <View style={{ flexDirection: "row", justifyContent: "space-between", padding: spacing.lgx }}>
              <Text variant="body" tone="textMuted">Green fee × {players}</Text>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{totalLabel}</Text>
            </View>
          )}
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", padding: spacing.lgx, backgroundColor: semantic.colors.surfaceMuted }}>
            <Text variant="label" style={{ color: semantic.colors.text }}>Total due</Text>
            <Text font="display" style={{ fontSize: 19, fontWeight: "800", color: semantic.colors.text }}>{totalLabel}</Text>
          </View>
        </View>

        {quoteError && !quoteLoading ? (
          <View style={{ marginTop: spacing.mdg, flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
            <Text variant="caption" tone="danger" style={{ flex: 1 }}>{quoteError}</Text>
            <Button label="Retry" tone="outline" onPress={() => setQuoteAttempt((n) => n + 1)} />
          </View>
        ) : null}

        <View style={{ marginTop: spacing.lgx, flexDirection: "row", gap: spacing.mdg, borderRadius: radius.xl, backgroundColor: semantic.colors.brandSoft, padding: spacing.lgx }}>
          <ShieldCheck size={18} strokeWidth={2.4} color={semantic.colors.brand} />
          <View style={{ flex: 1 }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
              Free cancellation up to {freeCancelHours}h before tee time — refunded to your wallet
            </Text>
            <Text variant="caption" tone="textMuted" style={{ marginTop: 2, lineHeight: 16 }}>
              Cancelling within {freeCancelHours}h of your tee time isn&apos;t refundable unless the club grants a refund.
            </Text>
          </View>
        </View>

        <View style={{ marginTop: spacing.xl5, gap: spacing.mdg }}>
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700" }}>Pay with</Text>

          <Pressable
            accessibilityRole="button"
            onPress={() => pickMethod("paystack")}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: method === "paystack" ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
          >
            <CreditCard size={18} strokeWidth={2.4} color={method === "paystack" ? semantic.colors.brand : semantic.colors.textMuted} />
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Paystack</Text>
              <Text variant="caption" tone="textMuted">Card, transfer or USSD</Text>
            </View>
            <View style={{ width: 16, height: 16, borderRadius: radius.full, borderWidth: method === "paystack" ? 5 : 1, borderColor: method === "paystack" ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
          </Pressable>

          <Pressable
            accessibilityRole="button"
            disabled={!walletCoversTotal}
            onPress={() => walletCoversTotal && pickMethod("wallet")}
            style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: method === "wallet" ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, opacity: walletCoversTotal ? 1 : 0.5 }}
          >
            <WalletIcon size={18} strokeWidth={2.4} color={method === "wallet" ? semantic.colors.brand : semantic.colors.textMuted} />
            <View style={{ flex: 1 }}>
              <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>TYB Wallet</Text>
              <Text variant="caption" tone="textMuted">
                {walletBalance == null
                  ? "Checking balance…"
                  : walletCoversTotal
                    ? `Balance ${formatNaira(walletBalance)} · pays instantly`
                    : `Balance ${formatNaira(walletBalance)} — not enough to cover this`}
              </Text>
            </View>
            <View style={{ width: 16, height: 16, borderRadius: radius.full, borderWidth: method === "wallet" ? 5 : 1, borderColor: method === "wallet" ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
          </Pressable>
        </View>

        {error ? <Text variant="caption" tone="danger" style={{ marginTop: spacing.lgx }}>{error}</Text> : null}
      </View>

      {editingSlot != null ? (
        <PlayerPickerModal
          slot={editingSlot + 1}
          takenAccountIds={[profile?.id, ...playerDetails.map((p) => p.account_id)].filter((id): id is string => Boolean(id))}
          isFilled={editingSlot < added.length}
          onClose={() => setEditingSlot(null)}
          onClear={() => removePlayerAt(editingSlot)}
          onSelectMember={(a) => setPlayerAt(editingSlot, { account_id: a.id }, [a.first_name, a.last_name].filter(Boolean).join(" ") || a.username || "Player")}
          onAddGuest={(name, email) => setPlayerAt(editingSlot, { name, email: email || undefined }, name)}
        />
      ) : null}
    </Screen>
  );
}

function PlayerPickerModal({
  slot,
  takenAccountIds,
  isFilled,
  onClose,
  onClear,
  onSelectMember,
  onAddGuest,
}: {
  slot: number;
  takenAccountIds: string[];
  isFilled: boolean;
  onClose: () => void;
  onClear: () => void;
  onSelectMember: (a: Account) => void;
  onAddGuest: (name: string, email: string) => void;
}) {
  const sheetRef = useRef<BottomSheetModal>(null);
  const [tab, setTab] = useState<"search" | "guest">("search");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Account[]>([]);
  const [searching, setSearching] = useState(false);
  const [guestName, setGuestName] = useState("");
  const [guestEmail, setGuestEmail] = useState("");

  useEffect(() => {
    sheetRef.current?.present();
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      const q = query.trim();
      if (q.length < 2) {
        setResults([]);
        setSearching(false);
        return;
      }
      setSearching(true);
      client()
        .searchAccounts(q)
        .then((res) => setResults(res.data.filter((a) => !takenAccountIds.includes(a.id))))
        .catch(() => setResults([]))
        .finally(() => setSearching(false));
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  return (
    <BottomSheetModalProvider>
      <BottomSheetModal
        ref={sheetRef}
        index={1}
        snapPoints={["45%", "92%"]}
        // Inputs are BottomSheetTextInput so the sheet knows about the
        // keyboard and rises above it instead of being covered.
        keyboardBehavior="extend"
        keyboardBlurBehavior="restore"
        android_keyboardInputMode="adjustResize"
        enablePanDownToClose
        backgroundStyle={{ backgroundColor: semantic.colors.surface, borderTopLeftRadius: radius.xl4, borderTopRightRadius: radius.xl4 }}
        handleIndicatorStyle={{ backgroundColor: semantic.colors.borderLight }}
        backdropComponent={(props: BottomSheetBackdropProps) => (
          <BottomSheetBackdrop {...props} disappearsOnIndex={-1} appearsOnIndex={0} opacity={0.4} pressBehavior="close" />
        )}
        onDismiss={onClose}
      >
        <BottomSheetScrollView
          contentContainerStyle={{ paddingBottom: spacing.xl * 2 }}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: spacing.xl, paddingBottom: spacing.lgx }}>
            <Text variant="label" style={{ color: semantic.colors.text }}>Player {slot + 1}</Text>
            <Pressable accessibilityRole="button" accessibilityLabel="Close" onPress={() => { Keyboard.dismiss(); sheetRef.current?.dismiss(); }} style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
              <X size={16} strokeWidth={2.6} color={semantic.colors.text} />
            </Pressable>
          </View>

          <View style={{ flexDirection: "row", gap: spacing.xs, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, padding: spacing.xs, marginHorizontal: spacing.xl }}>
            {(["search", "guest"] as const).map((t) => (
              <Pressable
                key={t}
                accessibilityRole="button"
                onPress={() => setTab(t)}
                style={{ flex: 1, alignItems: "center", paddingVertical: spacing.mdg, borderRadius: radius.lg, backgroundColor: tab === t ? semantic.colors.surface : "transparent" }}
              >
                <Text variant="meta" style={{ fontWeight: "700", color: tab === t ? semantic.colors.text : semantic.colors.textMuted }}>
                  {t === "search" ? "Search Golfer" : "Add guest"}
                </Text>
              </Pressable>
            ))}
          </View>

          {tab === "search" ? (
            <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lgx, gap: spacing.mdg }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, paddingHorizontal: spacing.lgx, height: 44 }}>
                <Search size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
                <BottomSheetTextInput
                  value={query}
                  onChangeText={setQuery}
                  placeholder="Search by name, TYB ID or username"
                  placeholderTextColor={semantic.colors.textMuted}
                  autoFocus
                  style={{ flex: 1, color: semantic.colors.text }}
                />
              </View>

              {searching ? (
                <ActivityIndicator style={{ marginTop: spacing.lgx }} />
              ) : (
                <View style={{ gap: spacing.smd }}>
                  {results.map((a) => (
                    <Pressable
                      key={a.id}
                      accessibilityRole="button"
                      onPress={() => { onSelectMember(a); sheetRef.current?.dismiss(); }}
                      style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, padding: spacing.mdg }}
                    >
                      <Avatar name={[a.first_name, a.last_name].filter(Boolean).join(" ") || a.username || "Player"} source={a.avatar_url} size={32} />
                      <View style={{ flex: 1 }}>
                        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }} numberOfLines={1}>
                          {a.has_active_membership && a.membership_number ? `(${a.membership_number}) ` : ""}
                          {[a.first_name, a.last_name].filter(Boolean).join(" ") || a.username}
                        </Text>
                      </View>
                      <View style={{ paddingHorizontal: spacing.smd, paddingVertical: spacing.xs / 2, borderRadius: radius.full, backgroundColor: a.has_active_membership ? semantic.colors.brand : semantic.colors.surfaceMuted }}>
                        <Text variant="caption" style={{ fontWeight: "700", color: a.has_active_membership ? semantic.colors.textInverse : semantic.colors.textMuted }}>
                          {a.has_active_membership ? "Member" : a.is_guest ? "Guest" : "Non-member"}
                        </Text>
                      </View>
                    </Pressable>
                  ))}
                  {!searching && query.trim().length >= 2 && results.length === 0 ? (
                    <Text variant="caption" tone="textMuted" style={{ textAlign: "center", marginTop: spacing.lgx }}>
                      No golfers found for &quot;{query.trim()}&quot;
                    </Text>
                  ) : null}
                  {query.trim().length < 2 ? (
                    <Text variant="caption" tone="textMuted" style={{ textAlign: "center", marginTop: spacing.lgx }}>
                      Type at least 2 characters to search
                    </Text>
                  ) : null}
                </View>
              )}
            </View>
          ) : (
            <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lgx, gap: spacing.mdg }}>
              <View>
                <Text variant="caption" tone="textMuted" style={{ marginBottom: spacing.xs }}>Name</Text>
                <BottomSheetTextInput
                  value={guestName}
                  onChangeText={setGuestName}
                  placeholder="Guest's full name"
                  placeholderTextColor={semantic.colors.textMuted}
                  style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, paddingHorizontal: spacing.lgx, height: 44, color: semantic.colors.text }}
                />
              </View>
              <View>
                <Text variant="caption" tone="textMuted" style={{ marginBottom: spacing.xs }}>Email (optional)</Text>
                <BottomSheetTextInput
                  value={guestEmail}
                  onChangeText={setGuestEmail}
                  placeholder="guest@email.com"
                  placeholderTextColor={semantic.colors.textMuted}
                  autoCapitalize="none"
                  keyboardType="email-address"
                  style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, paddingHorizontal: spacing.lgx, height: 44, color: semantic.colors.text }}
                />
              </View>
              <Button
                label="Add guest"
                disabled={!guestName.trim()}
                onPress={() => { onAddGuest(guestName.trim(), guestEmail.trim()); sheetRef.current?.dismiss(); }}
              />
            </View>
          )}

          {isFilled ? (
            <Pressable accessibilityRole="button" onPress={() => { onClear(); sheetRef.current?.dismiss(); }} style={{ alignSelf: "center", marginTop: spacing.lgx }}>
              <Text variant="caption" tone="danger">Remove this player</Text>
            </Pressable>
          ) : null}
        </BottomSheetScrollView>
      </BottomSheetModal>
    </BottomSheetModalProvider>
  );
}
