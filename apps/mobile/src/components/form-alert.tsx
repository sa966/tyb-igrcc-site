import React from "react";
import { View } from "react-native";
import { AlertCircle } from "lucide-react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Text } from "@tyb/ui-native";

interface FormAlertProps {
  message: string;
  /** Optional technical/secondary detail shown under the friendly message. */
  detail?: string;
  /** Dark theme for auth overlay (glass card) backgrounds. */
  inverted?: boolean;
}

/**
 * Inline form error. Renders as a soft rounded banner with an alert icon so
 * failures feel like guidance rather than a raw wall of red text; on dark
 * auth screens it becomes a translucent terracotta chip that matches the
 * glass card.
 */
export function FormAlert({ message, detail, inverted }: FormAlertProps) {
  const background = inverted ? "rgba(180, 71, 31, 0.16)" : semantic.colors.dangerSoft;
  const border = inverted ? "rgba(180, 71, 31, 0.45)" : "rgba(180, 71, 31, 0.25)";
  const color = inverted ? "#FFE9E0" : semantic.colors.danger;
  return (
    <View
      accessibilityRole="alert"
      style={{
        flexDirection: "row",
        alignItems: "flex-start",
        gap: spacing.mdg,
        borderRadius: radius.xl,
        borderWidth: 1,
        borderColor: border,
        backgroundColor: background,
        paddingVertical: spacing.mdg,
        paddingHorizontal: spacing.lgx,
      }}
    >
      <AlertCircle size={16} strokeWidth={2.4} color={color} style={{ marginTop: 2 }} />
      <View style={{ flex: 1, gap: 2 }}>
        <Text variant="caption" style={{ color, lineHeight: 17, fontWeight: "600", flexShrink: 1 }}>
          {message}
        </Text>
        {detail ? (
          <Text variant="meta" style={{ color, opacity: 0.85 }}>
            {detail}
          </Text>
        ) : null}
      </View>
    </View>
  );
}