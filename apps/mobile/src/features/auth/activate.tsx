import React, { useState } from "react";
import { View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { BadgeCheck, KeyRound, Lock, ShieldCheck } from "lucide-react-native";
import { Button, Field, Pressable, Text } from "@tyb/ui-native";
import { radius, spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { serverErrorMessage } from "../../lib/errors";
import { AuthLayout } from "../../components/auth-layout";
import { AccountIdInput, accountIdError, accountIdValue, initialAccountId } from "../../components/auth-controls";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";

type Step = "tybid" | "code" | "password";

const MIN_PASSWORD = 8;

function InfoNote({ children, icon: Icon = ShieldCheck }: { children: string; icon?: typeof ShieldCheck }) {
  return (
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
      <Icon size={16} strokeWidth={2.4} color="rgba(255,255,255,0.85)" style={{ marginTop: 2 }} />
      <Text variant="meta" style={{ color: "rgba(255,255,255,0.85)", flex: 1, lineHeight: 17 }}>
        {children}
      </Text>
    </View>
  );
}

function LinkText({ label, onPress, disabled = false }: { label: string; onPress: () => void; disabled?: boolean }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      hitSlop={8}
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      style={{ opacity: disabled ? 0.5 : 1 }}
    >
      <Text variant="meta" style={{ color: "#fff", fontWeight: "600" }}>
        {label}
      </Text>
    </Pressable>
  );
}

/**
 * First-time activation for club members imported with a TYBID but no
 * password: TYBID -> 6-digit code (sent to the contact on file) -> set a
 * password -> signed in.
 */
export default function ActivateScreen() {
  const { activateAccount } = useAuth();
  const params = useLocalSearchParams<{ tybid?: string; activation_id?: string }>();
  // Create account (club member) has already sent the code.
  const [step, setStep] = useState<Step>(params.activation_id ? "code" : "tybid");
  const [accountId, setAccountId] = useState(() => initialAccountId(params.tybid));
  const tybid = accountIdValue(accountId);
  const [activationId, setActivationId] = useState<string | null>(params.activation_id ?? null);
  const [code, setCode] = useState("");
  const [token, setToken] = useState<string | null>(null);
  const [destination, setDestination] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState<"start" | "verify" | "complete" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [resent, setResent] = useState(false);

  async function start(isResend = false) {
    const missing = accountIdError(accountId);
    if (missing) {
      setError(missing);
      return;
    }
    setBusy("start");
    setError(null);
    try {
      const res = await client().startActivation(tybid);
      setActivationId(res.activation_id);
      setCode("");
      setResent(isResend);
      setStep("code");
    } catch (e) {
      setError(serverErrorMessage(e) ?? "We couldn't start activation right now. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  async function verify() {
    if (code.trim().length !== 6) {
      setError("Enter the 6-digit code.");
      return;
    }
    setBusy("verify");
    setError(null);
    try {
      const res = await client().verifyActivation(
        activationId ? { activation_id: activationId, code: code.trim() } : { tybid: tybid, code: code.trim() },
      );
      setToken(res.activation_token);
      setDestination(res.masked_destination ?? null);
      setStep("password");
    } catch (e) {
      setError(serverErrorMessage(e) ?? "That code is invalid or has expired.");
    } finally {
      setBusy(null);
    }
  }

  async function complete() {
    if (password.length < MIN_PASSWORD) {
      setError(`Choose a password of at least ${MIN_PASSWORD} characters.`);
      return;
    }
    if (password !== confirm) {
      setError("Passwords don't match.");
      return;
    }
    if (!token) {
      setStep("tybid");
      return;
    }
    setBusy("complete");
    setError(null);
    try {
      await activateAccount(token, password);
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      setError(serverErrorMessage(e) ?? "We couldn't activate your account. Please start again.");
    } finally {
      setBusy(null);
    }
  }

  if (step === "password") {
    return (
      <AuthLayout
        title="Create your password"
        subtitle={
          destination
            ? `Code confirmed — it went to ${destination}. Choose a password to finish.`
            : "Code confirmed. Choose a password to finish."
        }
      >
        <PasswordField
          icon={Lock}
          label="New password"
          value={password}
          onChangeText={setPassword}
          autoComplete="new-password"
          textContentType="newPassword"
          placeholder="At least 8 characters"
          inverted
        />
        <PasswordField
          icon={Lock}
          label="Confirm password"
          value={confirm}
          onChangeText={setConfirm}
          autoComplete="new-password"
          textContentType="newPassword"
          placeholder="••••••••"
          inverted
        />
        {error ? <FormAlert message={error} inverted /> : null}
        <Button label="Activate & sign in" loading={busy === "complete"} onPress={complete} style={{ marginTop: spacing.md }} />
        <Text variant="meta" style={{ color: "rgba(255,255,255,0.55)", textAlign: "center", marginTop: spacing.md }}>
          From now on, sign in with your Membership ID, email or phone and this password.
        </Text>
      </AuthLayout>
    );
  }

  if (step === "code") {
    return (
      <AuthLayout
        title="Enter your code"
        subtitle={
          activationId
            ? "Enter the 6-digit code we emailed you."
            : "Enter your 6-digit code."
        }
      >
        <Field
          icon={KeyRound}
          label="6-digit code"
          value={code}
          onChangeText={(v) => setCode(v.replace(/\D/g, "").slice(0, 6))}
          keyboardType="number-pad"
          textContentType="oneTimeCode"
          autoComplete="one-time-code"
          maxLength={6}
          autoFocus
          placeholder="123456"
          inverted
          style={{ fontSize: 20, letterSpacing: 6 }}
        />
        {resent ? <InfoNote icon={BadgeCheck}>{"We\u2019ve sent a new code. Older codes no longer work."}</InfoNote> : null}
        <InfoNote>
          {"No email? Get your code from the club desk."}
        </InfoNote>
        {error ? <FormAlert message={error} inverted /> : null}
        <Button label="Verify code" loading={busy === "verify"} onPress={verify} style={{ marginTop: spacing.md }} />
        <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: spacing.md }}>
          <LinkText
            label="Use a different Membership ID"
            onPress={() => {
              setError(null);
              setActivationId(null);
              setStep("tybid");
            }}
          />
          {activationId ? <LinkText label={busy === "start" ? "Sending…" : "Resend code"} disabled={busy !== null} onPress={() => void start(true)} /> : null}
        </View>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Activate your account"
      subtitle="First time in the app? We'll send a code to the contact the club has on file."
    >
      <AccountIdInput value={accountId} onChange={setAccountId} />
      {error ? <FormAlert message={error} inverted /> : null}
      <Button label="Send code" loading={busy === "start"} onPress={() => void start()} style={{ marginTop: spacing.md }} />
      <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: spacing.md }}>
        <LinkText
          label="I already have a code"
          onPress={() => {
            const missing = accountIdError(accountId);
            if (missing) {
              setError(missing);
              return;
            }
            setError(null);
            setActivationId(null);
            setCode("");
            setStep("code");
          }}
        />
        <LinkText label="Back to sign in" onPress={() => router.replace("/login")} />
      </View>
    </AuthLayout>
  );
}
