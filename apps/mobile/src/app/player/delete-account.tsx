import React, { useEffect, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ChevronLeft, KeyRound, Mail, Trash2 } from "lucide-react-native";
import type { AccountDeletionMethod } from "@tyb/schema";
import { Button, dialog, Field, Pressable, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { serverErrorMessage } from "../../lib/errors";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";

type Phase = "intro" | "verify";

const CONSEQUENCES = [
  "You'll be signed out on every device straight away and won't be able to sign in again.",
  "Your name, email, phone number, photo and other personal details are permanently anonymised after 30 days. Until then, the club office can restore your account if you change your mind.",
  "Payment, booking and score records are kept for the club's accounts, but they will no longer show your name.",
  "Membership auto-renewal is turned off. Subscriptions bought through the App Store must be cancelled in your Apple ID settings.",
  "Speak to the club office about any wallet balance or upcoming bookings before you continue.",
];

function apiCode(e: unknown): string | undefined {
  const data = (e as { response?: { data?: unknown } } | null)?.response?.data;
  if (!data || typeof data !== "object") return undefined;
  const o = data as Record<string, unknown>;
  const nested = o.detail && typeof o.detail === "object" ? (o.detail as Record<string, unknown>) : o;
  return typeof nested.code === "string" ? nested.code : undefined;
}

/**
 * In-app account deletion (App Store guideline 5.1.1(v)). Explains what
 * happens, confirms identity (emailed code, or password when there's no
 * verified email), then deactivates the account and signs out everywhere.
 */
export default function DeleteAccountScreen() {
  const { logout } = useAuth();
  const [phase, setPhase] = useState<Phase>("intro");
  const [method, setMethod] = useState<AccountDeletionMethod | null>(null);
  const [maskedEmail, setMaskedEmail] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState<"start" | "confirm" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    client()
      .getAccountDeletionStatus()
      .then((s) => {
        setMethod(s.method);
        setMaskedEmail(s.email ?? null);
      })
      .catch(() => {});
  }, []);

  async function start() {
    setBusy("start");
    setError(null);
    try {
      const res = await client().requestAccountDeletion();
      setMethod(res.method);
      setMaskedEmail(res.email ?? null);
      setNotice(res.message);
      setCode("");
      setPassword("");
      setTyped("");
      setPhase("verify");
    } catch (e) {
      setError(serverErrorMessage(e) ?? "We couldn't start the deletion. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  function inputReady(): boolean {
    if (method === "email_otp") return code.trim().length === 6;
    if (method === "password") return password.length > 0;
    return typed.trim().toUpperCase() === "DELETE";
  }

  async function confirm() {
    setBusy("confirm");
    setError(null);
    try {
      await client().confirmAccountDeletion({
        ...(method === "email_otp" ? { code: code.trim() } : {}),
        ...(method === "password" ? { password } : {}),
        ...(method === "confirm_text" ? { confirm: typed.trim() } : {}),
        ...(reason.trim() ? { reason: reason.trim() } : {}),
      });
    } catch (e) {
      const errCode = apiCode(e);
      setError(serverErrorMessage(e) ?? "That didn't work. Please try again.");
      if (errCode === "TOO_MANY_ATTEMPTS" || errCode === "REQUEST_EXPIRED") setPhase("intro");
      setBusy(null);
      return;
    }
    // Every session (this one too) is already revoked server-side; clear
    // local state and leave the signed-in area.
    try {
      await logout();
    } catch {}
    router.replace("/welcome");
    dialog.alert(
      "Account deleted",
      "You've been signed out. Your personal details will be anonymised in 30 days. Contact the club office if you change your mind before then.",
    );
  }

  function askConfirm() {
    if (!inputReady()) {
      setError(
        method === "email_otp"
          ? "Enter the 6-digit code from the email."
          : method === "password"
            ? "Enter your password."
            : "Type DELETE to confirm.",
      );
      return;
    }
    dialog.alert("Delete your account?", "You'll be signed out everywhere. This can't be undone from the app.", [
      { text: "Cancel", style: "cancel" },
      { text: "Delete account", style: "destructive", onPress: () => void confirm() },
    ]);
  }

  return (
    <Screen>
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Back"
            hitSlop={8}
            onPress={() => (phase === "verify" ? setPhase("intro") : router.back())}
            style={{ width: 36, height: 36, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}
          >
            <ChevronLeft size={16} strokeWidth={2.8} color={semantic.colors.text} />
          </Pressable>
          <Text variant="label" style={{ color: semantic.colors.text }}>Delete account</Text>
          <View style={{ width: 36 }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg }}>
          <View style={{ width: 40, height: 40, borderRadius: radius.full, backgroundColor: semantic.colors.dangerSoft, alignItems: "center", justifyContent: "center" }}>
            <Trash2 size={18} strokeWidth={2.4} color={semantic.colors.danger} />
          </View>
          <Text variant="body" style={{ flex: 1, fontWeight: "700", color: semantic.colors.text }}>
            {phase === "intro" ? "Before you delete your account" : "Confirm it's you"}
          </Text>
        </View>

        {phase === "intro" ? (
          <>
            <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.mdg }}>
              {CONSEQUENCES.map((line) => (
                <View key={line} style={{ flexDirection: "row", gap: spacing.smd }}>
                  <Text variant="caption" style={{ color: semantic.colors.danger, fontWeight: "800" }}>•</Text>
                  <Text variant="caption" style={{ flex: 1, color: semantic.colors.text }}>{line}</Text>
                </View>
              ))}
            </View>

            <Field
              label="Why are you leaving? (optional)"
              value={reason}
              onChangeText={setReason}
              placeholder="Your feedback helps the club"
              multiline
              maxLength={1000}
            />

            <Text variant="caption" tone="textMuted">
              {method === "password"
                ? "Next, you'll confirm with your password."
                : method === "confirm_text"
                  ? "Next, you'll type DELETE to confirm."
                  : `Next, we'll email a 6-digit code${maskedEmail ? ` to ${maskedEmail}` : ""} to confirm it's you.`}
            </Text>

            {error ? <FormAlert message={error} /> : null}

            <Button tone="danger" label="Continue" loading={busy === "start"} onPress={start} />
            <Button tone="ghost" label="Keep my account" onPress={() => router.back()} />
          </>
        ) : (
          <>
            {notice ? <Text variant="caption" tone="textMuted">{notice}</Text> : null}

            {method === "email_otp" ? (
              <Field
                icon={Mail}
                label="6-digit code"
                value={code}
                onChangeText={(v) => setCode(v.replace(/\D/g, "").slice(0, 6))}
                keyboardType="number-pad"
                textContentType="oneTimeCode"
                autoComplete="one-time-code"
                maxLength={6}
                placeholder="123456"
                accessibilityLabel="6-digit code"
              />
            ) : method === "password" ? (
              <PasswordField
                icon={KeyRound}
                label="Password"
                value={password}
                onChangeText={setPassword}
                placeholder="Your password"
                autoCapitalize="none"
              />
            ) : (
              <Field
                label="Type DELETE to confirm"
                value={typed}
                onChangeText={setTyped}
                autoCapitalize="characters"
                placeholder="DELETE"
              />
            )}

            {error ? <FormAlert message={error} /> : null}

            <Button tone="danger" label="Delete my account" loading={busy === "confirm"} onPress={askConfirm} />
            {method === "email_otp" ? (
              <Pressable
                onPress={start}
                disabled={busy !== null}
                accessibilityRole="button"
                accessibilityState={{ disabled: busy !== null, busy: busy === "start" }}
                hitSlop={8}
                style={{ alignSelf: "center", opacity: busy !== null ? 0.5 : 1 }}
              >
                <Text variant="body" style={{ color: semantic.colors.brand, fontWeight: "600" }}>{busy === "start" ? "Sending…" : "Resend code"}</Text>
              </Pressable>
            ) : null}
            <Button tone="ghost" label="Keep my account" onPress={() => router.back()} />
          </>
        )}
      </View>
    </Screen>
  );
}
