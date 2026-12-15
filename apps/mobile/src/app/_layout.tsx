import "../lib/debug";
import React, { useEffect, useState } from "react";
import { AppState } from "react-native";
import { Stack, router, useSegments } from "expo-router";
import { useFonts } from "expo-font";
import { StatusBar } from "expo-status-bar";
import * as SplashScreen from "expo-splash-screen";
import { PersistQueryClientProvider } from "@tanstack/react-query-persist-client";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { fontSources } from "../lib/fonts";
import { bootstrapClient } from "../lib/client";
import { persistOptions, queryClient } from "../lib/query-client";
import { AuthProvider, useAuth } from "../lib/auth-context";
import { loadRemoteConfig } from "../lib/remote-config";
import { useWatchRelay } from "../lib/watch-relay";
import { registerNotificationTapHandler, setNotificationTapAccount } from "../lib/notifications";
import { useConnectivity } from "../lib/use-connectivity";
import { flushPendingScoreSaves } from "../features/round/score-sync";
import { EnvBadge } from "../components/env-badge";
import { BiometricLockOverlay } from "../components/biometric-lock-overlay";
import { ForceUpdateOverlay } from "../components/force-update-overlay";
import { FeatureRouteGate } from "../components/feature-route-gate";
import { ForceUpdateOverlay as LegacyForceUpdateOverlay } from "../features/auth-legacy/force-update-overlay";
import { isFeatureEnabled, refreshFeatureFlags, startFeatureFlags, useFeatureFlag, useFeatureFlagsReady } from "../lib/feature-flags";
import { setUiRevamp } from "@tyb/ui-native";
import { DialogHost } from "@tyb/ui-native";
import { AchievementCelebrationHost } from "../features/achievements/AchievementCelebrationHost";
import { RenewalPromptHost } from "../features/membership/RenewalPromptHost";
import { ProfileCompletionHost } from "../features/profile-completion/ProfileCompletionHost";
import { AnimatedSplash } from "../components/animated-splash";

SplashScreen.preventAutoHideAsync().catch(() => {});

const errorUtils = (globalThis as { ErrorUtils?: { getGlobalHandler?: () => ((error: unknown, isFatal: boolean) => void) | undefined; setGlobalHandler: (handler: (error: unknown, isFatal: boolean) => void) => void } }).ErrorUtils;

if (errorUtils) {
  const prev = errorUtils.getGlobalHandler?.();
  errorUtils.setGlobalHandler((error: unknown, isFatal: boolean) => {
    const e = error as { stack?: unknown; message?: unknown };
    console.error("TYB_GLOBAL_ERROR stack=" + String(e?.stack ?? e?.message ?? error));
    prev?.(error, isFatal);
  });
}

bootstrapClient();
loadRemoteConfig().catch(() => {});
startFeatureFlags();

/** Flags can target players and account types, so ask again whenever
 *  someone signs in or out. */
function FeatureFlagsBootstrap() {
  const { status } = useAuth();
  useEffect(() => {
    if (status !== "loading") void refreshFeatureFlags();
  }, [status]);
  return null;
}

/** "background_updates" on: OTA updates download quietly and apply on the
 *  next launch; off: the original download-and-restart screen. */
function UpdateOverlay() {
  const ready = useFeatureFlagsReady();
  const { enabled } = useFeatureFlag("background_updates");
  if (!ready) return null;
  return enabled ? <ForceUpdateOverlay /> : <LegacyForceUpdateOverlay />;
}

/** The watch relay only serves the watch for a signed-in session that has
 *  cleared the biometric lock. */
function WatchRelayBootstrap() {
  const { status, biometricLockActive } = useAuth();
  useWatchRelay(status === "signedIn" && !biometricLockActive);
  return null;
}

/** Registers the push-notification tap handler once a session is restored —
 *  the round deeplink it may fire needs a live session to fetch and load the
 *  round (cold-start taps are covered by `getLastNotificationResponseAsync`
 *  inside `registerNotificationTapHandler`, which isn't run until here).
 *  Keeps the handler told which account is signed in, so taps are ignored
 *  while signed out and taps addressed to another account are dropped. */
function NotificationTapBootstrap() {
  const { status, profile } = useAuth();
  const accountId = status === "signedIn" ? profile?.id ?? null : null;
  useEffect(() => {
    setNotificationTapAccount(accountId);
    if (accountId) registerNotificationTapHandler();
  }, [accountId]);
  return null;
}

/** Sign-in/sign-up screens (all on the dark photo background). */
const AUTH_ROUTES = new Set(["welcome", "login", "register", "activate", "forgot-password", "reset-password"]);

/** Light status bar over the auth screens' dark background, and a signed-in
 *  user who lands on one (back gesture, deep link) goes to their home. */
function AuthRouteGuard() {
  const { status, workspace } = useAuth();
  const segments = useSegments();
  const onAuthRoute = AUTH_ROUTES.has(segments[0] ?? "");
  useEffect(() => {
    if (status === "signedIn" && onAuthRoute) router.replace(`/${workspace}`);
  }, [status, onAuthRoute, workspace]);
  return <StatusBar style={onAuthRoute ? "light" : "dark"} />;
}

/** How often a non-empty offline score queue is retried while online. */
const SCORE_SYNC_RETRY_MS = 30_000;

/** Drains the offline score queue app-wide: on sign-in, whenever
 *  connectivity returns, when the app comes back to the foreground, and
 *  periodically while online. `flushPendingScoreSaves` guards re-entry. */
function ScoreSyncBootstrap() {
  const { status } = useAuth();
  const { isConnected } = useConnectivity();
  const active = status === "signedIn" && isConnected;
  useEffect(() => {
    if (!active) return;
    void flushPendingScoreSaves();
    const timer = setInterval(() => void flushPendingScoreSaves(), SCORE_SYNC_RETRY_MS);
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") void flushPendingScoreSaves();
    });
    return () => {
      clearInterval(timer);
      sub.remove();
    };
  }, [active]);
  return null;
}

export default function RootLayout() {
  const [fontsLoaded, fontError] = useFonts(fontSources);
  // A font load failure must not leave the app stuck on the splash: render
  // anyway and let Text fall back to the system font.
  const fontsLoadedOrFailed = fontsLoaded || fontError != null;
  // "New app look" (feature flag `ui_revamp`): decided once, from the flags the
  // phone already has (cached, or fresh within 2.5 s on a first launch), and
  // held for the whole session so the screen never changes under the player.
  const flagsReady = useFeatureFlagsReady();
  const [lookDecided, setLookDecided] = useState(false);
  useEffect(() => {
    if (flagsReady && !lookDecided) {
      setUiRevamp(isFeatureEnabled("ui_revamp"));
      setLookDecided(true);
    }
  }, [flagsReady, lookDecided]);
  const fontsReady = fontsLoadedOrFailed && lookDecided;
  useEffect(() => {
    if (fontError) console.warn("TYB fonts failed to load, using system fonts", fontError);
  }, [fontError]);

  // The native splash stays up until <AnimatedSplash /> has painted its
  // identical first frame (it calls hideAsync on layout), so the hand-over
  // is seamless.

  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <PersistQueryClientProvider client={queryClient} persistOptions={persistOptions}>
          <AuthProvider>
            {fontsReady ? (
              <>
                <AuthRouteGuard />
                <FeatureFlagsBootstrap />
                <EnvBadge />
                <WatchRelayBootstrap />
                <NotificationTapBootstrap />
                <ScoreSyncBootstrap />
                <Stack screenOptions={{ headerShown: false }}>
                  <Stack.Screen name="welcome" />
                  <Stack.Screen name="login" />
                  <Stack.Screen name="register" />
                  <Stack.Screen name="forgot-password" />
                  <Stack.Screen name="reset-password" />
                  <Stack.Screen name="player" />
                  <Stack.Screen name="starter" />
                  <Stack.Screen name="marshal" />
                </Stack>
                <FeatureRouteGate />
                <BiometricLockOverlay />
                <AchievementCelebrationHost />
                <ProfileCompletionHost />
                <RenewalPromptHost />
                <DialogHost />
                <UpdateOverlay />
                <AnimatedSplash />
              </>
            ) : null}
          </AuthProvider>
        </PersistQueryClientProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
