import React, { useState } from "react";
import { TextInput, View, type TextInputProps, type StyleProp, type ViewStyle } from "react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text, inputTextStyle } from "./Text";
import { isUiRevamp } from "../ui-mode";

export interface FieldProps extends TextInputProps {
  icon?: React.ComponentType<{ size?: number; strokeWidth?: number; color?: string }>;
  /** Trailing action slot (e.g. "Show"). */
  trailing?: React.ReactNode;
  error?: string | null;
  label?: string;
  containerStyle?: StyleProp<ViewStyle>;
  /** Dark theme for auth overlay backgrounds. */
  inverted?: boolean;
}

/**
 * Text input styled per the TYB design system. Supports a leading icon and a
 * trailing element; screens add labels/validation via `error`.
 */
export function Field({
  icon: Icon,
  trailing,
  error,
  label,
  containerStyle,
  inverted,
  style,
  ...rest
}: FieldProps) {
  const [focused, setFocused] = useState(false);
  // Gold focus ring, like the website's inputs; errors stay red.
  const revamp = isUiRevamp();
  const borderColor = error
    ? semantic.colors.danger
    : focused
      ? (revamp ? semantic.colors.accent : semantic.colors.brand)
      : semantic.colors.borderLight;

  const labelColor = inverted ? "rgba(255,255,255,0.85)" : undefined;
  const inputBg = inverted ? "rgba(255,255,255,0.08)" : semantic.colors.surface;
  const inputBorder = inverted
    ? error
      ? semantic.colors.danger
      : focused
        ? (revamp ? semantic.colors.accentBright : semantic.colors.brand)
        : "rgba(255,255,255,0.2)"
    : borderColor;
  const inputColor = inverted ? "#fff" : semantic.colors.text;
  const iconColor = inverted ? "rgba(255,255,255,0.7)" : semantic.colors.textMuted;
  const placeholder = inverted ? "rgba(255,255,255,0.45)" : semantic.colors.textMuted;
  // The cursor/selection color needs to match the input's own text color —
  // brand green is invisible against the dark auth-screen video overlay.
  const selectionColor = inverted ? "#fff" : semantic.colors.brand;

  return (
    <View style={containerStyle}>
      {label ? (
        <Text variant="eyebrow" tone="textMuted" style={{ marginBottom: spacing.smd, color: labelColor }}>
          {label}
        </Text>
      ) : null}
      <View
        style={{
          flexDirection: "row",
          alignItems: "center",
          gap: spacing.mdg,
          borderRadius: radius.xl,
          borderWidth: revamp && (focused || error) ? 1.5 : 1,
          borderColor: inputBorder,
          backgroundColor: inputBg,
          minHeight: revamp ? 52 : undefined,
          paddingVertical: revamp ? spacing.md : spacing.lg,
          paddingHorizontal: spacing.lgx,
        }}
      >
        {Icon ? <Icon size={16} strokeWidth={2.4} color={iconColor} /> : null}
        <TextInput
          accessibilityLabel={label ?? rest.placeholder}
          placeholderTextColor={placeholder}
          selectionColor={selectionColor}
          cursorColor={selectionColor}
          {...rest}
          onFocus={(e) => {
            setFocused(true);
            rest.onFocus?.(e);
          }}
          onBlur={(e) => {
            setFocused(false);
            rest.onBlur?.(e);
          }}
          style={[
            {
              flex: 1,
              ...inputTextStyle(14, 600),
              color: inputColor,
              padding: 0,
            },
            style,
          ]}
        />
        {trailing}
      </View>
      {error ? (
        <Text variant="caption" tone="danger" style={{ marginTop: spacing.smd }}>
          {error}
        </Text>
      ) : null}
    </View>
  );
}
