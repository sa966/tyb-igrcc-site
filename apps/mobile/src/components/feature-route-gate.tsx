import React from "react";
import { StyleSheet, View } from "react-native";
import { router, useSegments } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { PauseCircle } from "lucide-react-native";
import { EmptyState } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";
import { FEATURE_NAMES, UNAVAILABLE_MESSAGE, useFeatureFlag, type FeatureKey } from "../lib/feature-flags";

/** Which feature each screen belongs to ("player/book" -> booking). A whole
 *  workspace maps by its first segment (every starter screen). Screens not
 *  listed are never switched off. */
const SCREEN_FEATURES: Record<string, FeatureKey> = {
  "player/book": "tee_time_booking",
  "player/book-summary": "tee_time_booking",
  "player/invite-guest": "guest_invites",
  "player/transactions": "transactions",
  "player/bookings": "booking_history",
  "player/booking-detail": "booking_history",
  "player/profile-edit": "profile_editing",
  "player/play-setup": "rounds",
  "player/live-scoring": "rounds",
  "player/round-settings": "rounds",
  "player/rounds": "rounds",
  "player/round-detail": "rounds",
  "player/stats": "stats",
  "player/tournaments": "tournaments",
  "player/tournament-detail": "tournaments",
  "player/tournament-scoreboard": "tournament_scoreboard",
  "player/scoreboard": "tournament_scoreboard",
  "player/news": "club_news",
  "player/news-detail": "club_news",
  "player/notifications": "notifications",
  "player/notification-detail": "notifications",
  "player/support-new": "support_requests",
  "player/support-request": "support_requests",
  "player/membership": "membership",
  "player/membership-history": "membership",
  starter: "starter_desk",
  marshal: "marshal_scoring",
};

export function featureForSegments(segments: string[]): FeatureKey | null {
  return SCREEN_FEATURES[segments.slice(0, 2).join("/")] ?? SCREEN_FEATURES[segments[0] ?? ""] ?? null;
}

function Unavailable({ feature }: { feature: FeatureKey }) {
  const insets = useSafeAreaInsets();
  return (
    <View
      style={[
        StyleSheet.absoluteFill,
        { zIndex: 40, elevation: 40, backgroundColor: semantic.colors.background, justifyContent: "center", paddingHorizontal: spacing.xl, paddingTop: insets.top, paddingBottom: insets.bottom },
      ]}
    >
      <EmptyState
        icon={PauseCircle}
        iconTone="muted"
        title={`${FEATURE_NAMES[feature]} is temporarily unavailable`}
        hint={UNAVAILABLE_MESSAGE}
        action={{ label: router.canGoBack() ? "Go back" : "Go to home", onPress: () => (router.canGoBack() ? router.back() : router.replace("/")) }}
      />
    </View>
  );
}

/** Painted over the screen when its feature is switched off for this phone
 *  (System Settings -> Feature flags), so the player gets a clear message
 *  instead of a broken screen. */
export function FeatureRouteGate() {
  const segments = useSegments() as string[];
  const feature = featureForSegments(segments);
  // Hooks run every render; the key only matters when this screen has a feature.
  const { enabled } = useFeatureFlag(feature ?? "rounds");
  if (!feature || enabled) return null;
  return <Unavailable feature={feature} />;
}
