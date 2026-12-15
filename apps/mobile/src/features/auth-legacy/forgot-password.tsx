import React, { useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { IdCard, ShieldCheck } from "lucide-react-native";
import { Button, Field, Text } from "@tyb/ui-native";
import { radius, spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import { AuthLayout } from "../../components/auth-layout";
import { FormAlert } from "../../components/form-alert";

export default function ForgotPasswordScreen() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function submit() {
    if (!email.trim()) {
      setError("Enter your email, phone number or Membership ID.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await client().forgotPassword(email.trim());
      setSent(true);
    } catch (e) {
      setError(
        serverErrorMessage(e) ??
          "We couldn't send a reset code to that address. Check it and try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="We'll send a 6-digit code to your verified email. It expires in 15 minutes."
    >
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

      {sent ? (
        <View
          style={{
            flexDirection: "row",
            alignItems: "flex-start",
            gap: spacing.mdg,
            borderRadius: radius.xl,
            borderWidth: 1,
            borderColor: "rgba(255,255,255,0.2)",
            backgroundColor: "rgba(255,255,255,0.08)",
            paddingVertical: spacing.mdg,
            paddingHorizontal: spacing.lgx,
          }}
        >
          <ShieldCheck size={16} strokeWidth={2.4} color="rgba(255,255,255,0.85)" style={{ marginTop: 2 }} />
          <Text variant="meta" style={{ color: "rgba(255,255,255,0.85)", flex: 1, lineHeight: 17 }}>
            {`If your account has a verified email, we've sent a 6-digit code to it. Check spam, then tap \u201CI have my code\u201D.\n\nNo code? Sign in with your phone number or Membership ID, activate with your Membership ID if you're new to the app, or visit the club desk with a photo ID.`}
          </Text>
        </View>
      ) : null}

      {error ? <FormAlert message={error} inverted /> : null}

      {sent ? (
        <>
          <Button label="I have my code" onPress={() => router.push({ pathname: "/reset-password", params: { email: email.trim() } })} style={{ marginTop: spacing.md }} />
          <Button
            tone="ghost"
            label="Activate with your Membership ID"
            labelStyle={{ color: "#fff" }}
            onPress={() => router.push(email.trim() && !email.includes("@") ? { pathname: "/activate", params: { tybid: email.trim() } } : "/activate")}
          />
          <Button tone="ghost" label="Back to sign in" labelStyle={{ color: "rgba(255,255,255,0.7)" }} onPress={() => router.replace("/login")} />
        </>
      ) : (
        <>
          <Button label="Send reset code" loading={busy} onPress={submit} style={{ marginTop: spacing.md }} />
          <Button tone="ghost" label="Back to sign in" labelStyle={{ color: "rgba(255,255,255,0.7)" }} onPress={() => router.replace("/login")} />
        </>
      )}
    </AuthLayout>
  );
}