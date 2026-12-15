import { useEffect, useState } from "react";
import { Animated, Pressable, type StyleProp, type ViewStyle } from "react-native";
import { semantic, springs } from "@tyb/tokens";
import { useReduceMotion } from "../motion/useReduceMotion";

export interface SwitchProps {
  value: boolean;
  onValueChange?: (next: boolean) => void;
  disabled?: boolean;
  size?: "sm" | "md";
  /** Track colour when on (defaults to brand). */
  onColor?: string;
  accessibilityLabel?: string;
  style?: StyleProp<ViewStyle>;
}

const SIZES = {
  sm: { width: 40, height: 24, thumb: 20 },
  md: { width: 50, height: 30, thumb: 26 },
} as const;

/**
 * The app's toggle. The thumb springs across (critically damped, starting
 * from wherever it is, so rapid taps never jump), the track colour
 * cross-fades, and pressing stretches the thumb a little toward where it's
 * going — the same "hint in the direction of the gesture" iOS does.
 * Reduce Motion snaps instead of springing.
 */
export function Switch({
  value,
  onValueChange,
  disabled,
  size = "md",
  onColor = semantic.colors.brand,
  accessibilityLabel,
  style,
}: SwitchProps) {
  const dims = SIZES[size];
  const reduceMotion = useReduceMotion();
  const [progress] = useState(() => new Animated.Value(value ? 1 : 0));
  const [press] = useState(() => new Animated.Value(0));

  useEffect(() => {
    progress.stopAnimation();
    if (reduceMotion) {
      progress.setValue(value ? 1 : 0);
      return;
    }
    Animated.spring(progress, { toValue: value ? 1 : 0, ...springs.snappy, useNativeDriver: false }).start();
  }, [value, reduceMotion, progress]);

  const setPressed = (down: boolean) => {
    if (reduceMotion) return;
    Animated.spring(press, { toValue: down ? 1 : 0, ...springs.snappy, useNativeDriver: false }).start();
  };

  const inset = (dims.height - dims.thumb) / 2;
  const stretch = 6;
  const travel = dims.width - dims.thumb - inset * 2;
  const thumbWidth = press.interpolate({ inputRange: [0, 1], outputRange: [dims.thumb, dims.thumb + stretch] });
  // When on, the stretched thumb grows to the left so it stays pinned right.
  const translateX = Animated.add(
    progress.interpolate({ inputRange: [0, 1], outputRange: [0, travel] }),
    Animated.multiply(press, progress.interpolate({ inputRange: [0, 1], outputRange: [0, -stretch] })),
  );

  return (
    <Pressable
      accessibilityRole="switch"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ checked: value, disabled: Boolean(disabled) }}
      disabled={disabled}
      hitSlop={8}
      onPressIn={() => setPressed(true)}
      onPressOut={() => setPressed(false)}
      onPress={() => onValueChange?.(!value)}
      style={[{ opacity: disabled ? 0.45 : 1 }, style]}
    >
      <Animated.View
        style={{
          width: dims.width,
          height: dims.height,
          borderRadius: dims.height / 2,
          justifyContent: "center",
          backgroundColor: progress.interpolate({
            inputRange: [0, 1],
            outputRange: [semantic.colors.borderLight, onColor],
          }),
        }}
      >
        <Animated.View
          style={{
            position: "absolute",
            left: inset,
            width: thumbWidth,
            height: dims.thumb,
            borderRadius: dims.thumb / 2,
            backgroundColor: semantic.colors.surface,
            transform: [{ translateX }],
            shadowColor: "#000",
            shadowOpacity: 0.18,
            shadowRadius: 3,
            shadowOffset: { width: 0, height: 1 },
            elevation: 2,
          }}
        />
      </Animated.View>
    </Pressable>
  );
}
