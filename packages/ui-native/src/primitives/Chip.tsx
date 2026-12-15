import React from "react";
import { View, type ViewStyle } from "react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "./Text";
import { isUiRevamp } from "../ui-mode";

export type ChipTone = "paid" | "unpaid" | "queued" | "brand" | "accent" | "muted" | "danger" | "online" | "offline";

interface ChipStyle {
  bg: string;
  fg: string;
}

const TONES: Record<ChipTone, ChipStyle> = {
  paid: { bg: semantic.colors.brandSoft, fg: semantic.colors.brand },
  unpaid: { bg: semantic.colors.accentSoft, fg: semantic.colors.accentStrong },
  queued: { bg: semantic.colors.surfaceMuted, fg: semantic.colors.textMuted },
  brand: { bg: semantic.colors.brand, fg: semantic.colors.textInverse },
  accent: { bg: semantic.colors.accent, fg: semantic.colors.textOnGold },
  muted: { bg: semantic.colors.surfaceMuted, fg: semantic.colors.textMuted },
  danger: { bg: semantic.colors.dangerSoft, fg: semantic.colors.danger },
  online: { bg: semantic.colors.brandSoft, fg: semantic.colors.brand },
  offline: { bg: semantic.colors.surfaceMuted, fg: semantic.colors.textMuted },
};

export interface ChipProps {
  tone?: ChipTone;
  label: string;
  icon?: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  style?: ViewStyle;
}

/** Small status pill used for payment state, availability, sync state, etc. */
export function Chip({ tone = "muted", label, icon: Icon, style }: ChipProps) {
  const t = TONES[tone];
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: spacing.xs,
        borderRadius: isUiRevamp() ? radius.full : radius.sm,
        backgroundColor: t.bg,
        paddingHorizontal: isUiRevamp() ? spacing.md : spacing.smd,
        paddingVertical: isUiRevamp() ? 3 : 2,
        alignSelf: "flex-start",
        ...style,
      }}
    >
      {Icon ? <Icon size={12} strokeWidth={3} color={t.fg} /> : null}
      <Text
        variant="eyebrow"
        font="display"
        style={{
          color: t.fg,
          textTransform: "uppercase",
          letterSpacing: 0.5,
          fontSize: 10,
        }}
      >
        {label}
      </Text>
    </View>
  );
}

export const StatusChip = Chip;
