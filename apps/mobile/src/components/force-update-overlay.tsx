import React, { useEffect, useState } from "react";
import { AppState, Linking, Platform, StyleSheet, View } from "react-native";
import * as Application from "expo-application";
import * as Updates from "expo-updates";
import { DownloadCloud } from "lucide-react-native";
import { Button, Text } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { loadRemoteConfig, type RemoteAppUpdateConfig } from "../lib/remote-config";
import { AuthLayout } from "./auth-layout";
import { isBelowVersion } from "../lib/version";

type Gate = { storeUrl: string; message: string };

/** Downloads a newer OTA update in the background; expo-updates launches the
 *  newest downloaded update on the next cold start, so nobody is interrupted. */
let updateDownloaded = false;
async function fetchUpdateQuietly() {
  // The check compares against the running update, so once one is waiting
  // for the next launch don't fetch it again on every foreground.
  if (__DEV__ || !Updates.isEnabled || updateDownloaded) return;
  const result = await Updates.checkForUpdateAsync();
  if (result.isAvailable) updateDownloaded = (await Updates.fetchUpdateAsync()).isNew;
}

/** Blocking full-screen gate, painted over the whole app (last sibling in
 *  _layout.tsx, like the biometric lock), only for a store build below the
 *  minimum version set in admin System Settings -> App Updates: "Update
 *  required", linking to the Play Store / App Store; can't be dismissed.
 *  OTA updates never block: with "download updates in the background" on,
 *  they're fetched quietly and used from the next launch.
 *  Re-checked whenever the app returns to the foreground. */
export function ForceUpdateOverlay() {
  const [gate, setGate] = useState<Gate | null>(null);

  useEffect(() => {
    let checking = false;
    let mounted = true;
    const show = (next: Gate | null) => {
      if (mounted) setGate(next);
    };

    async function check() {
      if (checking) return;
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
          show({ storeUrl, message: policy.message });
          return;
        }
        // The minimum may have been lowered since the gate went up.
        show(null);
        if (policy.forceOtaUpdates) await fetchUpdateQuietly();
      } catch {
        // Offline or update server unreachable: let them keep using the app
        // rather than locking them out on a failed check.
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

  return (
    <View style={[StyleSheet.absoluteFill, { zIndex: 60, elevation: 60 }]}>
      <AuthLayout
        title="Update required"
        subtitle={`This version of the app is no longer supported. Update from the ${storeName} to keep playing.`}
      >
        <View style={{ alignItems: "center", paddingVertical: spacing.xl3, gap: spacing.lg }}>
          <DownloadCloud size={64} strokeWidth={1.5} color="#fff" />
          {gate.message ? (
            <Text variant="body" style={{ textAlign: "center", color: "#fff" }}>{gate.message}</Text>
          ) : null}
        </View>
        {gate.storeUrl ? (
          <Button label={`Update on the ${storeName}`} onPress={() => void Linking.openURL(gate.storeUrl).catch(() => {})} />
        ) : (
          <Text variant="caption" style={{ textAlign: "center", color: "#fff" }}>
            Open the {storeName} and update TYB Golf.
          </Text>
        )}
      </AuthLayout>
    </View>
  );
}
