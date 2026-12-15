import React, { useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { router } from "expo-router";
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from "expo-camera";
import { KeyRound, QrCode, ScanLine } from "lucide-react-native";
import { Button, Pressable, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { RoleScreen } from "../../components/role-screen";
import { useAuth } from "../../lib/auth-context";
import { markScannedBooking } from "../../features/starter/scan-intent";

/**
 * Pulls a booking reference out of whatever the QR encodes. The watch's
 * starter pass (`handleQrRequest` in lib/watch-relay.ts) encodes
 * `tyb://starter/check-in?booking=<ref>` — a deep link into this exact
 * screen — but this also accepts a bare reference or any other URL shape,
 * so an older pass or a manually-typed code from a golfer still works.
 * Parsed with plain string ops, not the `URL` constructor — RN/Hermes
 * doesn't reliably polyfill it, and this only ever needs a query param or
 * the last path segment.
 */
function extractBookingRef(raw: string): string | null {
  const value = raw.trim();
  if (!value) return null;

  const queryStart = value.indexOf("?");
  if (queryStart !== -1) {
    const query = value.slice(queryStart + 1);
    for (const pair of query.split("&")) {
      const [key, val] = pair.split("=");
      if (key === "booking" && val) return decodeURIComponent(val);
    }
  }

  const withoutQuery = queryStart !== -1 ? value.slice(0, queryStart) : value;
  if (withoutQuery.includes("/")) {
    const segments = withoutQuery.split("/").filter(Boolean);
    if (segments.length) return segments[segments.length - 1];
    return null;
  }

  // No query, no path separators — the whole scanned string is the reference.
  return withoutQuery || null;
}

export default function StarterScanScreen() {
  const { workspace } = useAuth();
  const [permission, requestPermission] = useCameraPermissions();
  const [error, setError] = useState<string | null>(null);
  const handledRef = useRef(false);

  function onScanned(result: BarcodeScanningResult) {
    if (handledRef.current) return;
    const ref = extractBookingRef(result.data);
    if (!ref) {
      setError("That code isn't a TYB starter pass. Try again or enter it manually.");
      return;
    }
    handledRef.current = true;
    // Auto check-in is authorised by this in-memory flag, never by a URL
    // param (see features/starter/scan-intent.ts).
    markScannedBooking(ref);
    router.replace({ pathname: "/starter/check-in", params: { booking: ref } });
  }

  return (
    <RoleScreen workspace={workspace} activeTab="scan">
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.replace("/starter/check-in")} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Scan pass</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <View style={{ flex: 1, paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.lgx }}>
        {!permission ? null : !permission.granted ? (
          <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: spacing.lgx }}>
            <View style={{ width: 56, height: 56, borderRadius: radius.full, backgroundColor: semantic.colors.surfaceMuted, alignItems: "center", justifyContent: "center" }}>
              <QrCode size={24} strokeWidth={2.4} color={semantic.colors.textMuted} />
            </View>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, textAlign: "center" }}>Camera access needed</Text>
            <Text variant="caption" tone="textMuted" style={{ textAlign: "center", maxWidth: 260 }}>
              {permission.canAskAgain
                ? "TYB needs your camera to scan a golfer's starter pass."
                : "Camera access was denied. Enable it in Settings to scan passes, or enter the booking reference manually."}
            </Text>
            {permission.canAskAgain ? (
              <Button label="Allow camera" onPress={() => void requestPermission()} />
            ) : null}
            <Pressable accessibilityRole="button" onPress={() => router.replace("/starter/check-in")}>
              <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Enter manually instead</Text>
            </Pressable>
          </View>
        ) : (
          <>
            <View style={{ flex: 1, borderRadius: radius.xl3, overflow: "hidden", backgroundColor: "#000" }}>
              <CameraView
                style={StyleSheet.absoluteFill}
                facing="back"
                barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
                onBarcodeScanned={onScanned}
              />
              <View pointerEvents="none" style={styles.frame}>
                <ScanLine size={32} strokeWidth={1.6} color="rgba(255,255,255,0.85)" />
              </View>
            </View>
            <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
              Line up the golfer's starter pass inside the frame.
            </Text>
            {error ? <Text variant="caption" tone="danger" style={{ textAlign: "center" }}>{error}</Text> : null}
            <Pressable
              accessibilityRole="button"
              onPress={() => router.replace("/starter/check-in")}
              style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.smd }}
            >
              <KeyRound size={14} strokeWidth={2.4} color={semantic.colors.brand} />
              <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Enter reference manually</Text>
            </Pressable>
          </>
        )}
      </View>
    </RoleScreen>
  );
}

const styles = StyleSheet.create({
  frame: {
    ...StyleSheet.absoluteFill,
    alignItems: "center",
    justifyContent: "center",
  },
});
