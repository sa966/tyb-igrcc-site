import React from "react";
import { StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { isProduction, isStaging } from "@tyb/config";

export function EnvBadge() {
  const insets = useSafeAreaInsets();
  if (isProduction()) return null;
  const label = isStaging() ? "STAGING" : "DEV";
  const color = isStaging() ? "#7C3AED" : "#2563EB";
  return (
    <View
      pointerEvents="none"
      style={[styles.container, { top: insets.top + 6, backgroundColor: color }]}
    >
      <Text style={styles.text}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    position: "absolute",
    right: 12,
    zIndex: 100,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 999,
  },
  text: {
    color: "#FFFFFF",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
});
