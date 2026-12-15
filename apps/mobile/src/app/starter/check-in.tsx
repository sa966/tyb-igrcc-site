import React, { useEffect, useState } from "react";
import { View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { QrCode, Search, UserCheck } from "lucide-react-native";
import { Button, Chip, dialog, Field, Pressable, Text, BackButton } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { BookingPlayer, StarterBooking } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import {
  STARTER_STATUS_STYLE,
  checkInOpensAt,
  eligibilityLabel,
  formatTeeTime,
  starterDisplayName,
  starterStatus,
  useCheckInRules,
  useStarterSheet,
  type StarterStatus,
} from "../../features/starter/home-data";
import { formatClubClock } from "../../lib/club-time";
import { todayISO } from "../../features/player/home-data";
import { RoleScreen } from "../../components/role-screen";
import { BookingRow } from "../../features/starter/BookingRow";
import { consumeScannedBooking } from "../../features/starter/scan-intent";
import { ErrorState } from "../../components/load-state";
import { describeError, errorText } from "../../lib/errors";

const naira = (n?: number | null) => (n == null ? "—" : `₦${Number(n).toLocaleString()}`);

/** What the seat was charged (not whether the player has an app account), e.g. "Member ₦2,000". */
function rateLabel(p: BookingPlayer): string {
  const tier =
    p.price_tier === "member" ? "Member rate" : p.price_tier === "override" ? "Special rate" : !p.account_id ? "Guest" : p.price_tier === "non_member" ? "Non-member rate" : "Player";
  return p.price != null ? `${tier} ${naira(p.price)}` : tier;
}

function bookingPlayerName(p: BookingPlayer): string {
  if (p.guest_name) return p.guest_name;
  const name = [p.first_name, p.last_name].filter(Boolean).join(" ");
  return name || (p.is_primary ? "Booker" : "Player");
}

/** Headline + explanation for the selected booking's state. */
function statusCopy(b: StarterBooking, st: StarterStatus, opensAt: string | null): { title: string; body: string } {
  const tee = formatTeeTime(b.tee_time);
  const at = formatClubClock(b.starter_checked_in_at);
  switch (st) {
    case "ready":
      return { title: "Ready to check in", body: `Tee time ${tee}. Check the golfer in when they arrive.` };
    case "upcoming":
      return { title: opensAt ? `Check-in opens at ${opensAt}` : "Not open yet", body: `Tee time ${tee}. This booking can't be checked in yet.` };
    case "checked-in":
      return { title: at ? `Checked in at ${at}` : "Checked in", body: `Tee time ${tee}. The golfer is checked in for this game.` };
    case "used":
      return { title: "Used", body: `Checked in${at ? ` at ${at}` : ""} and the ${tee} tee time has been played. It can't be used again.` };
    case "no-show":
      return { title: "No-show", body: `The ${tee} tee time passed without a check-in. This booking can no longer be checked in.` };
    default:
      return { title: "Can't check in", body: eligibilityLabel(b.eligibility_reasons ?? []) || "This booking isn't eligible for check-in." };
  }
}

export default function StarterCheckInScreen() {
  const { workspace } = useAuth();
  const rules = useCheckInRules();
  // States depend on the clock (upcoming -> ready -> used); re-evaluate each minute.
  const [, setTick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), 60_000);
    return () => clearInterval(id);
  }, []);
  // `auto` in the URL is deliberately not read — deep links can't trigger a
  // check-in; only a scan from the in-app scanner can (scan-intent.ts).
  const { booking: preset } = useLocalSearchParams<{ booking?: string }>();
  const [identifier, setIdentifier] = useState("");
  const [results, setResults] = useState<StarterBooking[]>([]);
  const [selected, setSelected] = useState<StarterBooking | null>(null);
  const [searching, setSearching] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [roster, setRoster] = useState<BookingPlayer[]>([]);

  useEffect(() => {
    if (!selected) {
      setRoster([]);
      return;
    }
    let active = true;
    client()
      .getBookingPlayers(selected.id)
      .then((rows) => active && setRoster(rows))
      .catch(() => active && setRoster([]));
    return () => {
      active = false;
    };
  }, [selected]);

  // Nothing was shown at all until a search was actually run — a starter
  // opening this screen with no bookings memorized just saw a blank page.
  // Default to today's bookings so there's always something to work from.
  const { rows: todayBookings, loading: loadingToday, error: todayError, refresh: refreshToday } = useStarterSheet(todayISO());
  const isSearchActive = identifier.trim().length > 0;
  const displayList = isSearchActive ? results : todayBookings;

  useEffect(() => {
    if (!preset) return;
    const fromScanner = consumeScannedBooking(preset);
    setIdentifier(preset);
    void (async () => {
      const list = await runSearch(preset);
      // Scanning a QR in the app means the starter already visually confirmed
      // it's the right person — check them in immediately rather than
      // making them tap "Confirm" again, but only when the scan resolved to
      // exactly one, already-eligible booking. Anything else (no match,
      // several matches, blocked) still needs a human to look at it.
      if (fromScanner && list.length === 1 && starterStatus(list[0], rules) === "ready") {
        void doCheckIn(list[0]);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preset]);

  async function runSearch(q: string): Promise<StarterBooking[]> {
    setSearching(true);
    setError(null);
    try {
      const list = await client().getStarterBookings({ identifier: q });
      setResults(list);
      if (list.length === 1) {
        setSelected(list[0]);
        // A scanned QR carries the booking's internal id; show the reference instead.
        if (list[0].booking_reference) setIdentifier(list[0].booking_reference);
      }
      return list;
    } catch (e) {
      setResults([]);
      setError(errorText(e, "Search failed"));
      return [];
    } finally {
      setSearching(false);
    }
  }

  async function doCheckIn(booking?: StarterBooking) {
    const target = booking ?? selected;
    if (!target) return;
    setSubmitting(true);
    setError(null);
    try {
      const updated = await client().starterCheckIn(target.id);
      setSelected(updated);
      setResults((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      void refreshToday();
    } catch (e) {
      setError(errorText(e, "Check-in failed"));
    } finally {
      setSubmitting(false);
    }
  }

  /** Someone else is playing a member's seat: charge the difference to the booker's TYB wallet. */
  function collectDifference(seat: NonNullable<StarterBooking["member_priced_seats"]>[number]) {
    if (!selected) return;
    const booking = selected;
    const booker = starterDisplayName(booking);
    const charge = async () => {
      setSubmitting(true);
      setError(null);
      try {
        await client().starterCollectDifference(booking.id, { position: seat.position });
        const [fresh] = await client().getStarterBookings({ identifier: booking.booking_reference });
        if (fresh) {
          setSelected(fresh);
          setResults((prev) => prev.map((r) => (r.id === fresh.id ? fresh : r)));
        }
        dialog.alert("Wallet charged", `${naira(seat.difference)} taken from ${booker}'s wallet.`);
      } catch (e) {
        dialog.alert("Couldn't charge the wallet", describeError(e), [{ text: "OK" }], { tone: "danger" });
      } finally {
        setSubmitting(false);
      }
    };
    dialog.alert(
      `Charge ${naira(seat.difference)}?`,
      `Only if someone else is playing in ${seat.member_name}'s place. ${naira(seat.difference)} comes from ${booker}'s wallet.`,
      [
        { text: `Charge ${naira(seat.difference)}`, onPress: () => void charge() },
        { text: "Cancel", style: "cancel" },
      ],
    );
  }

  const status = selected ? starterStatus(selected, rules) : null;
  const opensAt = selected ? checkInOpensAt(selected, rules) : null;
  const copy = selected && status ? statusCopy(selected, status, opensAt) : null;

  return (
    <RoleScreen
      workspace={workspace}
      activeTab="checkin"
      onRefresh={refreshToday}
      footer={
        selected && (status === "ready" || status === "upcoming") ? (
          <View
            style={{
              borderTopWidth: 1,
              borderTopColor: semantic.colors.borderLight,
              backgroundColor: "rgba(255,255,255,0.95)",
              paddingHorizontal: spacing.xl,
              paddingVertical: spacing.lg,
            }}
          >
            <Button
              tone="accent"
              icon={UserCheck}
              label={status === "upcoming" ? (opensAt ? `Check-in opens at ${opensAt}` : "Check-in not open yet") : "Confirm check-in"}
              loading={submitting}
              disabled={status !== "ready"}
              onPress={() => void doCheckIn()}
            />
          </View>
        ) : undefined
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.replace("/starter")} />
          <Text variant="label" style={{ color: semantic.colors.text }}>Check-In</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Scan QR code" onPress={() => router.push("/starter/scan")} style={{ width: 36, height: 36, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}>
            <QrCode size={16} strokeWidth={2.4} color={semantic.colors.brand} />
          </Pressable>
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.lgx }}>
        <Field
          icon={Search}
          label="Find booking"
          value={identifier}
          onChangeText={setIdentifier}
          placeholder="Booking ref, Membership ID, phone or name"
          autoCapitalize="none"
          returnKeyType="search"
          onSubmitEditing={() => identifier.trim() && void runSearch(identifier.trim())}
          trailing={
            <Pressable accessibilityRole="button" onPress={() => identifier.trim() && void runSearch(identifier.trim())}>
              <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Search</Text>
            </Pressable>
          }
        />

        {error ? <Text variant="caption" tone="danger">{error}</Text> : null}

        {!selected ? (
          searching || (!isSearchActive && loadingToday) ? (
            <Text variant="body" tone="textMuted">{searching ? "Searching…" : "Loading today's bookings…"}</Text>
          ) : isSearchActive && displayList.length === 0 ? (
            <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
              <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                <QrCode size={24} strokeWidth={2.4} color={semantic.colors.textMuted} />
              </View>
              <Text variant="body" tone="textMuted">No booking matches</Text>
              <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
                Search by booking reference, TYBID, phone number, username or name.
              </Text>
            </View>
          ) : !isSearchActive && displayList.length === 0 && todayError ? (
            <ErrorState title="Couldn't load today's bookings" message={todayError} onRetry={() => void refreshToday()} />
          ) : !isSearchActive && displayList.length === 0 ? (
            <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
              <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
                <UserCheck size={24} strokeWidth={2.4} color={semantic.colors.textMuted} />
              </View>
              <Text variant="body" tone="textMuted">No bookings today</Text>
              <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
                Search above once a golfer arrives, or check the walk-ins tab.
              </Text>
            </View>
          ) : (
            <View style={{ gap: spacing.mdg }}>
              {!isSearchActive ? (
                <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700" }}>
                  Today&apos;s bookings
                </Text>
              ) : null}
              {displayList.map((b) => {
                const st = starterStatus(b, rules);
                return (
                  <BookingRow
                    key={b.id}
                    booking={b}
                    status={st}
                    opensAt={st === "upcoming" ? checkInOpensAt(b, rules) : null}
                    onPress={() => setSelected(b)}
                    showTime
                    time={formatTeeTime(b.tee_time)}
                  />
                );
              })}
            </View>
          )
        ) : null}

        {selected ? (
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.xl, gap: spacing.lgx }}>
            <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.mdg }}>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text font="display" numberOfLines={2} style={{ fontSize: 22, fontWeight: "800", color: semantic.colors.text }}>
                  {starterDisplayName(selected)}
                </Text>
                <Text variant="body" tone="textMuted" style={{ marginTop: 2, fontSize: 16 }}>
                  {selected.tee_time ? `${formatTeeTime(selected.tee_time)} · ` : ""}{selected.booking_reference}
                </Text>
              </View>
              <View style={{ alignItems: "flex-end", gap: spacing.xs, flexShrink: 0 }}>
                {status ? <Chip tone={STARTER_STATUS_STYLE[status].chip} label={STARTER_STATUS_STYLE[status].label} /> : null}
                {results.length > 1 ? (
                  <Pressable accessibilityRole="button" onPress={() => setSelected(null)}>
                    <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Change</Text>
                  </Pressable>
                ) : null}
              </View>
            </View>

            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.lg, padding: spacing.mdg, backgroundColor: selected.is_payment_valid ? semantic.colors.brandSoft : semantic.colors.dangerSoft }}>
              <Text style={{ fontSize: 18, fontWeight: "800", color: selected.is_payment_valid ? semantic.colors.brand : semantic.colors.danger }}>
                {selected.is_payment_valid ? `✓ Paid ${naira(selected.total_price)}` : "✗ Not paid"}
              </Text>
              <Text variant="body" tone="textMuted" style={{ fontSize: 16 }}>{selected.players_count} {selected.players_count === 1 ? "player" : "players"}</Text>
            </View>

            {roster.length > 0 ? (
              <View style={{ gap: spacing.mdg }}>
                {roster.map((p) => {
                  const seat = (selected.member_priced_seats ?? []).find((s) => s.account_id === p.account_id);
                  return (
                    <View key={p.id} style={{ gap: spacing.xs }}>
                      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                        <Text numberOfLines={1} style={{ flex: 1, minWidth: 0, fontSize: 17, fontWeight: "600", color: semantic.colors.text }}>
                          {bookingPlayerName(p)}{p.is_primary ? " (booker)" : ""}
                        </Text>
                        <View style={{ flexShrink: 0 }}>
                          <Chip tone={p.price_tier === "member" ? "paid" : "muted"} label={rateLabel(p)} />
                        </View>
                      </View>
                      {seat && !seat.difference_collected && selected.booking_status !== "cancelled" ? (
                        <Pressable accessibilityRole="button" disabled={submitting} onPress={() => collectDifference(seat)} hitSlop={8}>
                          <Text style={{ fontSize: 15, fontWeight: "700", color: semantic.colors.brandStrong }}>
                            Someone else playing? Charge {naira(seat.difference)}
                          </Text>
                        </Pressable>
                      ) : seat?.difference_collected ? (
                        <Text variant="body" tone="textMuted" style={{ fontSize: 15 }}>{naira(seat.difference)} charged to booker&apos;s wallet</Text>
                      ) : null}
                    </View>
                  );
                })}
              </View>
            ) : null}

            {status !== "blocked" && selected.eligibility_reasons?.length > 0 ? (
              <Text variant="body" tone="danger" style={{ fontSize: 15 }}>
                {eligibilityLabel(selected.eligibility_reasons)}
              </Text>
            ) : null}
            {status && copy ? (
              <View
                style={{
                  borderRadius: radius.lg,
                  borderLeftWidth: 4,
                  borderLeftColor: STARTER_STATUS_STYLE[status].bar,
                  backgroundColor:
                    status === "no-show"
                      ? semantic.colors.dangerSoft
                      : status === "blocked"
                        ? semantic.colors.accentSoft
                        : status === "ready" || status === "checked-in"
                          ? semantic.colors.brandSoft
                          : semantic.colors.surfaceMuted,
                  padding: spacing.mdg,
                  gap: spacing.xs,
                }}
              >
                <Text style={{ fontSize: 18, fontWeight: "800", color: status === "no-show" ? semantic.colors.danger : status === "used" || status === "upcoming" ? semantic.colors.textMuted : semantic.colors.brand }}>
                  {copy.title}
                </Text>
                {status === "blocked" || status === "no-show" ? (
                  <Text variant="body" tone={status === "no-show" ? "danger" : "textMuted"} style={{ fontSize: 15 }}>{copy.body}</Text>
                ) : null}
              </View>
            ) : null}
          </View>
        ) : null}
      </View>
    </RoleScreen>
  );
}
