import React from "react";
import { type StyleProp, type ViewStyle } from "react-native";
import { radius, semantic } from "@tyb/tokens";
import { PressableScale } from "./PressableScale";

export interface IconButtonProps {
  /** lucide-react-native icon component. */
  icon: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  /** Accessibility label — always required, the icon itself is decorative. */
  label: string;
  onPress?: () => void;
  disabled?: boolean;
  /** Outer tap-area size in px (default 36 — generous enough to include the
   *  default hitSlop). */
  size?: number;
  iconSize?: number;
  color?: string;
  background?: string;
  /** No background/border at all — for floating icon links (e.g. "see-all"
   *  chevrons) where the icon glyph alone is the target. */
  borderless?: boolean;
  style?: StyleProp<ViewStyle>;
  hitSlop?: number;
}

/** Circular icon tap target — the one place for small icon buttons so a
 *  consistent hitSlop (touch forgiveness) and press feedback applies
 *  everywhere. Screens hand-rolling 36px `Pressable` circles should migrate
 *  to this. */
export function IconButton({
  icon: Icon,
  label,
  onPress,
  disabled,
  size = 36,
  iconSize = 16,
  color = semantic.colors.text,
  background = semantic.colors.surfaceMuted,
  borderless,
  style,
  hitSlop,
}: IconButtonProps) {
  return (
    <PressableScale
      accessibilityRole="button"
      pressScale={0.9}
      accessibilityLabel={label}
      disabled={disabled}
      onPress={
        onPress
          ? () => {
              onPress();
            }
          : undefined
      }
      hitSlop={hitSlop}
      style={({ pressed }) => [
        {
          width: size,
          height: size,
          borderRadius: radius.full,
          alignItems: "center",
          justifyContent: "center",
          backgroundColor: borderless ? "transparent" : background,
          opacity: disabled ? 0.45 : pressed ? 0.8 : 1,
        },
        style,
      ]}
    >
      <Icon size={iconSize} strokeWidth={2.6} color={color} />
    </PressableScale>
  );
}