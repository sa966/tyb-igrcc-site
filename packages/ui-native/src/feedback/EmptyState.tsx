import React from "react";
import { View } from "react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "../primitives/Text";
import { Button } from "../primitives/Button";

export interface EmptyStateProps {
  icon: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  title: string;
  hint?: string;
  /** Optional action rendered under the hint. */
  action?: { label: string; onPress: () => void; tone?: "brand" | "accent" | "outline" | "danger" | "marshal" | "ghost" };
  /** Compact layout (smaller icon, tighter padding) for inline use. */
  compact?: boolean;
  /** Soft background tone for the icon disc. */
  iconTone?: "brand" | "muted" | "accent";
}

/**
 * Friendly empty / placeholder state used when a list or section has no data
 * yet, so screens never render a bare, out-of-shape area.
 */
export function EmptyState({
  icon: Icon,
  title,
  hint,
  action,
  compact = false,
  iconTone = "brand",
}: EmptyStateProps) {
  const iconBg =
    iconTone === "accent" ? semantic.colors.accentSoft : iconTone === "muted" ? semantic.colors.surfaceMuted : semantic.colors.brandSoft;
  const iconFg =
    iconTone === "accent" ? semantic.colors.accentStrong : iconTone === "muted" ? semantic.colors.textMuted : semantic.colors.brand;
  const iconSize = compact ? 44 : 56;

  return (
    <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: compact ? spacing.lgx : spacing.xl5 }}>
      <View style={{ width: iconSize, height: iconSize, borderRadius: radius.full, backgroundColor: iconBg, alignItems: "center", justifyContent: "center" }}>
        <Icon size={compact ? 19 : 24} strokeWidth={2.4} color={iconFg} />
      </View>
      <Text variant="body" tone="textMuted" style={{ textAlign: "center" }}>
        {title}
      </Text>
      {hint ? (
        <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
          {hint}
        </Text>
      ) : null}
      {action ? <Button tone={action.tone ?? "brand"} size="md" label={action.label} onPress={action.onPress} /> : null}
    </View>
  );
}
