import React, { useState } from "react";
import { Linking, Platform, View } from "react-native";
import * as AppleAuthentication from "expo-apple-authentication";
import { Button, Text } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { useAuth } from "../lib/auth-context";
import { serverErrorMessage } from "../lib/errors";
import { signInWithGoogle } from "../lib/google-signin";
import { legalUrl, type LegalPage } from "../lib/remote-config";
import { GoogleIcon, AppleIcon } from "./social-icons";
import { useFeatureFlag } from "../lib/feature-flags";

export type SocialProvider = "google" | "apple";
export type SocialAuthMode = "signin" | "signup";

/**
 * Shared Google/Apple signing flow so login and signup don't each duplicate
 * the provider dance (browser/native handoff, token exchange, error copy).
 * `mode` only changes the wording ("sign you in" vs "sign you up").
 */
export function useSocialAuth(mode: SocialAuthMode, onSuccess: () => void) {
  const { loginWithGoogle, loginWithApple } = useAuth();
  const [busy, setBusy] = useState<SocialProvider | null>(null);
  const [error, setError] = useState<string | null>(null);
  const verb = mode === "signin" ? "sign you in" : "sign you up";

  async function continueWithGoogle() {
    setBusy("google");
    setError(null);
    try {
      const result = await signInWithGoogle();
      if (result.type === "cancel") return;
      if (result.type === "error") {
        setError(`We couldn't ${verb} with Google. ${result.message}`);
        return;
      }
      // The consent line sits under these buttons on every screen that shows
      // them, so continuing is agreeing; the server stamps accepted_terms_at
      // when this creates the account.
      await loginWithGoogle(result.idToken, { accepted_terms: true });
      onSuccess();
    } catch (e) {
      console.error("TYB_GOOGLE_LOGIN_ERR", e);
      setError(
        serverErrorMessage(e) ??
          `We couldn't ${verb} with Google. Please try again.`,
      );
    } finally {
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
      if (!credential.identityToken) {
        setError("Apple sign-in didn't return a token.");
        return;
      }
      await loginWithApple({
        id_token: credential.identityToken,
        email: credential.email ?? undefined,
        first_name: credential.fullName?.givenName ?? undefined,
        last_name: credential.fullName?.familyName ?? undefined,
        accepted_terms: true,
      });
      onSuccess();
    } catch (e) {
      if ((e as { code?: string })?.code === "ERR_REQUEST_CANCELED") return;
      console.error("TYB_APPLE_LOGIN_ERR", e);
      setError(
        serverErrorMessage(e) ??
          `We couldn't ${verb} with Apple. Please try again.`,
      );
    } finally {
      setBusy(null);
    }
  }

  return { busy, error, continueWithGoogle, continueWithApple };
}

interface SocialAuthButtonsProps {
  busy: SocialProvider | null;
  onGoogle: () => void;
  onApple: () => void;
}

const SOCIAL_BUTTON_STYLE = {
  flex: 1,
  borderColor: "rgba(255,255,255,0.2)",
  borderWidth: 1.5,
  backgroundColor: "rgba(255,255,255,0.08)",
} as const;

function openLegal(page: LegalPage) {
  Linking.openURL(legalUrl(page)).catch(() => {});
}

/** "Terms of Use, Privacy Policy and Club Rules" with each name a link. */
export function LegalLinks() {
  const link = { color: "#fff", fontWeight: "700" as const, textDecorationLine: "underline" as const };
  return (
    <>
      <Text variant="meta" style={link} onPress={() => openLegal("terms")} accessibilityRole="link">Terms of Use</Text>
      {", "}
      <Text variant="meta" style={link} onPress={() => openLegal("privacy")} accessibilityRole="link">Privacy Policy</Text>
      {" and "}
      <Text variant="meta" style={link} onPress={() => openLegal("clubRules")} accessibilityRole="link">Club Rules</Text>
    </>
  );
}

/** The "or continue with" divider + Google/Apple pair, styled once, with the
 *  consent line (continuing with either sends accepted_terms: true). */
export function SocialAuthButtons({ busy, onGoogle, onApple }: SocialAuthButtonsProps) {
  const google = useFeatureFlag("google_sign_in").enabled;
  const apple = useFeatureFlag("apple_sign_in").enabled && Platform.OS === "ios";
  if (!google && !apple) return null;
  return (
    <>
      <View style={{ flexDirection: "row", alignItems: "center", marginVertical: spacing.md }}>
        <View style={{ flex: 1, height: 1, backgroundColor: "rgba(255,255,255,0.15)" }} />
        <Text variant="meta" style={{ color: "rgba(255,255,255,0.5)", marginHorizontal: spacing.md }}>
          or continue with
        </Text>
        <View style={{ flex: 1, height: 1, backgroundColor: "rgba(255,255,255,0.15)" }} />
      </View>
      <View style={{ flexDirection: "row", gap: spacing.mdg }}>
        {google ? (
        <Button
          tone="outline"
          label="Google"
          icon={<GoogleIcon size={20} />}
          labelStyle={{ color: "#fff" }}
          iconColor="#fff"
          loadingColor="#fff"
          loading={busy === "google"}
          onPress={onGoogle}
          style={SOCIAL_BUTTON_STYLE}
        />
        ) : null}
        {apple ? (
          <Button
            tone="outline"
            label="Apple"
            icon={<AppleIcon size={20} />}
            labelStyle={{ color: "#fff" }}
            iconColor="#fff"
            loadingColor="#fff"
            loading={busy === "apple"}
            onPress={onApple}
            style={SOCIAL_BUTTON_STYLE}
          />
        ) : null}
      </View>
      <Text variant="meta" style={{ color: "rgba(255,255,255,0.6)", textAlign: "center", marginTop: spacing.md }}>
        By continuing with Google or Apple you agree to the <LegalLinks />.
      </Text>
    </>
  );
}