import React, { useState } from "react";
import { View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { Check, KeyRound, Lock, Mail, Phone, User } from "lucide-react-native";
import { Button, Field, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { useFeatureFlag } from "../../lib/feature-flags";
import { useRemoteConfig } from "../../lib/remote-config";
import { serverErrorCode, serverErrorField, serverErrorMessage } from "../../lib/errors";
import { AuthLayout } from "../../components/auth-layout";
import { AccountIdInput, SegmentedTabs, accountIdError, accountIdValue, initialAccountId } from "../../components/auth-controls";
import { FormAlert } from "../../components/form-alert";
import { PasswordField } from "../../components/password-field";
import { LegalLinks, SocialAuthButtons, useSocialAuth } from "../../components/social-auth";

type Step = "account" | "profile";
const STEPS: { id: Step; label: string }[] = [
  { id: "account", label: "Account" },
  { id: "profile", label: "Profile" },
];

function StepIndicator({ step }: { step: Step }) {
  const activeIndex = STEPS.findIndex((s) => s.id === step);
  return (
    <View style={{ flexDirection: "row", alignItems: "center", marginBottom: spacing.lg }}>
      {STEPS.map((s, i) => {
        const isActive = i === activeIndex;
        const isDone = i < activeIndex;
        return (
          <React.Fragment key={s.id}>
            {i > 0 ? (
              <View
                style={{
                  flex: 1,
                  height: 1,
                  marginHorizontal: spacing.smd,
                  backgroundColor: isDone ? semantic.colors.accentStrong : "rgba(255,255,255,0.2)",
                }}
              />
            ) : null}
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.smd }}>
              <View
                style={{
                  width: 22,
                  height: 22,
                  borderRadius: radius.full,
                  alignItems: "center",
                  justifyContent: "center",
                  backgroundColor: isActive || isDone ? semantic.colors.accentStrong : "rgba(255,255,255,0.12)",
                }}
              >
                {isDone ? (
                  <Check size={12} strokeWidth={3} color="#fff" />
                ) : (
                  <Text variant="caption" style={{ color: isActive ? "#fff" : "rgba(255,255,255,0.6)", fontWeight: "800" }}>
                    {i + 1}
                  </Text>
                )}
              </View>
              <Text
                variant="caption"
                style={{ color: isActive ? "#fff" : "rgba(255,255,255,0.5)", fontWeight: isActive ? "700" : "500" }}
              >
                {s.label}
              </Text>
            </View>
          </React.Fragment>
        );
      })}
    </View>
  );
}

export default function RegisterScreen() {
  const { register, guestSignIn } = useAuth();
  const params = useLocalSearchParams<{ as?: string }>();
  const [audience, setAudience] = useState<"member" | "guest">(params.as === "guest" ? "guest" : "member");
  const [step, setStep] = useState<Step>("account");
  const [memberId, setMemberId] = useState(() => initialAccountId());
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteCode, setInviteCode] = useState("");
  const guestCodesOn = useFeatureFlag("guest_invitation_codes").enabled;

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [username, setUsername] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  /** When the user ticked the consent box (ISO), null while unticked. */
  const [acceptedAt, setAcceptedAt] = useState<string | null>(null);

  const [busy, setBusy] = useState<"next" | "create" | "member" | "invite" | null>(null);
  const [error, setError] = useState<string | null>(null);
  /** Set when the email/phone belongs to an imported club member who never
   *  activated: they activate that record instead of signing up again. */
  const [activateWith, setActivateWith] = useState<string | null>(null);
  const social = useSocialAuth("signup", () => router.replace("/") /* index redirects to the account's workspace */);

  useRemoteConfig();

  /** Imported club members already have an account: send the activation
   *  code and carry on in the activate screen at the code step. */
  async function startMemberActivation() {
    const missing = accountIdError(memberId);
    if (missing) {
      setError(missing);
      return;
    }
    setBusy("member");
    setError(null);
    try {
      const tybid = accountIdValue(memberId);
      const res = await client().startActivation(tybid);
      router.push({ pathname: "/activate", params: { tybid, activation_id: res.activation_id } });
    } catch (e) {
      setError(serverErrorMessage(e) ?? "We couldn't send your code right now. Please try again.");
    } finally {
      setBusy(null);
    }
  }

  async function joinWithInvite() {
    if (!inviteCode.trim()) {
      setError("Enter your invitation code.");
      return;
    }
    setBusy("invite");
    setError(null);
    try {
      await guestSignIn(inviteCode.trim());
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      setError(serverErrorMessage(e) ?? "That invitation code isn't valid. Check it and try again.");
    } finally {
      setBusy(null);
    }
  }

  function goToProfile() {
    if (!firstName.trim() || !lastName.trim() || !email.trim()) {
      setError("Fill in your name and email to continue.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords don't match.");
      return;
    }
    setError(null);
    setStep("profile");
  }

  async function createAccount() {
    if (!acceptedAt) {
      setError("Please agree to the Terms of Use, Privacy Policy and Club Rules to continue.");
      return;
    }
    setBusy("create");
    setError(null);
    setActivateWith(null);
    try {
      await register({
        email: email.trim(),
        password,
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        // Both optional server-side — username auto-generates from the name
        // and phone can be added later from Profile if left blank here.
        ...(username.trim() ? { username: username.trim() } : {}),
        ...(phoneNumber.trim() ? { phone_number: phoneNumber.trim() } : {}),
        // Stored on the account (accounts.accepted_terms_at).
        accepted_terms_at: acceptedAt,
      });
      router.replace("/"); // index redirects to the account's workspace
    } catch (e) {
      console.error("TYB_REGISTER_ERR", e);
      if (serverErrorCode(e) === "MEMBER_NOT_ACTIVATED") {
        setActivateWith(serverErrorField(e) === "phone_number" ? phoneNumber.trim() : email.trim());
      }
      // The backend returns precise, per-field reasons (phone/email taken,
      // etc.) — show its message instead of a generic one.
      setError(
        serverErrorMessage(e) ??
          "We couldn't create your account. Check your details and try again.",
      );
    } finally {
      setBusy(null);
    }
  }

  const footerLinks = (
    <>
      <View style={{ flexDirection: "row", justifyContent: "center", marginTop: spacing.lg }}>
        <Text variant="body" style={{ color: "rgba(255,255,255,0.5)" }}>Already have an account? </Text>
        <Pressable onPress={() => router.replace("/login")}>
          <Text variant="body" style={{ color: "#fff", fontWeight: "600" }}>Sign in</Text>
        </Pressable>
      </View>
    </>
  );

  const audienceTabs = (
    <SegmentedTabs
      options={[
        { value: "member", label: "Club member" },
        { value: "guest", label: "Guest" },
      ]}
      value={audience}
      onChange={(next) => {
        setAudience(next);
        setError(null);
      }}
    />
  );

  if (audience === "member") {
    return (
      <AuthLayout title={"Create your\naccount"} subtitle="Already a club member? Enter your Membership ID and we'll send a code to the contact the club has on file.">
        {audienceTabs}
        <AccountIdInput value={memberId} onChange={setMemberId} membershipOnly />
        {error ? <FormAlert message={error} inverted /> : null}
        <Button label="Send code" loading={busy === "member"} onPress={() => void startMemberActivation()} style={{ marginTop: spacing.md }} />
        {footerLinks}
      </AuthLayout>
    );
  }

  if (step === "account") {
    return (
      <AuthLayout title={"Create your\naccount"} subtitle="Not a member? Sign up as a guest to book tee times and pay from your wallet.">
        {audienceTabs}
        <StepIndicator step="account" />

        <View style={{ flexDirection: "row", gap: spacing.mdg }}>
          <Field label="First name" value={firstName} onChangeText={setFirstName} placeholder="Adeola" inverted containerStyle={{ flex: 1 }} />
          <Field label="Last name" value={lastName} onChangeText={setLastName} placeholder="Bankole" inverted containerStyle={{ flex: 1 }} />
        </View>
        <Field
          icon={Mail}
          label="Email"
          value={email}
          onChangeText={setEmail}
          autoCapitalize="none"
          keyboardType="email-address"
          placeholder="you@example.com"
          inverted
        />
        <PasswordField
          icon={Lock}
          label="Password"
          value={password}
          onChangeText={setPassword}
          placeholder="••••••••••"
          inverted
        />
        <PasswordField
          icon={Lock}
          label="Confirm password"
          value={confirmPassword}
          onChangeText={setConfirmPassword}
          placeholder="••••••••••"
          inverted
        />

        {error ? <FormAlert message={error} inverted /> : null}
        {social.error ? <FormAlert message={social.error} inverted /> : null}

        <Button label="Next" onPress={goToProfile} style={{ marginTop: spacing.md }} />

        <SocialAuthButtons busy={social.busy} onGoogle={social.continueWithGoogle} onApple={social.continueWithApple} />

        {!guestCodesOn ? null : inviteOpen ? (
          <>
            <Field
              icon={KeyRound}
              label="Invitation code"
              value={inviteCode}
              onChangeText={setInviteCode}
              autoCapitalize="characters"
              autoCorrect={false}
              placeholder="e.g. AB12CD"
              inverted
            />
            <Button tone="outline" label="Join with invitation code" labelStyle={{ color: "#fff" }} loading={busy === "invite"} onPress={() => void joinWithInvite()} />
          </>
        ) : (
          <Pressable onPress={() => setInviteOpen(true)} hitSlop={8} style={{ alignSelf: "center", marginTop: spacing.md }}>
            <Text variant="body" style={{ color: "rgba(255,255,255,0.6)" }}>
              Invited by a member? <Text variant="body" style={{ color: "#fff", fontWeight: "600" }}>Use your code</Text>
            </Text>
          </Pressable>
        )}
        {footerLinks}
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title={"A few more\ndetails"} subtitle="Optional. You can add these later in your profile.">
      <StepIndicator step="profile" />

      <Field
        icon={User}
        label="Username"
        value={username}
        onChangeText={setUsername}
        autoCapitalize="none"
        placeholder="Auto-generated if left blank"
        inverted
      />
      <Field
        icon={Phone}
        label="Phone number"
        value={phoneNumber}
        onChangeText={setPhoneNumber}
        keyboardType="phone-pad"
        placeholder="+234 801 234 5678"
        inverted
      />

      <View style={{ flexDirection: "row", alignItems: "flex-start", gap: spacing.mdg, marginTop: spacing.smd }}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: Boolean(acceptedAt) }}
          accessibilityLabel="I agree to the Terms of Use, Privacy Policy and Club Rules"
          hitSlop={10}
          onPress={() => {
            setAcceptedAt((v) => (v ? null : new Date().toISOString()));
            setError(null);
          }}
          style={{
            width: 22,
            height: 22,
            borderRadius: 6,
            borderWidth: 1.5,
            borderColor: acceptedAt ? semantic.colors.accentStrong : "rgba(255,255,255,0.55)",
            backgroundColor: acceptedAt ? semantic.colors.accentStrong : "transparent",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {acceptedAt ? <Check size={14} strokeWidth={3.5} color="#fff" /> : null}
        </Pressable>
        <Text variant="meta" style={{ color: "rgba(255,255,255,0.78)", flex: 1 }}>
          I agree to the <LegalLinks />, including the course etiquette and the TYB handicap system.
        </Text>
      </View>

      {error ? <FormAlert message={error} inverted /> : null}
      {activateWith ? (
        <Button
          label="Activate my club account"
          onPress={() => router.replace({ pathname: "/activate", params: { tybid: activateWith } })}
          style={{ marginTop: spacing.md }}
        />
      ) : null}

      <Button
        label="Create account"
        loading={busy === "create"}
        disabled={!acceptedAt}
        onPress={createAccount}
        style={{ marginTop: spacing.md }}
      />
      <Pressable onPress={() => setStep("account")} style={{ alignSelf: "center", marginTop: spacing.smd }} hitSlop={8}>
        <Text variant="body" style={{ color: "rgba(255,255,255,0.7)", fontWeight: "600" }}>Back</Text>
      </Pressable>

      {footerLinks}
    </AuthLayout>
  );
}