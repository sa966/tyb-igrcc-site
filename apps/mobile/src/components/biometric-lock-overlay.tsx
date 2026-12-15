import React, { useCallback, useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";
import * as LocalAuthentication from "../lib/safe-local-authentication";
import { Fingerprint } from "lucide-react-native";
import { Button, Text } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { useAuth } from "../lib/auth-context";
import { AuthLayout } from "./auth-layout";

/** Full-screen gate shown over a cold-launch session that was restored from
 *  storage while the user has biometric unlock enabled. Painted on top of
 *  the navigation stack (as the last sibling in _layout.tsx) rather than
 *  reached by pushing a route, since there's nothing to navigate to or from
 *  — the session underneath is already signed in, it's just hidden until
 *  the user proves it's them. */
export function BiometricLockOverlay() {
  const { biometricLockActive, unlockBiometric, logout } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const attempt = useCallback(async () => {
    setChecking(true);
    setError(null);
    try {
      const result = await LocalAuthentication.authenticateAsync({
        promptMessage: "Confirm it's you to unlock TYB Golf",
        cancelLabel: "Use password instead",
        disableDeviceFallback: true,
      });
      if (result.success) {
        unlockBiometric();
      } else if (result.error === "user_cancel") {
        await logout();
      } else {
        setError("We couldn't verify you. Try again, or use your password.");
      }
    } catch {
      setError("Something went wrong. Try again, or use your password.");
    } finally {
      setChecking(false);
    }
  }, [unlockBiometric, logout]);

  useEffect(() => {
    if (biometricLockActive) void attempt();
    // Only re-run when the gate itself opens, not on every `attempt` identity
    // change — otherwise a logout() triggered from inside attempt() would
    // immediately re-fire it via the closure it captured a moment earlier.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [biometricLockActive]);

  if (!biometricLockActive) return null;

  return (
    <View style={[StyleSheet.absoluteFill, { zIndex: 50, elevation: 50 }]}>
      <AuthLayout title="Confirm it's you" subtitle="Unlock TYB Golf with Face ID or Touch ID.">
        <View style={{ alignItems: "center", paddingVertical: spacing.xl3, gap: spacing.lg }}>
          <Fingerprint size={64} strokeWidth={1.5} color="#fff" />
          {error ? (
            <Text variant="caption" tone="danger" style={{ textAlign: "center" }}>
              {error}
            </Text>
          ) : null}
          <Button label="Try again" loading={checking} onPress={attempt} style={{ width: "100%" }} />
          <Button
            tone="ghost"
            label="Use password instead"
            onPress={() => { void logout(); }}
            labelStyle={{ color: "rgba(255,255,255,0.7)" }}
          />
        </View>
      </AuthLayout>
    </View>
  );
}
