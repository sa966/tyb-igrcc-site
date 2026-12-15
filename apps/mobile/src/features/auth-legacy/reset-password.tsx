import React, { useState } from "react";
import { router, useLocalSearchParams } from "expo-router";
import { IdCard, KeyRound, Lock } from "lucide-react-native";
import { Button, Field } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import { AuthLayout } from "../../components/auth-layout";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";

export default function ResetPasswordScreen() {
  const params = useLocalSearchParams<{ email?: string }>();
  const [email, setEmail] = useState(params.email ?? "");
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit() {
    if (!email.trim() || !otp.trim() || password.length < 8) {
      setError("Enter your email, phone or Membership ID, the 6-digit code, and a password of at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords don't match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await client().resetPassword(email.trim(), otp.trim(), password);
      setDone(true);
    } catch (e) {
      setError(
        serverErrorMessage(e) ??
          "That code is invalid or has expired. Request a new one and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthLayout title="Password updated" subtitle="Sign in with your new password.">
        <Button label="Sign in" onPress={() => router.replace("/login")} style={{ marginTop: spacing.md }} />
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="Enter your code" subtitle="Enter the 6-digit code we emailed you and a new password.">
      <Field
        icon={IdCard}
        label="Email, phone or Membership ID"
        value={email}
        onChangeText={setEmail}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="default"
        placeholder="you@example.com"
        inverted
      />
      <Field
        icon={KeyRound}
        label="6-digit code"
        value={otp}
        onChangeText={setOtp}
        keyboardType="number-pad"
        maxLength={6}
        placeholder="123456"
        inverted
      />
      <PasswordField icon={Lock} label="New password" value={password} onChangeText={setPassword} placeholder="••••••••" inverted />
      <PasswordField icon={Lock} label="Confirm new password" value={confirmPassword} onChangeText={setConfirmPassword} placeholder="••••••••" inverted />

      {error ? <FormAlert message={error} inverted /> : null}

      <Button label="Reset password" loading={busy} onPress={submit} style={{ marginTop: spacing.md }} />
      <Button tone="ghost" label="Back to sign in" labelStyle={{ color: "rgba(255,255,255,0.7)" }} onPress={() => router.back()} />
    </AuthLayout>
  );
}