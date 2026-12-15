import React, { useEffect, useState } from "react";
import { Animated, Easing, StyleSheet, View } from "react-native";

const COLORS = ["#E0B355", "#2E8B57", "#F4F1E8", "#C9962B", "#3FA56C", "#D9534F"];

interface Particle {
  dx: number;
  dy: number;
  fall: number;
  spin: number;
  w: number;
  h: number;
  color: string;
  delay: number;
}

function makeParticles(count: number): Particle[] {
  return Array.from({ length: count }, (_, i) => {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 1.1; // mostly upward fan
    const speed = 120 + Math.random() * 140;
    return {
      dx: Math.cos(angle) * speed,
      dy: Math.sin(angle) * speed,
      fall: 220 + Math.random() * 120,
      spin: (Math.random() < 0.5 ? -1 : 1) * (360 + Math.random() * 540),
      w: 5 + Math.random() * 4,
      h: 8 + Math.random() * 6,
      color: COLORS[i % COLORS.length],
      delay: Math.random() * 0.12,
    };
  });
}

/**
 * One-shot confetti burst from the centre. Every particle is driven by a
 * single shared progress value (native driver), so ~40 pieces cost one
 * animation. Arcs up and out, then falls with gravity and fades.
 */
export function Confetti({ count = 40, fire }: { count?: number; fire: boolean }) {
  const [particles] = useState(() => makeParticles(count));
  const [progress] = useState(() => new Animated.Value(0));

  useEffect(() => {
    if (!fire) return;
    progress.setValue(0);
    Animated.timing(progress, { toValue: 1, duration: 1800, easing: Easing.linear, useNativeDriver: true }).start();
  }, [fire, progress]);

  if (!fire) return null;

  return (
    <View pointerEvents="none" style={[StyleSheet.absoluteFill, { alignItems: "center", justifyContent: "center" }]}>
      {particles.map((p, i) => {
        const start = p.delay;
        // Position along a ballistic arc: outward velocity decays, gravity adds.
        const steps = [start, start + 0.15, start + 0.35, 0.65, 1];
        const t = steps.map((s) => Math.max(0, (s - start) / (1 - start)));
        const x = t.map((k) => p.dx * (1 - Math.pow(1 - k, 2)));
        const y = t.map((k) => p.dy * (1 - Math.pow(1 - k, 2)) + p.fall * k * k);
        return (
          <Animated.View
            key={i}
            style={{
              position: "absolute",
              width: p.w,
              height: p.h,
              borderRadius: 1.5,
              backgroundColor: p.color,
              opacity: progress.interpolate({ inputRange: [0, start, start + 0.01, 0.75, 1], outputRange: [0, 0, 1, 1, 0] }),
              transform: [
                { translateX: progress.interpolate({ inputRange: steps, outputRange: x }) },
                { translateY: progress.interpolate({ inputRange: steps, outputRange: y }) },
                { rotate: progress.interpolate({ inputRange: [0, 1], outputRange: ["0deg", `${p.spin}deg`] }) },
              ],
            }}
          />
        );
      })}
    </View>
  );
}
