import React, { useEffect, useState } from "react";
import { ActivityIndicator, AppState, Linking, Platform, StyleSheet, View } from "react-native";
import * as Application from "expo-application";
import * as Updates from "expo-updates";
import { DownloadCloud, RefreshCw } from "lucide-react-native";
import { Button, Text } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { loadRemoteConfig, type RemoteAppUpdateConfig } from "../../lib/remote-config";
import { AuthLayout } from "../../components/auth-layout";

/** True when `current` ("1.1.1") is an older version than `minimum` ("1.2.0").
 *  Blank or unparseable versions never block. */
export function isBelowVersion(current: string | null | undefined, minimum: string | null | undefined): boolean {
  const parse = (v: string) => v.split(".").map((part) => Number.parseInt(part, 10));
  if (!current || !minimum) return false;
  const a = parse(current.trim());
  const b = parse(minimum.trim());
  if (a.some(Number.isNaN) || b.some(Number.isNaN)) return false;
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    const x = a[i] ?? 0;
    const y = b[i] ?? 0;
    if (x !== y) return x < y;
  }
  return false;
}

type Gate =
  | { kind: "store"; storeUrl: string; message: string }
  | { kind: "ota-downloading"; message: string }
  | { kind: "ota-ready"; message: string };

/** Set once an update has been downloaded and the restart gate is up. It
 *  stays up until the app restarts (module state resets then): foreground
 *  re-checks must not tear it down or start another download. */
let otaReadyGate: Gate | null = null;

/** Blocking full-screen update gate, painted over the whole app (last
 *  sibling in _layout.tsx, like the biometric lock). Policy comes from admin
 *  System Settings -> App Updates via the public config endpoint:
 *  - store build below the minimum version -> "Update required", linking to
 *    the Play Store / App Store; can't be dismissed.
 *  - a newer OTA update published (and force OTA on) -> download it, then
 *    make the golfer restart into it.
 *  Re-checked whenever the app returns to the foreground. */
export function ForceUpdateOverlay() {
  const [gate, setGate] = useState<Gate | null>(() => otaReadyGate);

  useEffect(() => {
    let checking = false;
    let mounted = true;
    const show = (next: Gate | null | ((current: Gate | null) => Gate | null)) => {
      if (mounted) setGate(next);
    };

    async function check() {
      if (checking || otaReadyGate) return;
      checking = true;
      try {
        const config = await loadRemoteConfig();
        const policy: RemoteAppUpdateConfig | undefined = config.appUpdate;
        if (!policy) return;

        const isIos = Platform.OS === "ios";
        const minimum = isIos ? policy.minIosVersion : policy.minAndroidVersion;
        if (isBelowVersion(Application.nativeApplicationVersion, minimum)) {
          const storeUrl = isIos
            ? policy.iosStoreUrl
            : policy.androidStoreUrl || `market://details?id=${Application.applicationId ?? ""}`;
          show({ kind: "store", storeUrl, message: policy.message });
          return;
        }

        // The minimum may have been lowered since the gate went up.
        show((current) => (current?.kind === "store" ? null : current));

        // OTA updates can't be checked in dev / builds without expo-updates.
        if (!policy.forceOtaUpdates || __DEV__ || !Updates.isEnabled) return;
        const result = await Updates.checkForUpdateAsync();
        if (!result.isAvailable) return;
        show({ kind: "ota-downloading", message: policy.message });
        const fetched = await Updates.fetchUpdateAsync();
        if (fetched.isNew) {
          otaReadyGate = { kind: "ota-ready", message: policy.message };
          show(otaReadyGate);
        } else {
          show(null);
        }
      } catch {
        // Offline or update server unreachable: let them keep using the app
        // rather than locking them out on a failed check.
        show((current) => (current?.kind === "ota-downloading" ? null : current));
      } finally {
        checking = false;
      }
    }

    void check();
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") void check();
    });
    return () => {
      mounted = false;
      sub.remove();
    };
  }, []);

  if (!gate) return null;

  const storeName = Platform.OS === "ios" ? "App Store" : "Play Store";
  const subtitle =
    gate.kind === "store"
      ? `This version of the app is no longer supported. Update from the ${storeName} to keep playing.`
      : gate.kind === "ota-downloading"
        ? "Downloading the latest version…"
        : "A new version is ready. Restart the app to finish updating.";

  return (
    <View style={[StyleSheet.absoluteFill, { zIndex: 60, elevation: 60 }]}>
      <AuthLayout title={gate.kind === "store" ? "Update required" : "Update available"} subtitle={subtitle}>
        <View style={{ alignItems: "center", paddingVertical: spacing.xl3, gap: spacing.lg }}>
          {gate.kind === "store" ? (
            <DownloadCloud size={64} strokeWidth={1.5} color="#fff" />
          ) : gate.kind === "ota-downloading" ? (
            <ActivityIndicator size="large" color="#fff" />
          ) : (
            <RefreshCw size={64} strokeWidth={1.5} color="#fff" />
          )}
          {gate.message ? (
            <Text variant="body" style={{ textAlign: "center", color: "#fff" }}>{gate.message}</Text>
          ) : null}
        </View>
        {gate.kind === "store" ? (
          gate.storeUrl ? (
            <Button label={`Update on the ${storeName}`} onPress={() => void Linking.openURL(gate.storeUrl).catch(() => {})} />
          ) : (
            <Text variant="caption" style={{ textAlign: "center", color: "#fff" }}>
              Open the {storeName} and update TYB Golf.
            </Text>
          )
        ) : gate.kind === "ota-ready" ? (
          <Button label="Restart now" onPress={() => void Updates.reloadAsync().catch(() => {})} />
        ) : null}
      </AuthLayout>
    </View>
  );
}
