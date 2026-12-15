import React, { useCallback, useEffect, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { CalendarCheck, MapPin } from "lucide-react-native";
import { Chip, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Booking } from "@tyb/schema";
import { formatNaira } from "@tyb/config";
import { client } from "../../lib/client";
import { dayOfMonth, monthShort } from "../../features/player/home-data";
import { formatTeeTime, teeDateParts } from "../../lib/club-time";
import { LoadState, loadErrorMessage } from "../../components/load-state";
import { bookingDisplayStatus } from "../../features/booking/status";
import { useAutoRefresh } from "../../lib/use-auto-refresh";

export default function BookingsScreen() {
  const [items, setItems] = useState<Booking[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // State is only set from the promise callbacks (not synchronously), so
  // this is safe to run from the mount effect.
  const fetchBookings = useCallback(() => {
    return client()
      .getMyBookings(undefined, "all")
      .then((rows) => {
        setItems(rows);
        setError(null);
      })
      .catch((e) => setError(loadErrorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    fetchBookings();
  }, [fetchBookings]);
  // On every focus: cancelling or paying on booking detail changes this list.
  useAutoRefresh(fetchBookings);

  const retry = () => {
    setLoading(true);
    setError(null);
    fetchBookings();
  };

  // Newest tee date first (falls back to the purchase date for rows without one).
  const teeKey = (b: Booking) => `${b.tee_date ?? b.booking_date ?? ""} ${b.tee_time ?? ""}`;
  const sorted = [...items].sort((a, b) => teeKey(b).localeCompare(teeKey(a)));

  return (
    <Screen onRefresh={fetchBookings}>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Booking history</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.mdg }}>
        <LoadState
          loading={loading}
          error={error}
          errorTitle="Couldn't load your bookings"
          onRetry={retry}
          empty={sorted.length === 0}
          emptyState={
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <CalendarCheck size={24} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <Text variant="body" tone="textMuted">No bookings yet</Text>
            <Pressable accessibilityRole="button" onPress={() => router.push("/player/book")}>
              <Text variant="body" tone="brandStrong" style={{ fontWeight: "700" }}>Book your first round →</Text>
            </Pressable>
          </View>
          }
        >
          {sorted.slice(0, 12).map((b) => {
            // The tile is the TEE date (club-local), never the purchase date.
            const tee = teeDateParts(b.tee_date);
            const teeTime = formatTeeTime(b.tee_time);
            const status = bookingDisplayStatus(b);
            return (
            <Pressable
              key={b.id}
              accessibilityRole="button"
              onPress={() => router.push({ pathname: "/player/booking-detail", params: { id: b.id } })}
              style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
            >
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
                <View style={{ width: 44, borderRadius: radius.lg, backgroundColor: semantic.colors.surfaceMuted, paddingVertical: spacing.smd, alignItems: "center" }}>
                  <Text font="display" style={{ fontSize: 14, fontWeight: "800", color: semantic.colors.text }}>{tee ? tee.day : dayOfMonth(b.booking_date)}</Text>
                  <Text variant="meta" style={{ color: semantic.colors.textMuted }}>{tee ? tee.month : monthShort(b.booking_date)}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
                    <MapPin size={13} strokeWidth={2.4} color={semantic.colors.textMuted} />
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                      {teeTime ? `${tee ? `${tee.weekday} · ` : ""}${teeTime}` : (b.name ?? "Tee time")}
                    </Text>
                  </View>
                  <Text variant="caption" tone="textMuted">{b.players_count} {b.players_count === 1 ? "player" : "players"} · {formatNaira(b.total_price)} · Ref {b.booking_reference}</Text>
                  {b.booking_status === "cancelled" && Number(b.refund_amount ?? 0) > 0 ? (
                    <Text variant="caption" tone="brandStrong" style={{ fontWeight: "700" }}>Refunded {formatNaira(Number(b.refund_amount))} to wallet</Text>
                  ) : null}
                </View>
                <Chip tone={status.tone} label={status.label} />
              </View>
            </Pressable>
            );
          })}
        </LoadState>
      </View>
    </Screen>
  );
}
