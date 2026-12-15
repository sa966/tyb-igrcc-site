import React from "react";
import { View } from "react-native";
import { CalendarCheck, X } from "lucide-react-native";
import { Chip, Pressable, Text, type ChipTone } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { formatNaira } from "@tyb/config";
import { dateLabel } from "../player/home-data";
import { formatTeeTime } from "../../lib/club-time";

/** Compact summary of the booking a support request is about. */
export function LinkedBookingCard({
  booking,
  onRemove,
}: {
  booking: { booking_reference?: string | null; tee_date?: string | null; tee_time?: string | null; total_price?: number | null; status?: { label: string; tone: ChipTone } | null };
  onRemove?: () => void;
}) {
  const time = formatTeeTime(booking.tee_time);
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
      <View style={{ width: 36, height: 36, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
        <CalendarCheck size={16} strokeWidth={2.4} color={semantic.colors.brand} />
      </View>
      <View style={{ flex: 1, gap: 2 }}>
        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
          Tee time · {dateLabel(booking.tee_date)}{time ? ` · ${time}` : ""}
        </Text>
        <Text variant="caption" tone="textMuted">
          {[booking.booking_reference, booking.total_price != null ? formatNaira(booking.total_price) : null].filter(Boolean).join(" · ")}
        </Text>
        {booking.status ? <Chip tone={booking.status.tone} label={booking.status.label} /> : null}
      </View>
      {onRemove ? (
        <Pressable accessibilityRole="button" accessibilityLabel="Remove linked booking" onPress={onRemove} hitSlop={8}>
          <X size={16} strokeWidth={2.4} color={semantic.colors.textMuted} />
        </Pressable>
      ) : null}
    </View>
  );
}
