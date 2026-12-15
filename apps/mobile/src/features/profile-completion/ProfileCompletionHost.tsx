import React, { useCallback, useEffect, useState } from "react";
import { Keyboard, Platform, View } from "react-native";
import { CheckCircle2, Flag, Mail, User } from "lucide-react-native";
import { Button, Dialog, Field, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ProfileCompletionStatus } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { FormAlert } from "../../components/form-alert";
import { describeError } from "../../lib/errors";
import { GENDER_OPTIONS, saveGender, type Gender } from "../../lib/gender";
import {
  finishProfileCompletion,
  requestVerifiedEmail,
  resetProfileCompletion,
  subscribeProfileCompletion,
  type CompletionRequest,
  type CompletionStep,
} from "./store";

/** Backend's structured error, or a fallback. */
function apiError(e: unknown): { code?: string; message?: string } {
  const data = (e as { response?: { data?: unknown } } | null)?.response?.data;
  if (!data || typeof data !== "object") return {};
  const o = data as Record<string, unknown>;
  const nested = o.detail && typeof o.detail === "object" ? (o.detail as Record<string, unknown>) : o;
  return {
    code: typeof nested.code === "string" ? nested.code : undefined,
    message: typeof nested.message === "string" ? nested.message : typeof o.message === "string" ? o.message : undefined,
  };
}

/** Lifts the card clear of the keyboard (the dialog is vertically centred). */
function useKeyboardLift() {
  const [lift, setLift] = useState(0);
  useEffect(() => {
    const showEvt = Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow";
    const hideEvt = Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide";
    const show = Keyboard.addListener(showEvt, (e) => setLift(e.endCoordinates.height));
    const hide = Keyboard.addListener(hideEvt, () => setLift(0));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);
  return lift;
}

function IconBadge({ Icon, tone = "brand" }: { Icon: typeof Mail; tone?: "brand" | "accent" }) {
  return (
    <View
      style={{
        width: 52,
        height: 52,
        borderRadius: radius.full,
        backgroundColor: tone === "brand" ? semantic.colors.brandSoft : semantic.colors.accentSoft,
        alignItems: "center",
        justifyContent: "center",
        marginBottom: spacing.lg,
      }}
    >
      <Icon size={24} strokeWidth={2.2} color={tone === "brand" ? semantic.colors.brand : semantic.colors.accentStrong} />
    </View>
  );
}

function StepDots({ index, total }: { index: number; total: number }) {
  if (total < 2) return null;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd, marginBottom: spacing.lg }}>
      {Array.from({ length: total }).map((_, i) => (
        <View
          key={i}
          style={{
            height: 6,
            width: i === index ? 20 : 6,
            borderRadius: radius.full,
            backgroundColor: i <= index ? semantic.colors.brand : semantic.colors.border,
          }}
        />
      ))}
      <Text variant="caption" tone="textMuted" style={{ marginLeft: spacing.sm }}>
        Step {index + 1} of {total}
      </Text>
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Email step                                                          */
/* ------------------------------------------------------------------ */

function EmailStep({
  initialEmail,
  gate,
  onDone,
}: {
  initialEmail: string;
  /** Opened because a payment needs an email. */
  gate: boolean;
  onDone: () => void;
}) {
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [phase, setPhase] = useState<"enter" | "code">("enter");
  const [busy, setBusy] = useState<"send" | "verify" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [inUse, setInUse] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // The payment gate's email on file arrives after mount: prefill it unless
  // the user has already typed something.
  const [seenInitial, setSeenInitial] = useState(initialEmail);
  if (initialEmail !== seenInitial) {
    setSeenInitial(initialEmail);
    if (!email) setEmail(initialEmail);
  }

  async function send() {
    const value = email.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value)) {
      setError("Enter a valid email address.");
      return;
    }
    setBusy("send");
    setError(null);
    setInUse(false);
    setNotice(null);
    try {
      const res = await client().startProfileEmail(value);
      if (res.already_verified) {
        onDone();
        return;
      }
      setCode("");
      setPhase("code");
      setNotice(`We've sent a 6-digit code to ${res.email ?? value}.`);
    } catch (e) {
      const { code: errCode, message } = apiError(e);
      if (errCode === "EMAIL_IN_USE") setInUse(true);
      setError(message ?? "We couldn't send a code right now. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  async function verify() {
    if (code.trim().length !== 6) {
      setError("Enter the 6-digit code from the email.");
      return;
    }
    setBusy("verify");
    setError(null);
    try {
      await client().verifyProfileEmail(email.trim(), code.trim());
      onDone();
    } catch (e) {
      const { code: errCode, message } = apiError(e);
      if (errCode === "EMAIL_IN_USE") {
        setInUse(true);
        setPhase("enter");
      }
      if (errCode === "TOO_MANY_ATTEMPTS") setCode("");
      setError(message ?? "That code didn't work. Check it and try again.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <View>
      <IconBadge Icon={Mail} />
      <Text variant="heading" accessibilityRole="header" style={{ color: semantic.colors.text }}>
        {phase === "code" ? "Check your inbox" : gate ? "Add your email to pay" : "Confirm your email"}
      </Text>
      <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd, lineHeight: 20 }}>
        {phase === "code"
          ? notice ?? "Enter the 6-digit code we emailed you."
          : gate
            ? "Receipts and payment confirmations go to your email. Verify it once and we'll finish your payment."
            : "We'll send receipts, booking confirmations and club news here."}
      </Text>

      <View style={{ marginTop: spacing.xl, gap: spacing.lg }}>
        {phase === "enter" ? (
          <Field
            icon={Mail}
            value={email}
            onChangeText={(v) => {
              setEmail(v);
              setInUse(false);
            }}
            placeholder="you@example.com"
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="email-address"
            autoComplete="email"
            textContentType="emailAddress"
            returnKeyType="send"
            onSubmitEditing={send}
            accessibilityLabel="Email address"
          />
        ) : (
          <Field
            value={code}
            onChangeText={(v) => setCode(v.replace(/\D/g, "").slice(0, 6))}
            placeholder="••••••"
            keyboardType="number-pad"
            textContentType="oneTimeCode"
            autoComplete="one-time-code"
            maxLength={6}
            autoFocus
            returnKeyType="done"
            onSubmitEditing={verify}
            accessibilityLabel="6-digit code"
            style={{ fontSize: 22, letterSpacing: 8, textAlign: "center" }}
          />
        )}

        {error ? <FormAlert message={error} /> : null}
        {inUse ? (
          <Text variant="meta" tone="textMuted" style={{ lineHeight: 17 }}>
            {"Already have a TYB account with this email? Sign in with it and link your membership from your profile, or ask the club desk to help."}
          </Text>
        ) : null}

        {phase === "enter" ? (
          <Button label="Send code" loading={busy === "send"} onPress={send} />
        ) : (
          <>
            <Button label="Verify email" loading={busy === "verify"} onPress={verify} />
            <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
              <Pressable onPress={() => setPhase("enter")} hitSlop={8} accessibilityRole="button">
                <Text variant="meta" tone="brand" style={{ fontWeight: "600" }}>
                  Change email
                </Text>
              </Pressable>
              <Pressable onPress={send} hitSlop={8} disabled={busy !== null} accessibilityRole="button">
                <Text variant="meta" tone="brand" style={{ fontWeight: "600" }}>
                  Resend code
                </Text>
              </Pressable>
            </View>
          </>
        )}
      </View>
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Handicap step                                                       */
/* ------------------------------------------------------------------ */

/** "12.4" -> 12.4; "+2.1" (a plus handicap) -> -2.1. */
function parseHandicap(raw: string): number | null {
  const s = raw.trim().replace(",", ".");
  if (!/^[+-]?\d{1,2}(\.\d)?$/.test(s)) return null;
  const n = Number(s.replace(/^\+/, ""));
  const value = s.startsWith("+") ? -n : n;
  return value >= -10 && value <= 54 ? value : null;
}

function HandicapStep({ onDone }: { onDone: () => void }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState<"save" | "beginner" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save(beginner: boolean) {
    const handicap = beginner ? null : parseHandicap(value);
    if (!beginner && handicap === null) {
      setError("Enter a handicap index between +10 and 54, e.g. 18.4.");
      return;
    }
    setBusy(beginner ? "beginner" : "save");
    setError(null);
    try {
      await client().confirmProfileHandicap(beginner ? { beginner: true } : { handicap: handicap as number });
      onDone();
    } catch (e) {
      const { code, message } = apiError(e);
      if (code === "HANDICAP_ALREADY_CONFIRMED") {
        onDone();
        return;
      }
      setError(message ?? "We couldn't save your handicap. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <View>
      <IconBadge Icon={Flag} tone="accent" />
      <Text variant="heading" accessibilityRole="header" style={{ color: semantic.colors.text }}>
        {"What\u2019s your handicap?"}
      </Text>
      <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd, lineHeight: 20 }}>
        Your handicap index sets your strokes in rounds and competitions. You can ask the club to update it later.
      </Text>
      <View style={{ marginTop: spacing.xl, gap: spacing.lg }}>
        <Field
          icon={Flag}
          value={value}
          onChangeText={setValue}
          placeholder="e.g. 18.4"
          keyboardType={Platform.OS === "ios" ? "numbers-and-punctuation" : "decimal-pad"}
          returnKeyType="done"
          onSubmitEditing={() => save(false)}
          accessibilityLabel="Handicap index"
          style={{ fontSize: 18 }}
        />
        <Text variant="caption" tone="textMuted">
          Plus handicap? Enter it with a plus sign, e.g. +2.1.
        </Text>
        {error ? <FormAlert message={error} /> : null}
        <Button label="Save handicap" loading={busy === "save"} disabled={busy !== null} onPress={() => save(false)} />
        <Button
          tone="outline"
          label="I don't have a handicap yet"
          loading={busy === "beginner"}
          disabled={busy !== null}
          onPress={() => save(true)}
        />
        <Text variant="caption" tone="textMuted" style={{ textAlign: "center" }}>
          {"New to golf? We\u2019ll start you at 54 \u2014 the beginner maximum."}
        </Text>
      </View>
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Gender step                                                         */
/* ------------------------------------------------------------------ */

function GenderStep({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState<Gender | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function save(gender: Gender) {
    setBusy(gender);
    setError(null);
    try {
      await saveGender(gender);
      onDone();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <View>
      <IconBadge Icon={User} />
      <Text variant="heading" accessibilityRole="header" style={{ color: semantic.colors.text }}>
        {"What\u2019s your gender?"}
      </Text>
      <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd, lineHeight: 20 }}>
        Some tee times, like Thursday Ladies&apos; morning, are reserved for women. You can change this later in your profile.
      </Text>
      <View style={{ marginTop: spacing.xl, gap: spacing.lg }}>
        {error ? <FormAlert message={error} /> : null}
        {GENDER_OPTIONS.map((o) => (
          <Button
            key={o.value}
            tone="outline"
            label={o.label}
            loading={busy === o.value}
            disabled={busy !== null}
            onPress={() => save(o.value)}
          />
        ))}
      </View>
    </View>
  );
}

/* ------------------------------------------------------------------ */
/* Host                                                                */
/* ------------------------------------------------------------------ */

/**
 * Renders the profile-completion pop-up (one step at a time) and handles
 * the payment email gate app-wide. Mount once at the root, inside
 * AuthProvider; the player home triggers the automatic prompt.
 */
export function ProfileCompletionHost() {
  const { status, refreshProfile } = useAuth();
  const [request, setRequest] = useState<CompletionRequest | null>(null);
  const [shown, setShown] = useState<CompletionRequest | null>(null);
  const [stepIndex, setStepIndex] = useState(0);
  const [completed, setCompleted] = useState(false);
  const [snoozing, setSnoozing] = useState(false);
  const [gateStatus, setGateStatus] = useState<ProfileCompletionStatus | null>(null);
  const lift = useKeyboardLift();

  useEffect(() => subscribeProfileCompletion(setRequest), []);

  // Pay actions refused for lack of an email open the email step, then the
  // API client retries the payment.
  useEffect(() => {
    if (status !== "signedIn") {
      resetProfileCompletion();
      return;
    }
    return client().setEmailRequiredHandler(requestVerifiedEmail);
  }, [status]);

  // A new request resets the flow (state adjusted during render, React's
  // recommended alternative to an effect here).
  if (request && request.id !== shown?.id) {
    setShown(request);
    setStepIndex(0);
    setCompleted(false);
    setGateStatus(null);
  }

  // The payment gate opens without a status; fetch it to prefill the email.
  useEffect(() => {
    if (request?.mode !== "email") return;
    let alive = true;
    client()
      .getProfileCompletion()
      .then((s) => {
        if (alive) setGateStatus(s);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [request]);

  const close = useCallback(
    (done: boolean) => {
      if (request) finishProfileCompletion(request.id, done);
    },
    [request],
  );

  const req = request ?? shown;
  if (!req) return null;

  const steps: CompletionStep[] = req.steps;
  const step = steps[Math.min(stepIndex, steps.length - 1)];
  const isGate = req.mode === "email";
  const initialEmail = (req.status ?? gateStatus)?.email ?? "";

  function advance() {
    void refreshProfile();
    if (isGate) {
      close(true);
      return;
    }
    if (stepIndex + 1 < steps.length) setStepIndex(stepIndex + 1);
    else setCompleted(true);
  }

  async function remindLater() {
    setSnoozing(true);
    try {
      await client().snoozeProfileCompletion();
    } catch {
      // still close — the prompt only shows once per session anyway
    } finally {
      setSnoozing(false);
      close(false);
    }
  }

  return (
    <Dialog
      visible={Boolean(request)}
      onDismiss={isGate || completed ? () => close(completed) : undefined}
      dismissOnBackdrop={false}
      accessibilityLabel={isGate ? "Add your email" : "Complete your profile"}
      style={{ marginBottom: lift }}
    >
      {completed ? (
        <View style={{ alignItems: "center" }}>
          <IconBadge Icon={CheckCircle2} />
          <Text variant="heading" accessibilityRole="header" style={{ color: semantic.colors.text, textAlign: "center" }}>
            {"You\u2019re all set"}
          </Text>
          <Text variant="body" tone="textMuted" style={{ marginTop: spacing.smd, textAlign: "center", lineHeight: 20 }}>
            Your profile is complete.
          </Text>
          <Button label="Done" onPress={() => close(true)} style={{ marginTop: spacing.xl, alignSelf: "stretch" }} />
        </View>
      ) : (
        <>
          {!isGate ? <StepDots index={stepIndex} total={steps.length} /> : null}
          {step === "email" ? (
            <EmailStep key={`email-${req.id}`} initialEmail={initialEmail} gate={isGate} onDone={advance} />
          ) : step === "gender" ? (
            <GenderStep key={`gender-${req.id}`} onDone={advance} />
          ) : (
            <HandicapStep key={`handicap-${req.id}`} onDone={advance} />
          )}
          <Pressable
            onPress={isGate ? () => close(false) : remindLater}
            disabled={snoozing}
            hitSlop={8}
            accessibilityRole="button"
            style={{ alignSelf: "center", marginTop: spacing.lg, paddingVertical: spacing.sm }}
          >
            <Text variant="meta" tone="textMuted" style={{ fontWeight: "600" }}>
              {isGate ? "Not now" : snoozing ? "Okay…" : "Remind me later"}
            </Text>
          </Pressable>
        </>
      )}
    </Dialog>
  );
}
