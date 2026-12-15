import React, { useEffect, useState } from "react";
import { Animated, Easing, Image, PanResponder, View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { Text, useReduceMotion } from "@tyb/ui-native";
import { projectMomentum, springs } from "@tyb/tokens";
import type { Achievement } from "@tyb/schema";
import { AchievementIcon, tierFor } from "./tiers";

const CREST = require("../../../assets/images/crest-transparent.png");

/** Degrees of rotation per point dragged. */
const DEG_PER_PT = 0.7;
const PERSPECTIVE = 900;

export interface AchievementBadgeProps {
  achievement: Pick<Achievement, "key" | "category" | "icon_name" | "name" | "share_code">;
  size?: number;
  /** Spin in on mount (a few turns decelerating to the front face). */
  spinIn?: boolean;
  /** Drag/flick to rotate; idle float. */
  interactive?: boolean;
  /** Not earned yet: muted stone finish instead of the tier colours. */
  locked?: boolean;
}

const LOCKED_TIER = {
  label: "Locked",
  face: ["#C9CCC8", "#8D928E"] as [string, string],
  rim: ["#ECEEEB", "#7C817D"] as [string, string],
  ink: "#FFFFFF",
  soft: "#EEF0ED",
};

/**
 * 2.5D achievement coin: a front face (tier gradient + icon) and a back face
 * (club crest) on one rotateY axis with perspective, so it reads as a real
 * object turning in space. Spins in when unlocked, then floats; drag rotates
 * it 1:1 and a flick keeps spinning with the gesture's momentum before
 * settling on the nearest face. Reduce Motion: static front face.
 */
export function AchievementBadge({ achievement, size = 168, spinIn = false, interactive = false, locked = false }: AchievementBadgeProps) {
  const reduceMotion = useReduceMotion();
  const tier = locked ? LOCKED_TIER : tierFor(achievement);

  const [angle] = useState(() => new Animated.Value(spinIn && !reduceMotion ? -1080 : 0));
  const [float] = useState(() => new Animated.Value(0));
  const [shine] = useState(() => new Animated.Value(0));
  const [dragStart] = useState(() => ({ value: 0 }));
  const animated = !reduceMotion;

  // Spin in, then a shine sweep.
  useEffect(() => {
    if (!animated) {
      angle.setValue(0);
      return;
    }
    const sweep = Animated.timing(shine, { toValue: 1, duration: 900, easing: Easing.inOut(Easing.quad), useNativeDriver: true });
    if (spinIn) {
      Animated.sequence([
        Animated.timing(angle, { toValue: -12, duration: 1500, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
        Animated.spring(angle, { toValue: 0, ...springs.momentum, useNativeDriver: true }),
      ]).start(() => {
        shine.setValue(0);
        sweep.start();
      });
    } else {
      sweep.start();
    }
  }, [animated, spinIn, angle, shine]);

  // Gentle idle float — slow, small, and stops under Reduce Motion.
  useEffect(() => {
    if (!animated || !interactive) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(float, { toValue: 1, duration: 2200, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
        Animated.timing(float, { toValue: 0, duration: 2200, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [animated, interactive, float]);

  // Built once; callbacks only touch animated values when a gesture fires.
  const [pan] = useState(() =>
    PanResponder.create({
      onMoveShouldSetPanResponder: (_e, g) => Math.abs(g.dx) > 6 && Math.abs(g.dx) > Math.abs(g.dy),
      onPanResponderGrant: () => {
        angle.stopAnimation((v) => {
          dragStart.value = v;
        });
      },
      onPanResponderMove: (_e, g) => {
        angle.setValue(dragStart.value + g.dx * DEG_PER_PT);
      },
      onPanResponderRelease: (_e, g) => {
        const current = dragStart.value + g.dx * DEG_PER_PT;
        const velocity = g.vx * 1000 * DEG_PER_PT; // deg/s
        // Land where the flick was heading, on whichever face is nearest.
        const projected = current + projectMomentum(velocity, 0.996);
        const target = Math.round(projected / 180) * 180;
        Animated.spring(angle, { toValue: target, velocity, ...springs.momentum, useNativeDriver: true }).start();
      },
      onPanResponderTerminate: () => {
        Animated.spring(angle, { toValue: 0, ...springs.default, useNativeDriver: true }).start();
      },
    }),
  );

  const turn = Animated.modulo(Animated.add(angle, 360 * 1000), 360);
  const frontRotate = turn.interpolate({ inputRange: [0, 360], outputRange: ["0deg", "360deg"] });
  const backRotate = turn.interpolate({ inputRange: [0, 360], outputRange: ["180deg", "540deg"] });
  // Faces swap at 90°/270° — opacity as well as backface-visibility, since
  // Android doesn't always honour the latter.
  const frontOpacity = turn.interpolate({ inputRange: [0, 89.9, 90, 270, 270.1, 360], outputRange: [1, 1, 0, 0, 1, 1] });
  const backOpacity = turn.interpolate({ inputRange: [0, 89.9, 90, 270, 270.1, 360], outputRange: [0, 0, 1, 1, 0, 0] });
  // Slightly narrower near edge-on, which sells the coin's thickness.
  const edgeScale = turn.interpolate({ inputRange: [0, 90, 180, 270, 360], outputRange: [1, 0.96, 1, 0.96, 1] });
  const lift = float.interpolate({ inputRange: [0, 1], outputRange: [0, -6] });
  const shadowScale = float.interpolate({ inputRange: [0, 1], outputRange: [1, 0.85] });
  const shineX = shine.interpolate({ inputRange: [0, 1], outputRange: [-size, size] });

  const rim = Math.round(size * 0.06);
  const face = size - rim * 2;

  const coinFace = (side: "front" | "back") => (
    <LinearGradient
      colors={tier.rim}
      start={{ x: 0.15, y: 0 }}
      end={{ x: 0.85, y: 1 }}
      style={{ width: size, height: size, borderRadius: size / 2, alignItems: "center", justifyContent: "center" }}
    >
      <LinearGradient
        colors={side === "front" ? tier.face : ["#1B5E3A", "#0D2B1A"]}
        start={{ x: 0.2, y: 0 }}
        end={{ x: 0.8, y: 1 }}
        style={{
          width: face,
          height: face,
          borderRadius: face / 2,
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden",
          borderWidth: 2,
          borderColor: "rgba(255,255,255,0.35)",
        }}
      >
        {side === "front" ? (
          <>
            <AchievementIcon achievement={achievement} size={face * 0.42} strokeWidth={2} color={tier.ink} />
            <Text variant="caption" style={{ marginTop: 6, color: tier.ink, fontWeight: "800", letterSpacing: 1.6, fontSize: 10, textTransform: "uppercase", opacity: 0.85 }}>
              {tier.label}
            </Text>
            {animated ? (
              <Animated.View
                pointerEvents="none"
                style={{ position: "absolute", top: -face * 0.25, bottom: -face * 0.25, width: face * 0.35, transform: [{ translateX: shineX }, { rotate: "20deg" }] }}
              >
                <LinearGradient
                  colors={["rgba(255,255,255,0)", "rgba(255,255,255,0.45)", "rgba(255,255,255,0)"]}
                  start={{ x: 0, y: 0.5 }}
                  end={{ x: 1, y: 0.5 }}
                  style={{ flex: 1 }}
                />
              </Animated.View>
            ) : null}
          </>
        ) : (
          <>
            <Image source={CREST} style={{ width: face * 0.55, height: face * 0.55 }} resizeMode="contain" />
            <Text variant="caption" style={{ marginTop: 4, color: "#F1FBF4", fontWeight: "800", letterSpacing: 1.6, fontSize: 10 }}>
              TYB GOLF
            </Text>
            {achievement.share_code ? (
              <Text variant="caption" style={{ color: "rgba(241,251,244,0.7)", fontSize: 9, letterSpacing: 1.2 }}>
                {achievement.share_code}
              </Text>
            ) : null}
          </>
        )}
      </LinearGradient>
    </LinearGradient>
  );

  const faceStyle = { position: "absolute" as const, backfaceVisibility: "hidden" as const };

  return (
    <View
      {...(interactive && animated ? pan.panHandlers : {})}
      accessible
      accessibilityRole="image"
      accessibilityLabel={`${achievement.name} badge${interactive && animated ? ", drag to spin" : ""}`}
      style={{ width: size, height: size + 24, alignItems: "center" }}
    >
      <Animated.View style={{ width: size, height: size, transform: [{ translateY: lift }] }}>
        <Animated.View style={[faceStyle, { opacity: frontOpacity, transform: [{ perspective: PERSPECTIVE }, { rotateY: frontRotate }, { scaleX: edgeScale }] }]}>
          {coinFace("front")}
        </Animated.View>
        <Animated.View style={[faceStyle, { opacity: backOpacity, transform: [{ perspective: PERSPECTIVE }, { rotateY: backRotate }, { scaleX: edgeScale }] }]}>
          {coinFace("back")}
        </Animated.View>
      </Animated.View>
      {/* Ground shadow — shrinks as the coin floats up. */}
      <Animated.View
        style={{
          marginTop: 10,
          width: size * 0.55,
          height: 10,
          borderRadius: 999,
          backgroundColor: "rgba(18,53,36,0.18)",
          transform: [{ scaleX: shadowScale }],
        }}
      />
    </View>
  );
}
