import React from "react";
import {
  StyleSheet,
  View,
  type PressableProps,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { radius, semantic, shadows, spacing } from "@tyb/tokens";
import { Text } from "./Text";
import { PressableScale } from "./PressableScale";
import { isUiRevamp } from "../ui-mode";

export type CardTone = "surface" | "brand" | "muted" | "elevated";

export interface CardProps {
  tone?: CardTone;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  onPress?: () => void;
}

const BACKGROUNDS: Record<CardTone, string> = {
  surface: semantic.colors.surface,
  brand: semantic.colors.brandStrong,
  muted: semantic.colors.surfaceMuted,
  elevated: semantic.colors.surface,
};

/**
 * Card container. `surface` (white on canvas) and `brand` (deep green hero)
 * cover the two main surfaces used across the app.
 */
export function Card({ tone = "surface", children, style, onPress }: CardProps) {
  const base: ViewStyle = {
    borderRadius: isUiRevamp() ? radius.xxl : radius.xl,
    backgroundColor: BACKGROUNDS[tone],
    padding: spacing.xl,
    borderWidth: tone === "surface" || tone === "elevated" ? 1 : 0,
    borderColor: tone === "elevated" ? semantic.colors.border : semantic.colors.borderLight,
    // A soft green-tinted lift on white cards, like the website's.
    ...(isUiRevamp() && (tone === "surface" || tone === "elevated")
      ? {
          shadowColor: shadows.cardSoft.color,
          shadowOffset: shadows.cardSoft.offset,
          shadowOpacity: 1,
          shadowRadius: shadows.cardSoft.radius,
          elevation: shadows.cardSoft.elevation,
        }
      : null),
  };

  if (onPress) {
    return (
      <PressableScale
        onPress={onPress}
        accessibilityRole="button"
        style={[style, { borderRadius: isUiRevamp() ? radius.xxl : radius.xl, overflow: "hidden" }]}
      >
        <View style={base}>{children}</View>
      </PressableScale>
    );
  }
  return <View style={[base, style]}>{children}</View>;
}

export function SectionHeading({
  title,
  action,
  actionTone = "brand",
}: {
  title: string;
  action?: string;
  actionTone?: "brand" | "accent";
}) {
  return (
    <View
      style={{
        flexDirection: "row",
        alignItems: "baseline",
        justifyContent: "space-between",
        marginBottom: spacing.mdg,
      }}
    >
      <Text
        variant="label"
        font="serif"
        style={isUiRevamp() ? { color: semantic.colors.text, fontSize: 18, fontWeight: "600" } : { color: semantic.colors.text }}
      >
        {title}
      </Text>
      {action ? (
        <Text
          variant="meta"
          font="display"
          style={{
            color: actionTone === "accent" ? semantic.colors.accentStrong : semantic.colors.brand,
          }}
        >
          {action}
        </Text>
      ) : null}
    </View>
  );
}

/** The kit's `Pressable` is the press-feedback one: screens import it from
 *  here instead of react-native and get the dip-on-touch for free. */
export { PressableScale as Pressable, StyleSheet, type PressableProps };
