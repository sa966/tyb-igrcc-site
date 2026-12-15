import React from "react";
import {
  ActivityIndicator,
  type PressableProps,
  type StyleProp,
  type TextStyle, type ViewStyle,
} from "react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "./Text";
import { PressableScale } from "./PressableScale";
import { isUiRevamp } from "../ui-mode";

export type ButtonTone = "brand" | "accent" | "marshal" | "danger" | "outline" | "ghost";

interface ButtonStyle {
  backgroundColor: string;
  borderColor: string | undefined;
  color: string;
}

const TONES: Record<ButtonTone, ButtonStyle> = {
  brand: { backgroundColor: semantic.colors.brand, borderColor: undefined, color: semantic.colors.textInverse },
  accent: { backgroundColor: semantic.colors.accent, borderColor: undefined, color: semantic.colors.textOnGold },
  marshal: {
    backgroundColor: semantic.colors.role.marshal,
    borderColor: undefined,
    color: semantic.colors.textInverse,
  },
  danger: { backgroundColor: semantic.colors.danger, borderColor: undefined, color: semantic.colors.textInverse },
  outline: {
    backgroundColor: "transparent",
    borderColor: semantic.colors.brand,
    color: semantic.colors.brand,
  },
  ghost: { backgroundColor: "transparent", borderColor: undefined, color: semantic.colors.textMuted },
};

export interface ButtonProps extends PressableProps {
  tone?: ButtonTone;
  label: string;
  /** Renders a leading icon (lucide-react-native component). */
  icon?: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }> | React.ReactNode;
  loading?: boolean;
  disabled?: boolean;
  size?: "md" | "lg";
  style?: StyleProp<ViewStyle>;
  labelStyle?: StyleProp<TextStyle>;
  /** Overrides the icon color independently of the tone default — needed
   *  wherever a screen already overrides `labelStyle` to fight a tone's
   *  default color (e.g. an "outline" button on a dark background), since
   *  the icon doesn't pick that up automatically. */
  iconColor?: string;
  /** Overrides the loading spinner color — same rationale as `iconColor`;
   *  defaults to the tone's foreground colour. */
  loadingColor?: string;
}

/**
 * Primary action button. `tone` picks a semantic colour role — screens never
 * pass raw colours.
 */
export function Button({
  tone = "brand",
  label,
  icon: Icon,
  loading,
  disabled,
  size = "lg",
  style,
  labelStyle,
  iconColor,
  loadingColor,
  onPress,
  hitSlop = 10,
  ...rest
}: ButtonProps) {
  const t = TONES[tone];
  const isDisabled = disabled || loading;
  let iconNode: React.ReactNode = null;
  if (Icon) {
    if (React.isValidElement(Icon)) {
      iconNode = Icon;
    } else {
      const IconComp = Icon as React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
      iconNode = <IconComp size={18} strokeWidth={2.6} color={iconColor ?? t.color} />;
    }
  }

  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(isDisabled), busy: Boolean(loading) }}
      disabled={isDisabled}
      hitSlop={hitSlop}
      onPress={isDisabled ? undefined : (event) => {
        onPress?.(event);
      }}
      {...rest}
      style={({ pressed }) => [
        {
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "center",
          gap: spacing.mdg,
          // Pill buttons with a 52 pt floor, like the website's.
          borderRadius: isUiRevamp() ? radius.full : radius.xl,
          minHeight: isUiRevamp() ? (size === "lg" ? 52 : 44) : undefined,
          paddingVertical: size === "lg" ? spacing.lgx : spacing.lg,
          paddingHorizontal: spacing.xl,
          backgroundColor: t.backgroundColor,
          borderWidth: t.borderColor ? 1 : 0,
          borderColor: t.borderColor,
          opacity: isDisabled ? 0.5 : pressed ? 0.92 : 1,
        },
        style,
      ]}
    >
      {loading ? <ActivityIndicator size="small" color={loadingColor ?? t.color} /> : iconNode}
      <Text variant="label" font="display" style={[{ color: t.color }, labelStyle]}>
        {label}
      </Text>
    </PressableScale>
  );
}

export const PrimaryButton = (p: ButtonProps) => <Button {...p} />;
