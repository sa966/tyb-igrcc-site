"use client";

import Link from "next/link";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";

import { completeSignIn, startSignIn, type SignInChallenge } from "@/api/agents/auth";
import { getMyAccess } from "@/api/agents/access";
import { loginRequestSchema, type LoginRequest } from "@/api/schemas/auth.schema";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AUTH_LINK, AuthError, AuthShell } from "@/components/auth/auth-shell";
import { AuthFormField, AuthSubmit } from "@/components/auth/form-field";
import { Form } from "@/components/ui/form";
import { getErrorMessage } from "@/lib/errors";
import { NON_STAFF_LOGIN_MESSAGE, canAccessRoute, homeRouteFor, isConsoleRole, safeRedirectPath } from "@/lib/roles";

const subscribeToHydration = () => () => {};
const isClient = () => true;
const isServer = () => false;

export function LoginClient() {
  const hydrated = useSyncExternalStore(subscribeToHydration, isClient, isServer);
  const router = useRouter();
  const searchParams = useSearchParams();
  // The layout guard signs golfer/guest sessions out and lands them here.
  const [error, setError] = useState<string | null>(
    searchParams.get("error") === "not-staff" ? NON_STAFF_LOGIN_MESSAGE : null,
  );

  const [challenge, setChallenge] = useState<SignInChallenge | null>(null);
  const [code, setCode] = useState("");
  const [verifying, setVerifying] = useState(false);
  const form = useForm<LoginRequest>({
    resolver: zodResolver(loginRequestSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (data: LoginRequest) => {
    setError(null);
    try {
      setChallenge(await startSignIn(data));
      form.resetField("password");
    } catch (e) {
      setError(getErrorMessage(e, "Couldn't sign you in. Check your email and password."));
    }
  };

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!challenge || verifying) return;
    setVerifying(true);
    setError(null);
    try {
      const account = await completeSignIn(challenge.challenge_id, code);
      if (!isConsoleRole(account.accountType)) throw new Error(NON_STAFF_LOGIN_MESSAGE);
      const access = await getMyAccess().catch(() => null);
      const redirectTo = safeRedirectPath(searchParams.get("redirectTo"));
      const home = homeRouteFor(account.accountType, access) ?? "/dashboard";
      const allowed = home === "/starter-portal" ? redirectTo?.startsWith("/starter-portal") : canAccessRoute(access, redirectTo?.split("?")[0] ?? "");
      router.replace(redirectTo && allowed ? redirectTo : home);
    } catch (e) {
      setError(getErrorMessage(e, "Couldn't verify the code."));
      setVerifying(false);
    }
  }

  if (challenge) {
    const local = challenge.delivery === "local";
    return (
      <AuthShell title={local ? "Enter verification code" : "Check your email"}>
        <form method="post" onSubmit={verify} className="flex flex-col gap-4">
          <p className="text-sm text-muted-foreground">
            {local
              ? "Use the local development code."
              : `Enter the code sent to ${challenge.email_hint}. It expires in ${Math.ceil(challenge.expires_in / 60)} minutes.`}
          </p>
          {error ? <AuthError>{error}</AuthError> : null}
          <div className="grid gap-2">
            <Label htmlFor="sign-in-code">Verification code</Label>
            <Input
              id="sign-in-code" name="code" value={code} onChange={(event) => setCode(event.target.value.replace(/[^0-9]/g, ""))}
              inputMode="numeric" autoComplete="one-time-code" autoFocus maxLength={8} pattern="[0-9]{8}" required disabled={verifying}
            />
          </div>
          <AuthSubmit loading={verifying}>Verify and sign in</AuthSubmit>
          <Button type="button" variant="ghost" disabled={verifying} onClick={() => { setChallenge(null); setCode(""); setError(null); }}>Start again</Button>
        </form>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Welcome back"
    >
      <Form {...form}>
        <form method="post" onSubmit={form.handleSubmit(onSubmit)} noValidate>
          <fieldset disabled={!hydrated} className="flex flex-col gap-3.5">
            {error ? <AuthError>{error}</AuthError> : null}
            <AuthFormField control={form.control} name="email" label="Email" type="email" autoComplete="username" inputMode="email" autoFocus />
            <AuthFormField
              control={form.control}
              name="password"
              label="Password"
              type="password"
              autoComplete="current-password"
              aside={
                <Link href="/forgot-password" className={AUTH_LINK}>
                  Forgot password?
                </Link>
              }
            />
            <AuthSubmit loading={form.formState.isSubmitting}>Continue</AuthSubmit>
          </fieldset>
        </form>
      </Form>
    </AuthShell>
  );
}
