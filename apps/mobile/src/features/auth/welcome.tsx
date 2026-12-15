import React from "react";
import { Platform, StyleSheet, View } from "react-native";
import { router } from "expo-router";
import { LinearGradient } from "expo-linear-gradient";
import { VideoView, useVideoPlayer } from "expo-video";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { IdCard, User } from "lucide-react-native";
import { BrandMark, Pressable, Text } from "@tyb/ui-native";
import { radius, spacing } from "@tyb/tokens";
import { brand, brandLogo } from "../../lib/brand";
import { useRemoteConfig } from "../../lib/remote-config";
import { GoogleIcon, AppleIcon } from "../../components/social-icons";
import { useSocialAuth } from "../../components/social-auth";
import { useFeatureFlag } from "../../lib/feature-flags";
import { WHATSAPP_FAB_CLEARANCE, WhatsAppFab, useWhatsAppSupport } from "../../components/whatsapp-fab";

const vid1 = require("../../../assets/images/vid1.mp4");

/** A pill button matching each provider's own brand color, the way golfng's
 *  welcome screen does it — the shared `Button` component's tone palette is
 *  semantic (brand/accent/danger/...), not meant to carry a third-party
 *  brand's literal colors, so this stays a one-off here. */
function BrandedButton({
  icon,
  label,
  onPress,
  background,
  foreground,
  bordered,
  loading,
}: {
  icon: React.ReactNode;
  label: string;
  onPress: () => void;
  background: string;
  foreground: string;
  bordered?: boolean;
  loading?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={loading}
      style={({ pressed }) => [
        {
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "center",
          gap: spacing.mdg,
          height: 50,
          borderRadius: radius.full,
          backgroundColor: bordered ? "rgba(255,255,255,0.08)" : background,
          borderWidth: bordered ? 1.5 : 0,
          borderColor: "rgba(255,255,255,0.3)",
          opacity: pressed ? 0.85 : 1,
        },
      ]}
    >
      {icon}
      <Text variant="label" font="display" style={{ color: foreground, fontWeight: "600" }}>
        {loading ? "Please wait…" : label}
      </Text>
    </Pressable>
  );
}

export default function WelcomeScreen() {
  const insets = useSafeAreaInsets();
  const fabClearance = useWhatsAppSupport() ? WHATSAPP_FAB_CLEARANCE : 0;
  const googleOn = useFeatureFlag("google_sign_in").enabled;
  const appleOn = useFeatureFlag("apple_sign_in").enabled && Platform.OS === "ios";
  const social = useSocialAuth("signin", () => router.replace("/") /* index redirects to the account's workspace */);

  const player = useVideoPlayer(vid1, (p) => {
    p.loop = true;
    p.muted = true;
    p.play();
  });

  useRemoteConfig();

  return (
    <View style={styles.root}>
      <VideoView player={player} style={StyleSheet.absoluteFill} contentFit="cover" nativeControls={false} />
      <LinearGradient
        colors={["rgba(0,0,0,0.55)", "rgba(0,0,0,0.7)", "rgba(0,0,0,0.92)"]}
        style={StyleSheet.absoluteFill}
      />

      <View style={[styles.content, { paddingTop: insets.top + spacing.xl4, paddingBottom: insets.bottom + spacing.xl + fabClearance }]}>
        <View style={styles.logoSection}>
          <View style={styles.logoGlow}>
            <BrandMark source={brandLogo} size={92} style={{ borderRadius: 46 }} />
          </View>
          <Text
            variant="display"
            style={{ color: "#fff", fontSize: 26, fontWeight: "700", letterSpacing: 1.5, marginTop: spacing.lgx }}
          >
            {brand.name}
          </Text>
          <Text
            variant="body"
            style={{ color: "rgba(255,255,255,0.85)", textAlign: "center", marginTop: spacing.smd, paddingHorizontal: spacing.xl, lineHeight: 20 }}
          >
            {brand.fullName}
          </Text>
        </View>

        <View style={{ gap: spacing.mdg }}>
          {social.error ? (
            <Text variant="caption" tone="danger" style={{ textAlign: "center" }}>{social.error}</Text>
          ) : null}

          {googleOn ? (
          <BrandedButton
            icon={<GoogleIcon size={18} />}
            label={social.busy === "google" ? "Signing in…" : "Continue with Google"}
            background="#fff"
            foreground="#1a1a1a"
            loading={social.busy === "google"}
            onPress={social.continueWithGoogle}
          />
          ) : null}
          {appleOn ? (
            <BrandedButton
              icon={<AppleIcon size={18} />}
              label={social.busy === "apple" ? "Signing in…" : "Continue with Apple"}
              background="#000"
              foreground="#fff"
              loading={social.busy === "apple"}
              onPress={social.continueWithApple}
            />
          ) : null}
          <BrandedButton
            icon={<IdCard size={18} strokeWidth={2.4} color="#fff" />}
            label="Sign in"
            background="transparent"
            foreground="#fff"
            bordered
            onPress={() => router.push("/login")}
          />
          <BrandedButton
            icon={<User size={18} strokeWidth={2.4} color="#fff" />}
            label="Continue as guest"
            background="transparent"
            foreground="#fff"
            bordered
            onPress={() => router.push("/register?as=guest")}
          />

          <View style={{ flexDirection: "row", justifyContent: "center", marginTop: spacing.smd }}>
            <Text variant="body" style={{ color: "rgba(255,255,255,0.7)", fontWeight: "300" }}>New here? </Text>
            <Pressable onPress={() => router.push("/register")} accessibilityRole="link">
              <Text variant="body" style={{ color: "#fff", fontWeight: "600", textDecorationLine: "underline" }}>Create an account</Text>
            </Pressable>
          </View>

          <Text variant="meta" style={{ color: "rgba(255,255,255,0.5)", textAlign: "center", marginTop: spacing.smd, lineHeight: 16 }}>
            By continuing, you agree to the Terms of Use, Privacy Policy and Club Rules, including course etiquette and the TYB handicap system.
          </Text>
        </View>
      </View>
      <WhatsAppFab />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: "#000" },
  content: { flex: 1, paddingHorizontal: spacing.xl, justifyContent: "space-between" },
  logoSection: { alignItems: "center", marginTop: spacing.xl4 },
  logoGlow: {
    padding: spacing.lgx,
    borderRadius: radius.full,
    backgroundColor: "rgba(255,255,255,0.1)",
    shadowColor: "#1B5E3A",
    shadowOpacity: 0.5,
    shadowRadius: 30,
    shadowOffset: { width: 0, height: 0 },
  },
});
