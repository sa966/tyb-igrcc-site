import { forwardRef, useCallback, useState } from "react";
import {
  Animated,
  Easing,
  Pressable as RNPressable,
  StyleSheet,
  type GestureResponderEvent,
  type LayoutChangeEvent,
  type PressableProps,
  type PressableStateCallbackType,
  type StyleProp,
  type View,
  type ViewStyle,
} from "react-native";
import { pressFeedback, springs } from "@tyb/tokens";
import { useReduceMotion } from "../motion/useReduceMotion";
import { tapTick } from "../feedback/haptics";
import { isUiRevamp } from "../ui-mode";

/** Touch forgiveness added around every control unless the caller sets its own. */
const DEFAULT_HIT_SLOP = 8;
/** Smallest comfortable touch target (iOS 44 pt, Android 48 dp): a control drawn
 *  smaller than this gets the difference as invisible hit slop. */
const MIN_TARGET = 44;

const AnimatedPressable = Animated.createAnimatedComponent(RNPressable);

export interface PressableScaleProps extends PressableProps {
  /** Fixed press scale. By default it's derived from the element's width so
   *  every control shrinks by about the same few points: a small button
   *  dips to 0.97, a full-width card barely moves. */
  pressScale?: number;
  /** Turn the scale off (e.g. full-screen scrims). Keeps everything else. */
  scaleDisabled?: boolean;
  /** Light haptic tick on press. On by default; pass `false` where a screen
   *  already fires its own cue (e.g. score keys). */
  haptic?: boolean;
}

/**
 * Drop-in `Pressable` with physical press feedback: it dips the instant a
 * finger lands (not on release) and springs back when it lifts. The spring
 * starts from wherever the dip got to, so quick taps and press-drag-cancel
 * never jump. Reduce Motion swaps the scale for an opacity dip.
 *
 * Accepts everything `Pressable` does, including function `style`/`children`.
 */
export const PressableScale = forwardRef<View, PressableScaleProps>(function PressableScale(
  { style, children, onPressIn, onPressOut, onLayout, onPress, disabled, pressScale, scaleDisabled, haptic = true, hitSlop, ...rest },
  ref,
) {
  const reduceMotion = useReduceMotion();
  const [progress] = useState(() => new Animated.Value(0));
  const [pressed, setPressed] = useState(false);
  const [targetScale, setTargetScale] = useState<number>(pressFeedback.minScale);
  const [slop, setSlop] = useState<number | { top: number; bottom: number; left: number; right: number }>(DEFAULT_HIT_SLOP);

  const handleLayout = useCallback(
    (e: LayoutChangeEvent) => {
      const { width, height } = e.nativeEvent.layout;
      if (isUiRevamp() && width > 0 && height > 0) {
        const x = Math.max(DEFAULT_HIT_SLOP, Math.ceil((MIN_TARGET - width) / 2));
        const y = Math.max(DEFAULT_HIT_SLOP, Math.ceil((MIN_TARGET - height) / 2));
        setSlop((prev) =>
          typeof prev === "object" && prev.left === x && prev.top === y
            ? prev
            : x === DEFAULT_HIT_SLOP && y === DEFAULT_HIT_SLOP
              ? DEFAULT_HIT_SLOP
              : { top: y, bottom: y, left: x, right: x },
        );
      }
      if (pressScale == null && width > 0) {
        const shrink = Math.min(1 - pressFeedback.minScale, pressFeedback.maxShrink / width);
        setTargetScale(1 - shrink);
      }
      onLayout?.(e);
    },
    [onLayout, pressScale],
  );

  const handlePressIn = useCallback(
    (e: GestureResponderEvent) => {
      setPressed(true);
      progress.stopAnimation();
      Animated.timing(progress, {
        toValue: 1,
        duration: pressFeedback.pressInMs,
        easing: Easing.out(Easing.quad),
        useNativeDriver: true,
      }).start();
      onPressIn?.(e);
    },
    [onPressIn, progress],
  );

  const handlePress = useCallback(
    (e: GestureResponderEvent) => {
      if (haptic) tapTick();
      onPress?.(e);
    },
    [haptic, onPress],
  );

  const handlePressOut = useCallback(
    (e: GestureResponderEvent) => {
      setPressed(false);
      progress.stopAnimation();
      Animated.spring(progress, { toValue: 0, ...springs.snappy, useNativeDriver: true }).start();
      onPressOut?.(e);
    },
    [onPressOut, progress],
  );

  const scaleTo = pressScale ?? targetScale;
  const feedback: Animated.WithAnimatedObject<ViewStyle> | null = disabled
    ? null
    : reduceMotion || scaleDisabled
      ? reduceMotion
        ? { opacity: progress.interpolate({ inputRange: [0, 1], outputRange: [1, pressFeedback.reducedMotionOpacity] }) }
        : null
      : { transform: [{ scale: progress.interpolate({ inputRange: [0, 1], outputRange: [1, scaleTo] }) }] };

  const state: PressableStateCallbackType = { pressed, hovered: false } as PressableStateCallbackType;
  const resolvedStyle = (typeof style === "function" ? style(state) : style) as StyleProp<ViewStyle>;
  const flat = StyleSheet.flatten(resolvedStyle) ?? {};
  const combinedStyle =
    feedback && "transform" in feedback && Array.isArray(flat.transform)
      ? [resolvedStyle, { transform: [...(flat.transform as object[]), ...(feedback.transform as object[])] }]
      : [resolvedStyle, feedback];

  return (
    <AnimatedPressable
      ref={ref}
      {...rest}
      disabled={disabled}
      hitSlop={hitSlop ?? slop}
      accessibilityRole={rest.accessibilityRole ?? (onPress ? "button" : undefined)}
      accessibilityState={{ ...(rest.accessibilityState ?? {}), disabled: Boolean(disabled) || rest.accessibilityState?.disabled }}
      onPress={onPress ? handlePress : undefined}
      onLayout={handleLayout}
      onPressIn={handlePressIn}
      onPressOut={handlePressOut}
      style={combinedStyle as StyleProp<ViewStyle>}
    >
      {typeof children === "function" ? children(state) : children}
    </AnimatedPressable>
  );
});
