import React, { useEffect, useState } from "react";
import { Animated, Easing, Modal, Pressable, View, type StyleProp, type ViewStyle } from "react-native";
import { radius, semantic, shadows, spacing, springs } from "@tyb/tokens";
import { useReduceMotion } from "../motion/useReduceMotion";

export interface DialogProps {
  visible: boolean;
  /** Back button / scrim tap. Omit to make the dialog non-dismissable. */
  onDismiss?: () => void;
  /** Tapping the dimmed backdrop dismisses (default true when onDismiss set). */
  dismissOnBackdrop?: boolean;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  /** Accessibility label for the dialog surface. */
  accessibilityLabel?: string;
  /** Fires once the close animation finishes and the Modal has unmounted. */
  onClosed?: () => void;
}

/**
 * Themed modal surface — the base for every dialog in the app (alerts,
 * confirmations, celebrations). The scrim fades while the card springs up
 * from slightly smaller and leaves the same way; with Reduce Motion it
 * only fades. Content is entirely the caller's.
 */
export function Dialog({ visible, onDismiss, dismissOnBackdrop = true, children, style, accessibilityLabel, onClosed }: DialogProps) {
  const reduceMotion = useReduceMotion();
  const [mounted, setMounted] = useState(visible);
  if (visible && !mounted) setMounted(true);
  const [progress] = useState(() => new Animated.Value(0));

  useEffect(() => {
    if (!mounted) return;
    progress.stopAnimation();
    const anim =
      visible && !reduceMotion
        ? Animated.spring(progress, { toValue: 1, ...springs.default, useNativeDriver: true })
        : Animated.timing(progress, {
            toValue: visible ? 1 : 0,
            duration: visible ? 180 : 150,
            easing: Easing.out(Easing.quad),
            useNativeDriver: true,
          });
    anim.start(({ finished }) => {
      if (finished && !visible) {
        setMounted(false);
        onClosed?.();
      }
    });
  }, [visible, mounted, reduceMotion, progress, onClosed]);

  const scale = reduceMotion ? 1 : progress.interpolate({ inputRange: [0, 1], outputRange: [0.94, 1] });

  return (
    <Modal visible={mounted} transparent animationType="none" statusBarTranslucent onRequestClose={() => onDismiss?.()}>
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: spacing.xl }}>
        <Animated.View
          pointerEvents="none"
          style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: semantic.colors.overlay, opacity: progress }}
        />
        <Pressable
          style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0 }}
          onPress={dismissOnBackdrop && onDismiss ? onDismiss : undefined}
          accessible={false}
          importantForAccessibility="no"
        />
        <Animated.View
          accessibilityViewIsModal
          accessibilityLabel={accessibilityLabel}
          style={[
            {
              width: "100%",
              maxWidth: 380,
              borderRadius: radius.xl4,
              backgroundColor: semantic.colors.surface,
              padding: spacing.xl,
              opacity: progress,
              transform: [{ scale }],
              ...shadows.sheet,
            },
            style,
          ]}
        >
          {children}
        </Animated.View>
      </View>
    </Modal>
  );
}
