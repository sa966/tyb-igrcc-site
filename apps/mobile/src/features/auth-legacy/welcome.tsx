import React, { useState } from "react";
import { Platform, StyleSheet, View } from "react-native";
import { router } from "expo-router";
import { LinearGradient } from "expo-linear-gradient";
import { VideoView, useVideoPlayer } from "expo-video";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import * as AppleAuthentication from "expo-apple-authentication";
import { Mail, User } from "lucide-react-native";
import { BrandMark, Pressable, Text } from "@tyb/ui-native";
import { radius, spacing } from "@tyb/tokens";
import { brand, brandLogo } from "../../lib/brand";
import { useAuth } from "../../lib/auth-context";
import { useRemoteConfig } from "../../lib/remote-config";
import { signInWithGoogle } from "../../lib/google-signin";
import { describeError } from "../../lib/errors";
import { GoogleIcon, AppleIcon } from "../../components/social-icons";
import { useFeatureFlag } from "../../lib/feature-flags";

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
  const googleOn = useFeatureFlag("google_sign_in").enabled;
  const appleOn = useFeatureFlag("apple_sign_in").enabled && Platform.OS === "ios";
  const guestCodesOn = useFeatureFlag("guest_invitation_codes").enabled;
  const { loginWithGoogle, loginWithApple } = useAuth();
  const [busy, setBusy] = useState<"google" | "apple" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const player = useVideoPlayer(vid1, (p) => {
    p.loop = true;
    p.muted = true;
    p.play();
  });

  useRemoteConfig();

  async function continueWithGoogle() {
    setBusy("google");
    setError(null);
    try {
      const result = await signInWithGoogle();
      if (result.type === "cancel") { setBusy(null); return; }
      if (result.type === "error") { setError(`We couldn't sign you in with Google. (${result.message})`); setBusy(null); return; }
      await loginWithGoogle(result.idToken);
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      console.error("TYB_GOOGLE_LOGIN_ERR", e); setError(`We couldn't sign you in with Google. (${describeError(e)})`);
      setBusy(null);
    }
  }

  async function continueWithApple() {
    setBusy("apple");
    setError(null);
    try {
      const credential = await AppleAuthentication.signInAsync({
        requestedScopes: [
          AppleAuthentication.AppleAuthenticationScope.FULL_NAME,
          AppleAuthentication.AppleAuthenticationScope.EMAIL,
        ],
      });
      if (!credential.identityToken) { setError("Apple sign-in didn't return a token."); setBusy(null); return; }
      await loginWithApple({
        id_token: credential.identityToken,
        email: credential.email ?? undefined,
        first_name: credential.fullName?.givenName ?? undefined,
        last_name: credential.fullName?.familyName ?? undefined,
      });
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      if ((e as { code?: string })?.code !== "ERR_REQUEST_CANCELED") {
        console.error("TYB_APPLE_LOGIN_ERR", e); setError(`We couldn't sign you in with Apple. (${describeError(e)})`);
      }
      setBusy(null);
    }
  }

  return (
    <View style={styles.root}>
      <VideoView player={player} style={StyleSheet.absoluteFill} contentFit="cover" nativeControls={false} />
      <LinearGradient
        colors={["rgba(0,0,0,0.55)", "rgba(0,0,0,0.7)", "rgba(0,0,0,0.92)"]}
        style={StyleSheet.absoluteFill}
      />

      <View style={[styles.content, { paddingTop: insets.top + spacing.xl4, paddingBottom: insets.bottom + spacing.xl }]}>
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
          {error ? (
            <Text variant="caption" tone="danger" style={{ textAlign: "center" }}>{error}</Text>
          ) : null}

          {googleOn ? (
          <BrandedButton
            icon={<GoogleIcon size={18} />}
            label={busy === "google" ? "Signing in…" : "Continue with Google"}
            background="#fff"
            foreground="#1a1a1a"
            loading={busy === "google"}
            onPress={continueWithGoogle}
          />
          ) : null}
          {appleOn ? (
            <BrandedButton
              icon={<AppleIcon size={18} />}
              label={busy === "apple" ? "Signing in…" : "Continue with Apple"}
              background="#000"
              foreground="#fff"
              loading={busy === "apple"}
              onPress={continueWithApple}
            />
          ) : null}
          <BrandedButton
            icon={<Mail size={18} strokeWidth={2.4} color="#fff" />}
            label="Continue with email or Membership ID"
            background="transparent"
            foreground="#fff"
            bordered
            onPress={() => router.push("/login")}
          />
          {guestCodesOn ? (
          <BrandedButton
            icon={<User size={18} strokeWidth={2.4} color="#fff" />}
            label="Continue as Guest"
            background="transparent"
            foreground="#fff"
            bordered
            onPress={() => router.push("/login?guest=1")}
          />
          ) : null}

          <View style={{ flexDirection: "row", justifyContent: "center", marginTop: spacing.smd }}>
            <Text variant="body" style={{ color: "rgba(255,255,255,0.7)", fontWeight: "300" }}>Already have an account? </Text>
            <Pressable onPress={() => router.push("/login")}>
              <Text variant="body" style={{ color: "#fff", fontWeight: "600", textDecorationLine: "underline" }}>Log In</Text>
            </Pressable>
          </View>
          <View style={{ flexDirection: "row", justifyContent: "center" }}>
            <Text variant="body" style={{ color: "rgba(255,255,255,0.7)", fontWeight: "300" }}>Club member, first time here? </Text>
            <Pressable onPress={() => router.push("/activate")} accessibilityRole="link">
              <Text variant="body" style={{ color: "#fff", fontWeight: "600", textDecorationLine: "underline" }}>Activate</Text>
            </Pressable>
          </View>

          <Text variant="meta" style={{ color: "rgba(255,255,255,0.5)", textAlign: "center", marginTop: spacing.smd, lineHeight: 16 }}>
            By continuing, you agree to the club rules, course etiquette policy and the TYB handicap system.
          </Text>
        </View>
      </View>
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
