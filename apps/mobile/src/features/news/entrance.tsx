import React from "react";
import type { StyleProp, ViewStyle } from "react-native";
import Animated, { FadeIn, FadeInDown } from "react-native-reanimated";
import { useReduceMotion } from "@tyb/ui-native";

/** Staggered spring-in for feed cards and detail sections. With Reduce
 *  Motion on it becomes a short plain fade (no slide, no spring). */
export function Entrance({ index = 0, children, style }: { index?: number; children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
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
