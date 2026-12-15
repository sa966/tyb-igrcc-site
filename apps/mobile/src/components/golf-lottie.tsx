import React from "react";
import { View, type StyleProp, type ViewStyle } from "react-native";
import { LinearGradient } from "expo-linear-gradient";
import { palette } from "@tyb/tokens";

type LottieComponent = React.ComponentType<{
  source: unknown;
  autoPlay?: boolean;
  loop?: boolean;
  resizeMode?: "cover" | "contain" | "center";
  style?: StyleProp<ViewStyle>;
}>;

/**
 * Loaded on demand: an app build without the native Lottie view (an older
 * install receiving an over-the-air update) must not fail at import time.
 */
function loadLottie(): LottieComponent | null {
  try {
    return require("lottie-react-native").default as LottieComponent;
  } catch {
    return null;
  }
}

/** Shown instead of the animation when it can't run: a calm fairway gradient. */
function Fallback({ style }: { style?: StyleProp<ViewStyle> }) {
  return (
    <LinearGradient
      colors={[palette.fairway[700], palette.fairway[500], palette.fairway[800]]}
      style={style}
    />
  );
}

class LottieBoundary extends React.Component<{ fallback: React.ReactNode; children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/** The golf-course animation from the website, looping. Purely decorative. */
export function GolfLottie({ style }: { style?: StyleProp<ViewStyle> }) {
  const Lottie = React.useMemo(loadLottie, []);
  const fallback = <Fallback style={{ width: "100%", height: "100%" }} />;
  return (
    <View style={style} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {Lottie ? (
        <LottieBoundary fallback={fallback}>
          <Lottie
            source={require("../../assets/animations/golf-course.json")}
            autoPlay
            loop
            resizeMode="cover"
            style={{ width: "100%", height: "100%" }}
          />
        </LottieBoundary>
      ) : (
        fallback
      )}
    </View>
  );
}
