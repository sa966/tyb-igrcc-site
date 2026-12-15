import { View } from "react-native";
import { radius, semantic } from "@tyb/tokens";
import { Text } from "../primitives/Text";

export interface FillBarProps {
  filled: number;
  capacity: number;
  tone?: "brand" | "accent" | "danger";
  height?: number;
  showLabel?: boolean;
}

/**
 * Capacity fill bar (e.g. tee-time slots filled). The bar colour follows a
 * semantic tone — no raw colours at call sites.
 */
export function FillBar({ filled, capacity, tone = "brand", height = 6, showLabel = true }: FillBarProps) {
  const ratio = capacity > 0 ? Math.min(filled / capacity, 1) : 0;
  const colors = {
    brand: semantic.colors.brand,
    accent: semantic.colors.accent,
    danger: semantic.colors.danger,
  };
  return (
    <View style={{ gap: 4 }}>
      <View
        style={{
          height,
          borderRadius: radius.full,
          backgroundColor: semantic.colors.borderLight,
          overflow: "hidden",
        }}
      >
        <View
          style={{
            width: `${Math.round(ratio * 100)}%`,
            height: "100%",
            borderRadius: radius.full,
            backgroundColor: colors[tone],
          }}
        />
      </View>
      {showLabel ? (
        <Text variant="caption" tone="textMuted">
          {filled}/{capacity} players
        </Text>
      ) : null}
    </View>
  );
}
