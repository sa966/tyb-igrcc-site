import React, { useState } from "react";
import { router, useLocalSearchParams } from "expo-router";
import { KeyRound, Lock } from "lucide-react-native";
import { Button, Field } from "@tyb/ui-native";
import { spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import { AuthLayout } from "../../components/auth-layout";
import { AccountIdInput, accountIdError, accountIdValue, initialAccountId } from "../../components/auth-controls";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";

export default function ResetPasswordScreen() {
  const params = useLocalSearchParams<{ id?: string }>();
  const [accountId, setAccountId] = useState(() => initialAccountId(params.id));
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit() {
    const missing =
      accountIdError(accountId) ??
      (otp.trim().length !== 6 ? "Enter the 6-digit code." : password.length < 8 ? "Choose a password of at least 8 characters." : null);
    if (missing) {
      setError(missing);
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords don't match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await client().resetPassword(accountIdValue(accountId), otp.trim(), password);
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
      {params.id ? null : <AccountIdInput value={accountId} onChange={setAccountId} />}
      <Field
        icon={KeyRound}
        label="6-digit code"
        value={otp}
        onChangeText={(v) => setOtp(v.replace(/\D/g, "").slice(0, 6))}
        textContentType="oneTimeCode"
        autoComplete="one-time-code"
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