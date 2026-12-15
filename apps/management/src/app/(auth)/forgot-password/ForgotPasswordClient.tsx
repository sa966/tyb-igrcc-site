"use client";

import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";

import { forgotPassword } from "@/api/agents/auth";
import { forgotPasswordRequestSchema, type ForgotPasswordRequest } from "@/api/schemas/auth.schema";
import { AUTH_LINK, AuthError, AuthShell } from "@/components/auth/auth-shell";
import { AuthFormField, AuthSubmit } from "@/components/auth/form-field";
import { ResetForm } from "@/components/auth/reset-form";
import { Form } from "@/components/ui/form";
import { getErrorMessage } from "@/lib/errors";

const backToSignIn = (
  <Link href="/login" className={AUTH_LINK}>
    Back to sign in
  </Link>
);

/** Email → code + new password, on one page. */
export function ForgotPasswordClient() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const form = useForm<ForgotPasswordRequest>({
    resolver: zodResolver(forgotPasswordRequestSchema),
    defaultValues: { email: "" },
  });

  const onSubmit = async (data: ForgotPasswordRequest) => {
    setError(null);
    try {
      await forgotPassword(data);
      setSentTo(data.email);
    } catch (e) {
      setError(getErrorMessage(e, "Couldn't send the code. Try again."));
    }
  };

  if (sentTo) {
    // Same wording whether or not the email has an account.
    return (
      <AuthShell
        title="Check your email"
        subtitle={
          <>
            If <span className="font-medium text-foreground">{sentTo}</span> has an account, a code is on its way.{" "}
            <button type="button" className={AUTH_LINK} onClick={() => setSentTo(null)}>
              Change
            </button>
          </>
        }
        footer={backToSignIn}
      >
        <ResetForm email={sentTo} justSent />
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Forgot password?" subtitle="We'll email you a code to set a new one." footer={backToSignIn}>
      <Form {...form}>
        <form onSubmit={form.handleSubmit(onSubmit)} className="flex flex-col gap-3.5" noValidate>
          {error ? <AuthError>{error}</AuthError> : null}
          <AuthFormField control={form.control} name="email" label="Email" type="email" autoComplete="username" inputMode="email" autoFocus />
          <AuthSubmit loading={form.formState.isSubmitting}>Send code</AuthSubmit>
        </form>
      </Form>
    </AuthShell>
  );
}
