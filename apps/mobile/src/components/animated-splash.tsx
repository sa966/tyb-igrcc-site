import React, { useEffect, useState } from "react";
import { Animated, Easing, Image, StyleSheet, View } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import * as SplashScreen from "expo-splash-screen";
import { Text, useReduceMotion } from "@tyb/ui-native";
import { spring, springs } from "@tyb/tokens";
import { useAuth } from "../lib/auth-context";
import { brand } from "../lib/brand";

// Must match app.json → expo-splash-screen so the native splash hands over
// to this one without a visible jump: same flat colour, same image drawn at
// the same size in the same place.
const SPLASH_BG = "#123524";
const SPLASH_IMAGE_SIZE = 180;
const splashImage = require("../../assets/images/splash-icon.png");

/** Shortest time the brand moment stays up, so it never just flickers. */
const MIN_VISIBLE_MS = 1200;
/** Never hold the app hostage if auth restore hangs. */
const MAX_VISIBLE_MS = 4000;

const EMBLEM_SETTLE = spring(0.55, 0.85);

/**
 * Branded launch sequence painted over the app as it boots. Starts as an
 * exact copy of the native splash (emblem on deep green), then: a soft glow
 * blooms behind the emblem, the emblem eases up and settles with a gentle
 * spring, "TYB Golf" and the club name rise in, and a gold rule draws
 * across. Once the session restore is done (and the minimum time has
 * passed) it lifts away to reveal the app. Reduce Motion: a plain fade.
 */
export function AnimatedSplash() {
  const { status } = useAuth();
  const reduceMotion = useReduceMotion();
  const [visible, setVisible] = useState(true);
  const [minElapsed, setMinElapsed] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const [intro] = useState(() => new Animated.Value(0));
  const [emblem] = useState(() => new Animated.Value(0));
  const [outro] = useState(() => new Animated.Value(0));

  useEffect(() => {
    const min = setTimeout(() => setMinElapsed(true), MIN_VISIBLE_MS);
    const max = setTimeout(() => setTimedOut(true), MAX_VISIBLE_MS);
    return () => {
      clearTimeout(min);
      clearTimeout(max);
    };
  }, []);

  useEffect(() => {
    if (reduceMotion) {
      intro.setValue(1);
      emblem.setValue(1);
      return;
    }
    Animated.parallel([
      Animated.timing(intro, { toValue: 1, duration: 700, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
      Animated.sequence([
        Animated.delay(120),
        Animated.spring(emblem, { toValue: 1, ...EMBLEM_SETTLE, useNativeDriver: true }),
      ]),
    ]).start();
  }, [reduceMotion, intro, emblem]);

  const ready = (minElapsed && status !== "loading") || timedOut;
  useEffect(() => {
    if (!ready) return;
    const anim = reduceMotion
      ? Animated.timing(outro, { toValue: 1, duration: 220, useNativeDriver: true })
      : Animated.spring(outro, { toValue: 1, ...springs.default, useNativeDriver: true });
    anim.start(() => setVisible(false));
  }, [ready, reduceMotion, outro]);

  if (!visible) return null;

  const fade = (from: number, to: number) => intro.interpolate({ inputRange: [from, to], outputRange: [0, 1], extrapolate: "clamp" });
  const rise = (from: number, to: number, distance: number) =>
    intro.interpolate({ inputRange: [from, to], outputRange: [distance, 0], extrapolate: "clamp" });

  return (
    <Animated.View
      pointerEvents={ready ? "none" : "auto"}
      // The first frame is the native splash; only now let the OS one go.
      onLayout={() => SplashScreen.hideAsync().catch(() => {})}
      style={[
        StyleSheet.absoluteFill,
        {
          zIndex: 100,
          elevation: 100,
          backgroundColor: SPLASH_BG,
          alignItems: "center",
          justifyContent: "center",
          opacity: outro.interpolate({ inputRange: [0, 1], outputRange: [1, 0] }),
          transform: reduceMotion ? [] : [{ scale: outro.interpolate({ inputRange: [0, 1], outputRange: [1, 1.06] }) }],
        },
      ]}
    >
      <Animated.View style={[StyleSheet.absoluteFill, { opacity: fade(0, 0.8) }]}>
        <LinearGradient
          colors={["rgba(46,139,87,0.55)", "rgba(18,53,36,0)"]}
          start={{ x: 0.5, y: 0.35 }}
          end={{ x: 0.5, y: 0.95 }}
          style={StyleSheet.absoluteFill}
        />
      </Animated.View>

      <Animated.View
        style={{
          transform: [
            { translateY: emblem.interpolate({ inputRange: [0, 1], outputRange: [0, -36] }) },
            { scale: emblem.interpolate({ inputRange: [0, 1], outputRange: [1, 0.92] }) },
          ],
        }}
      >
        <Image source={splashImage} style={{ width: SPLASH_IMAGE_SIZE, height: SPLASH_IMAGE_SIZE }} resizeMode="contain" />
      </Animated.View>

      <View style={{ position: "absolute", top: "50%", marginTop: SPLASH_IMAGE_SIZE / 2 - 4, alignItems: "center", width: "100%" }}>
        <Animated.View style={{ opacity: fade(0.35, 0.8), transform: [{ translateY: rise(0.35, 0.8, 12) }] }}>
          <Text variant="displayLg" font="display" style={{ color: "#fff", textAlign: "center" }}>
            {brand.name}
          </Text>
        </Animated.View>
        <Animated.View
          style={{
            marginTop: 10,
            height: 2,
            width: 64,
            borderRadius: 1,
            backgroundColor: "#E0B355",
            opacity: fade(0.5, 0.9),
            transform: [{ scaleX: intro.interpolate({ inputRange: [0.5, 1], outputRange: [0, 1], extrapolate: "clamp" }) }],
          }}
        />
        <Animated.View style={{ marginTop: 10, opacity: fade(0.6, 1), transform: [{ translateY: rise(0.6, 1, 8) }] }}>
          <Text variant="caption" style={{ color: "rgba(255,255,255,0.72)", textAlign: "center", letterSpacing: 1.6, textTransform: "uppercase" }}>
            {brand.fullName}
          </Text>
        </Animated.View>
      </View>
    </Animated.View>
  );
}
