import React, { useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { Lock } from "lucide-react-native";
import { Button, Pressable, Text } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { serverErrorMessage } from "../../lib/errors";
import { useRemoteConfig } from "../../lib/remote-config";
import { AuthLayout } from "../../components/auth-layout";
import { AccountIdInput, accountIdError, accountIdValue, initialAccountId } from "../../components/auth-controls";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";
import { SocialAuthButtons, useSocialAuth } from "../../components/social-auth";

function TextLink({ prefix, label, onPress }: { prefix?: string; label: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} hitSlop={8} accessibilityRole="link" style={{ alignSelf: "center" }}>
      <Text variant="body" style={{ color: "rgba(255,255,255,0.6)", textAlign: "center" }}>
        {prefix ? `${prefix} ` : ""}
        <Text variant="body" style={{ color: "#fff", fontWeight: "600" }}>{label}</Text>
      </Text>
    </Pressable>
  );
}

export default function LoginScreen() {
  const { login } = useAuth();
  const [accountId, setAccountId] = useState(() => initialAccountId());
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const social = useSocialAuth("signin", () => router.replace("/") /* index redirects to the account's workspace */);

  useRemoteConfig();

  async function signIn() {
    const missing = accountIdError(accountId) ?? (password ? null : "Enter your password.");
    if (missing) {
      setError(missing);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(accountIdValue(accountId), password);
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      console.error("TYB_SIGNIN_ERR", e);
      const message = serverErrorMessage(e) ?? "We couldn't sign you in. Check your details and password, then try again.";
      // Imported club members have a Membership ID but no password until they
      // activate (the server's error is deliberately the same for every failure).
      const status = (e as { response?: { status?: number } } | null)?.response?.status;
      setError(
        accountId.mode === "membership" && status === 401
          ? `${message.replace(/[.\s]+$/, "")}. First time in the app? Activate your account below.`
          : message,
      );
    } finally {
      setBusy(false);
    }
  }

  const memberId = accountIdValue(accountId);

  return (
    <AuthLayout title="Sign in" subtitle="Welcome to TYB Golf.">
      <AccountIdInput value={accountId} onChange={setAccountId} />
      <PasswordField
        icon={Lock}
        label="Password"
        value={password}
        onChangeText={setPassword}
        autoComplete="password"
        placeholder="••••••••"
        returnKeyType="go"
        onSubmitEditing={() => void signIn()}
        inverted
      />
      <View style={{ alignItems: "flex-end" }}>
        <Pressable onPress={() => router.push({ pathname: "/forgot-password", params: memberId ? { id: memberId } : {} })} hitSlop={8}>
          <Text variant="meta" style={{ color: "#fff", fontWeight: "600" }}>Forgot password?</Text>
        </Pressable>
      </View>

      {error ? <FormAlert message={error} inverted /> : null}
      {social.error ? <FormAlert message={social.error} inverted /> : null}

      <Button tone="brand" size="lg" loading={busy} onPress={() => void signIn()} label="Sign in" />
      {accountId.mode === "membership" ? (
        <TextLink
          prefix="First time in the app?"
          label="Activate your account"
          onPress={() => router.push({ pathname: "/activate", params: memberId ? { tybid: memberId } : {} })}
        />
      ) : null}
      <SocialAuthButtons busy={social.busy} onGoogle={social.continueWithGoogle} onApple={social.continueWithApple} />

      <View style={{ marginTop: spacing.md }}>
        <TextLink prefix="New here?" label="Create an account" onPress={() => router.push("/register")} />
      </View>
    </AuthLayout>
  );
}
