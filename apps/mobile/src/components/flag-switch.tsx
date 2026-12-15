import React from "react";
import { View } from "react-native";
import { useFeatureFlag, useFeatureFlagsReady, type FeatureKey } from "../lib/feature-flags";

/** A screen that is `On` when the feature flag is on for this phone, else
 *  `Off`. Blank (black, like the auth backgrounds) for the moment it takes
 *  the flags to load, so nobody sees one screen flip to the other. */
export function flagSwitch(flag: FeatureKey, On: React.ComponentType, Off: React.ComponentType) {
  return function FlaggedScreen() {
    const ready = useFeatureFlagsReady();
    const { enabled } = useFeatureFlag(flag);
    if (!ready) return <View style={{ flex: 1, backgroundColor: "#000" }} />;
    return enabled ? <On /> : <Off />;
  };
}
