import React, { useState } from "react";
import { View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { IdCard, KeyRound, Lock } from "lucide-react-native";
import { Button, Field, Pressable, Text } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { serverErrorMessage } from "../../lib/errors";
import { useRemoteConfig } from "../../lib/remote-config";
import { AuthLayout } from "../../components/auth-layout";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";
import { SocialAuthButtons, useSocialAuth } from "../../components/social-auth";
import { useFeatureFlag } from "../../lib/feature-flags";

export default function LoginScreen() {
  const { login, guestSignIn } = useAuth();
  const { guest } = useLocalSearchParams<{ guest?: string }>();
  // Email, phone number or TYBID — the server works out which.
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  // Arriving from the Welcome screen's "Continue as Guest" button jumps
  // straight to the invitation-code field instead of making them tap again.
  const [showGuestCode, setShowGuestCode] = useState(guest === "1");
  const [guestCode, setGuestCode] = useState("");
  const [busy, setBusy] = useState<"signin" | "guest" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const guestCodesOn = useFeatureFlag("guest_invitation_codes").enabled;
  const social = useSocialAuth("signin", () => router.replace("/") /* index redirects to the account's workspace */);

  useRemoteConfig();

  async function submit() {
    if (!email.trim() || !password) {
      setError("Enter your email, phone or Membership ID and your password.");
      return;
    }
    setBusy("signin");
    setError(null);
    try {
      await login(email.trim(), password);
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      console.error("TYB_SIGNIN_ERR", e);
      const message =
        serverErrorMessage(e) ??
        "We couldn't sign you in. Check your details and password, then try again.";
      // Imported club members have a TYBID but no password until they
      // activate — point them there (client-side only; the server's error
      // is deliberately the same for every failure).
      const looksLikeTybid = !email.includes("@") && !/^\+?[\d\s\-().]{7,}$/.test(email.trim());
      const status = (e as { response?: { status?: number } } | null)?.response?.status;
      setError(
        looksLikeTybid && status === 401
          ? `${message.replace(/[.\s]+$/, "")}. First time signing in with your Membership ID? Activate your account below.`
          : message,
      );
    } finally {
      setBusy(null);
    }
  }

  async function continueAsGuest() {
    if (!guestCode.trim()) {
      setError("Enter your invitation code to continue as a guest.");
      return;
    }
    setBusy("guest");
    setError(null);
    try {
      await guestSignIn(guestCode.trim());
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      setError(
        serverErrorMessage(e) ??
          "That invitation code isn't valid. Check it and try again.",
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to your TYB account.">
      <Field
        icon={IdCard}
        label="Email, phone or Membership ID"
        value={email}
        onChangeText={setEmail}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="default"
        autoComplete="username"
        textContentType="username"
        placeholder="you@example.com or TYB/E118"
        inverted
      />
      <PasswordField
        icon={Lock}
        label="Password"
        value={password}
        onChangeText={setPassword}
        autoComplete="password"
        placeholder="••••••••"
        inverted
      />

      <View style={{ alignItems: "flex-end" }}>
        <Pressable onPress={() => router.push("/forgot-password")} hitSlop={8}>
          <Text variant="meta" style={{ color: "#fff", fontWeight: "600" }}>
            Forgot password?
          </Text>
        </Pressable>
      </View>

      {error ? <FormAlert message={error} inverted /> : null}
      {social.error ? <FormAlert message={social.error} inverted /> : null}

      <Button tone="brand" size="lg" loading={busy === "signin"} onPress={submit} label="Sign in" style={{ marginTop: spacing.md }} />

      <Pressable
        onPress={() => router.push(email.trim() && !email.includes("@") ? { pathname: "/activate", params: { tybid: email.trim() } } : "/activate")}
        hitSlop={8}
        accessibilityRole="link"
        style={{ alignSelf: "center", marginTop: spacing.lg }}
      >
        <Text variant="body" style={{ color: "rgba(255,255,255,0.7)", textAlign: "center" }}>
          First time here?{" "}
          <Text variant="body" style={{ color: "#fff", fontWeight: "600" }}>Activate with your Membership ID</Text>
        </Text>
      </Pressable>

      <SocialAuthButtons busy={social.busy} onGoogle={social.continueWithGoogle} onApple={social.continueWithApple} />

      <View style={{ flexDirection: "row", justifyContent: "center", marginTop: spacing.lg }}>
        <Text variant="body" style={{ color: "rgba(255,255,255,0.5)" }}>New here? </Text>
        <Pressable onPress={() => router.push("/register")}>
          <Text variant="body" style={{ color: "#fff", fontWeight: "600" }}>Create an account</Text>
        </Pressable>
      </View>

      {guestCodesOn ? (
      <View style={{ alignItems: "center", marginTop: spacing.md }}>
        {showGuestCode ? (
          <>
            <Field
              icon={KeyRound}
              label="Invitation code"
              value={guestCode}
              onChangeText={setGuestCode}
              autoCapitalize="characters"
              autoCorrect={false}
              placeholder="e.g. AB12CD"
              inverted
              containerStyle={{ alignSelf: "stretch" }}
            />
            <Button tone="ghost" loading={busy === "guest"} onPress={continueAsGuest} label="Join as guest" labelStyle={{ color: "rgba(255,255,255,0.7)" }} style={{ marginTop: spacing.mdg }} />
          </>
        ) : (
          <Pressable onPress={() => setShowGuestCode(true)} hitSlop={8}>
            <Text variant="meta" style={{ color: "rgba(255,255,255,0.4)", textDecorationLine: "underline" }}>Continue as guest</Text>
          </Pressable>
        )}
      </View>
      ) : null}
    </AuthLayout>
  );
}