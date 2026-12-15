import React from "react";
import { View } from "react-native";
import { ChevronRight } from "lucide-react-native";
import { Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { StarterBooking } from "@tyb/schema";
import { STARTER_STATUS_STYLE, starterDisplayName, type StarterStatus } from "./home-data";

/** One booking on the tee sheet / check-in list: who, how many, the ref,
 *  and where they are (a coloured dot + plain words). */
export function BookingRow({
  booking,
  status,
  opensAt,
  onPress,
  showTime,
  time,
}: {
  booking: StarterBooking;
  status: StarterStatus;
  opensAt?: string | null;
  onPress: () => void;
  showTime?: boolean;
  time?: string;
}) {
  const look = STARTER_STATUS_STYLE[status];
  const done = status === "used" || status === "no-show";
  const label = opensAt ? `Opens ${opensAt}` : look.label;
  const players = `${booking.players_count} ${booking.players_count === 1 ? "player" : "players"}`;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${starterDisplayName(booking)}, ${players}, ${label}`}
      onPress={onPress}
      style={({ pressed }) => ({
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.mdg,
        minHeight: 64,
        borderRadius: radius.lg,
        backgroundColor: pressed ? semantic.colors.surfaceMuted : semantic.colors.surface,
        borderWidth: 1,
        borderColor: semantic.colors.borderLight,
        paddingVertical: spacing.mdg,
        paddingHorizontal: spacing.lgx,
        opacity: done ? 0.6 : 1,
      })}
    >
      {showTime && time ? (
        <Text style={{ width: 52, fontSize: 17, fontWeight: "800", color: semantic.colors.text }}>{time}</Text>
      ) : null}
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text numberOfLines={1} style={{ fontSize: 17, fontWeight: "700", color: semantic.colors.text }}>
          {starterDisplayName(booking)}
        </Text>
        <Text numberOfLines={1} style={{ fontSize: 14, color: semantic.colors.textMuted, marginTop: 2 }}>
          {players} · {booking.booking_reference}
        </Text>
      </View>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexShrink: 0 }}>
        <View style={{ width: 9, height: 9, borderRadius: 5, backgroundColor: look.bar === semantic.colors.borderLight ? semantic.colors.textMuted : look.bar }} />
        <Text style={{ fontSize: 14, fontWeight: "700", color: semantic.colors.text }}>{label}</Text>
      </View>
      <ChevronRight size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
    </Pressable>
  );
}
