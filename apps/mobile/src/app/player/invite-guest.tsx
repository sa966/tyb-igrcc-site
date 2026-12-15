import React, { useState } from "react";
import { View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { Mail, UserPlus } from "lucide-react-native";
import { BottomAction, Button, Field, Pressable, Screen, Text, BackButton, screenTitleStyle, backButtonSize } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";

export default function InviteGuestScreen() {
  const { roundId, roundName } = useLocalSearchParams<{ roundId: string; roundName?: string }>();
  const [email, setEmail] = useState("");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<{ email: string; isNewGuest: boolean } | null>(null);

  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
  const canSubmit = emailValid && !busy;
  const showEmailError = touched && email.trim() !== "" && !emailValid;

  async function submit() {
    if (!roundId || !canSubmit) return;
    setBusy(true);
    setError(null);
    try {
      const res = await client().inviteGuestToRound(roundId, email.trim());
      setSent({ email: res.email, isNewGuest: res.is_new_guest });
    } catch (e) {
      setError(`We couldn't send that invite. (${describeError(e)})`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen
      footer={
        sent ? (
          <BottomAction>
            <Button label="Done" onPress={() => router.back()} />
          </BottomAction>
        ) : (
          <BottomAction>
            <Button label="Send invite" icon={UserPlus} loading={busy} disabled={!canSubmit} onPress={() => void submit()} />
          </BottomAction>
        )
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <BackButton onPress={() => router.back()} />
          <Text variant="label" font="serif" style={screenTitleStyle(semantic.colors.text)}>Invite a guest</Text>
          <View style={{ width: backButtonSize() }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, gap: spacing.lgx }}>
        {sent ? (
          <View style={{ alignItems: "center", gap: spacing.mdg, paddingVertical: spacing.xl5 }}>
            <View style={{ width: 64, height: 64, borderRadius: radius.full, backgroundColor: semantic.colors.brandSoft, alignItems: "center", justifyContent: "center" }}>
              <Mail size={26} strokeWidth={2.4} color={semantic.colors.brand} />
            </View>
            <Text variant="display" style={{ fontSize: 22, color: semantic.colors.text, textAlign: "center" }}>Invite sent</Text>
            <Text variant="body" tone="textMuted" style={{ textAlign: "center", maxWidth: 280 }}>
              {sent.isNewGuest
                ? `We emailed ${sent.email} an invitation code for this round. It's valid for 7 days.`
                : `${sent.email} already has a TYB account and has been notified in-app.`}
            </Text>
          </View>
        ) : (
          <>
            <Text variant="body" tone="textMuted">
              {roundName ? `Invite someone to join ${roundName}.` : "Invite someone to join this round."} Non-members get an
              email with a code and a link to pay their green fee.
            </Text>
            <Field
              icon={Mail}
              label="Guest email"
              value={email}
              onChangeText={setEmail}
              onBlur={() => setTouched(true)}
              placeholder="guest@example.com"
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="email-address"
              error={showEmailError ? "Enter a valid email address" : null}
            />
            {error ? <Text variant="caption" tone="danger">{error}</Text> : null}
          </>
        )}
      </View>
    </Screen>
  );
}
