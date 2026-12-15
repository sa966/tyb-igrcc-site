import React, { useEffect } from "react";
import type { StyleProp, ViewStyle } from "react-native";
import Animated, {
  FadeIn,
  FadeInDown,
  useAnimatedStyle,
  useSharedValue,
  withSequence,
  withSpring,
  withTiming,
} from "react-native-reanimated";
import { useReduceMotion } from "@tyb/ui-native";

/** Staggered fade + small rise for cards and sections. Reduce Motion turns it
 *  into a short plain fade (no slide, no spring). Mirrors the news feed. */
export function Entrance({
  index = 0,
  children,
  style,
}: {
  index?: number;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  const reduce = useReduceMotion();
  const delay = Math.min(index, 6) * 45;
  const entering = reduce
    ? FadeIn.duration(160)
    : FadeInDown.delay(delay).springify().damping(20).stiffness(180).mass(0.9);
  return (
    <Animated.View entering={entering} style={style}>
      {children}
    </Animated.View>
  );
}

/** Crossfade/slide a block whenever `trigger` changes (e.g. the focused
 *  player). Keyed remount so the entrance replays; a quiet fade under Reduce
 *  Motion. */
export function Crossfade({
  trigger,
  children,
  style,
}: {
  trigger: React.Key;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  const reduce = useReduceMotion();
  const entering = reduce ? FadeIn.duration(140) : FadeIn.duration(220);
  return (
    <Animated.View key={trigger} entering={entering} style={style}>
      {children}
    </Animated.View>
  );
}

/** Wraps content and spring-"pops" it (dip, then settle) each time `popKey`
 *  changes to a new truthy value — a score tile the moment it's chosen. Still
 *  under Reduce Motion. */
export function Pop({
  popKey,
  children,
  style,
}: {
  popKey: string | number | null;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  const reduce = useReduceMotion();
  const scale = useSharedValue(1);
  useEffect(() => {
    if (reduce || popKey == null) return;
    scale.value = withSequence(
      withTiming(0.9, { duration: 70 }),
      withSpring(1, { damping: 10, stiffness: 320, mass: 0.7 }),
    );
  }, [popKey, reduce, scale]);
  const animated = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  return <Animated.View style={[style, animated]}>{children}</Animated.View>;
}
