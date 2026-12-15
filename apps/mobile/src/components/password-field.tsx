import React, { useState } from "react";

import { Eye, EyeOff } from "lucide-react-native";
import { semantic } from "@tyb/tokens";
import { Field, Pressable, type FieldProps } from "@tyb/ui-native";

type PasswordFieldProps = Omit<FieldProps, "secureTextEntry" | "trailing">;

/**
 * Password input with an inline show/hide toggle. The eye button gets a
 * generous `hitSlop` so it's tappable without precision aiming, and exposes
 * its current state through an accessibility label.
 */
export function PasswordField({ inverted, ...rest }: PasswordFieldProps) {
  const [visible, setVisible] = useState(false);
  const eyeColor = inverted ? "rgba(255,255,255,0.85)" : semantic.colors.brand;
  return (
    <Field
      {...rest}
      inverted={inverted}
      secureTextEntry={!visible}
      trailing={
        <Pressable
          hitSlop={10}
          accessibilityRole="button"
          accessibilityLabel={visible ? "Hide password" : "Show password"}
          onPress={() => setVisible((v) => !v)}
        >
          {visible ? (
            <EyeOff size={18} strokeWidth={2.4} color={eyeColor} />
          ) : (
            <Eye size={18} strokeWidth={2.4} color={eyeColor} />
          )}
        </Pressable>
      }
    />
  );
}