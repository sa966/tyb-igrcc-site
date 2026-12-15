import React from "react";
import { View, type StyleProp, type ViewStyle } from "react-native";
import { ChevronLeft } from "lucide-react-native";
import { controls, fontSize, radius, semantic, spacing, wideTrackingFor } from "@tyb/tokens";
import { Text } from "../primitives/Text";
import { PressableScale } from "../primitives/PressableScale";

export interface GlassButtonProps {
  onPress: () => void;
  accessibilityLabel: string;
  icon?: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  size?: number;
}

/**
 * Translucent circular control for a brand (green) hero — the back button and
 * other hero affordances. Replaces the raw `rgba(255,255,255,0.1)` circle that
 * used to be copy-pasted into every marshal screen's header.
 */
export function GlassButton({ onPress, accessibilityLabel, icon: Icon = ChevronLeft, size = controls.backButton }: GlassButtonProps) {
  return (
    <PressableScale
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      onPress={onPress}
      hitSlop={spacing.md}
      pressScale={0.9}
      style={({ pressed }) => ({
        width: size,
        height: size,
        borderRadius: radius.full,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: pressed ? semantic.colors.inverseGlassStrong : semantic.colors.inverseGlass,
      })}
    >
      <Icon size={18} strokeWidth={2.8} color={semantic.colors.textInverse} />
    </PressableScale>
  );
}

export interface ScreenHeroProps {
  /** Tiny UPPERCASE mono micro-label above the title. */
  eyebrow?: string;
  title: string;
  /** Plain string → muted caption; a node is rendered as-is. */
  subtitle?: React.ReactNode;
  /** Shows the translucent back button when given. */
  onBack?: () => void;
  backLabel?: string;
  /** Trailing hero slot (workspace switch, status pill, …). */
  right?: React.ReactNode;
  children: React.ReactNode;
  /** Body fills remaining height (fixed, non-scrolling screens). Default true. */
  fill?: boolean;
  bodyStyle?: StyleProp<ViewStyle>;
  heroStyle?: StyleProp<ViewStyle>;
}

/**
 * The marshal flow's screen scaffold: a deep-green hero (eyebrow / title /
 * subtitle, optional translucent back button and right slot) over a cream body
 * with big rounded top corners. One place for the header + back-button + body
 * shape that three screens used to each reimplement with raw literals.
 */
export function ScreenHero({
  eyebrow,
  title,
  subtitle,
  onBack,
  backLabel = "Back",
  right,
  children,
  fill = true,
  bodyStyle,
  heroStyle,
}: ScreenHeroProps) {
  return (
    <>
      <View
        style={[
          {
            backgroundColor: semantic.colors.brand,
            paddingHorizontal: spacing.xl,
            paddingTop: spacing.lg,
            paddingBottom: spacing.xl3,
          },
          heroStyle,
        ]}
      >
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
          {onBack ? <GlassButton onPress={onBack} accessibilityLabel={backLabel} /> : null}
          <View style={{ flex: 1 }}>
            {eyebrow ? (
              <Text
                variant="eyebrow"
                font="display"
                numberOfLines={1}
                style={{
                  color: semantic.colors.textInverseSoft,
                  textTransform: "uppercase",
                  letterSpacing: wideTrackingFor(fontSize.sm),
                }}
              >
                {eyebrow}
              </Text>
            ) : null}
            <Text variant="heading" style={{ color: semantic.colors.textInverse, marginTop: spacing.xs }} numberOfLines={2}>
              {title}
            </Text>
          </View>
          {right ?? null}
        </View>
        {subtitle != null ? (
          typeof subtitle === "string" ? (
            <Text variant="caption" style={{ color: semantic.colors.textInverseMuted, marginTop: spacing.smd }}>
              {subtitle}
            </Text>
          ) : (
            <View style={{ marginTop: spacing.smd }}>{subtitle}</View>
          )
        ) : null}
      </View>

      <View
        style={[
          {
            flex: fill ? 1 : undefined,
            backgroundColor: semantic.colors.background,
            borderTopLeftRadius: radius.xl4,
            borderTopRightRadius: radius.xl4,
            paddingHorizontal: spacing.xl,
            paddingTop: spacing.xl5,
            paddingBottom: spacing.xl5,
            gap: spacing.lgx,
          },
          bodyStyle,
        ]}
      >
        {children}
      </View>
    </>
  );
}
