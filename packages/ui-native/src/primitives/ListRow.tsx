import React from "react";
import { View } from "react-native";
import { ChevronRight } from "lucide-react-native";
import { controls, radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "./Text";
import { Chip, type ChipTone } from "./Chip";
import { PressableScale } from "./PressableScale";

export interface ListRowStatus {
  tone: ChipTone;
  label: string;
}

export interface ListRowProps {
  /** Leading icon (lucide). Mutually exclusive with `numeral`. */
  icon?: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  /** Leading numeral/short label tile (e.g. a round number). */
  numeral?: string | number;
  /** Dims the leading tile + numeral for an inactive/complete row. */
  iconTone?: "brand" | "muted";
  title: string;
  titleLines?: number;
  meta?: string;
  /** Status pill before the chevron. */
  status?: ListRowStatus;
  onPress?: () => void;
  disabled?: boolean;
  /** Show the trailing chevron (defaults to true when pressable). */
  chevron?: boolean;
  accessibilityLabel?: string;
  /** Extra content stacked below the title row (scope line, venue, roster). */
  children?: React.ReactNode;
}

/**
 * The shared tournament / round / player card: a leading icon-or-numeral tile,
 * a title + meta column, an optional status chip and chevron, and room for
 * extra detail rows beneath. Pressable rows get the kit's press-feedback and a
 * flat surface; static rows (e.g. an unscheduled slot) don't.
 */
export function ListRow({
  icon: Icon,
  numeral,
  iconTone = "brand",
  title,
  titleLines = 1,
  meta,
  status,
  onPress,
  disabled,
  chevron,
  accessibilityLabel,
  children,
}: ListRowProps) {
  const muted = iconTone === "muted";
  const tileBg = muted ? semantic.colors.surfaceMuted : semantic.colors.brandSoft;
  const tileFg = muted ? semantic.colors.textMuted : semantic.colors.brand;
  const showChevron = chevron ?? Boolean(onPress);

  const leading =
    numeral != null ? (
      <View style={tileStyle(tileBg)}>
        <Text font="display" variant="heading" style={{ color: tileFg }}>
          {numeral}
        </Text>
      </View>
    ) : Icon ? (
      <View style={tileStyle(tileBg)}>
        <Icon size={20} strokeWidth={2.3} color={tileFg} />
      </View>
    ) : null;

  const inner = (
    <>
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
        {leading}
        <View style={{ flex: 1, gap: spacing.xs }}>
          <Text variant="body" style={{ fontWeight: "800", color: muted ? semantic.colors.textMuted : semantic.colors.text }} numberOfLines={titleLines}>
            {title}
          </Text>
          {meta ? (
            <Text variant="caption" tone="textMuted">
              {meta}
            </Text>
          ) : null}
        </View>
        {status ? <Chip tone={status.tone} label={status.label} /> : null}
        {showChevron ? <ChevronRight size={18} strokeWidth={2.4} color={semantic.colors.textMuted} /> : null}
      </View>
      {children}
    </>
  );

  const base = {
    borderRadius: radius.xl,
    borderWidth: 1,
    borderColor: semantic.colors.borderLight,
    backgroundColor: muted ? semantic.colors.surfaceMuted : semantic.colors.surface,
    padding: spacing.lgx,
    gap: spacing.mdg,
  } as const;

  if (onPress) {
    return (
      <PressableScale
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel}
        accessibilityState={{ disabled: Boolean(disabled) }}
        disabled={disabled}
        onPress={onPress}
        style={[base, disabled ? { opacity: 0.6 } : null]}
      >
        {inner}
      </PressableScale>
    );
  }
  return (
    <View accessibilityLabel={accessibilityLabel} style={base}>
      {inner}
    </View>
  );
}

function tileStyle(bg: string) {
  return {
    width: controls.listTile,
    height: controls.listTile,
    borderRadius: radius.lg,
    backgroundColor: bg,
    alignItems: "center",
    justifyContent: "center",
  } as const;
}
