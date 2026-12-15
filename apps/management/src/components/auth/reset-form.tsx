"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { forgotPassword, resetPassword } from "@/api/agents/auth";
import { resetPasswordRequestSchema, type ResetPasswordRequest } from "@/api/schemas/auth.schema";
import { AUTH_LINK, AuthError } from "@/components/auth/auth-shell";
import { AuthFormField, AuthSubmit } from "@/components/auth/form-field";
import { Form } from "@/components/ui/form";
import { getErrorMessage } from "@/lib/errors";

const RESEND_AFTER_S = 60;

/** Code + new password. `email` fixed means the code was just sent to it. */
export function ResetForm({ email, code = "", justSent = false }: { email?: string; code?: string; justSent?: boolean }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [wait, setWait] = useState(justSent ? RESEND_AFTER_S : 0);
  const [resending, setResending] = useState(false);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const form = useForm<ResetPasswordRequest>({
    resolver: zodResolver(resetPasswordRequestSchema),
    defaultValues: { email: email ?? "", otp: code, newPassword: "", confirmNewPassword: "" },
  });

  const onSubmit = async (data: ResetPasswordRequest) => {
    setError(null);
    if (data.newPassword !== data.confirmNewPassword) {
      form.setError("confirmNewPassword", { message: "Passwords don't match" });
      return;
    }
    try {
      await resetPassword(data);
      toast.success("Password updated");
      router.replace("/login");
    } catch (e) {
      setError(getErrorMessage(e, "That code is wrong or has expired."));
    }
  };

  const resend = async () => {
    const to = form.getValues("email");
    if (!to) return;
    setResending(true);
    setError(null);
    try {
      await forgotPassword({ email: to });
      toast.success("New code sent");
      setWait(RESEND_AFTER_S);
    } catch (e) {
      setError(getErrorMessage(e, "Couldn't send a new code. Try again."));
    } finally {
      setResending(false);
    }
  };

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} className="flex flex-col gap-3.5" noValidate>
        {error ? <AuthError>{error}</AuthError> : null}
        {email ? null : (
          <AuthFormField control={form.control} name="email" label="Email" type="email" autoComplete="username" inputMode="email" autoFocus />
        )}
        <AuthFormField
          control={form.control}
          name="otp"
          label="6-digit code"
          type="code"
          autoFocus={Boolean(email)}
          aside={
            <button type="button" onClick={resend} disabled={wait > 0 || resending} className={`${AUTH_LINK} disabled:no-underline disabled:opacity-60`}>
              {wait > 0 ? `Resend in ${wait}s` : resending ? "Sending…" : "Resend code"}
            </button>
          }
        />
        <AuthFormField control={form.control} name="newPassword" label="New password" type="password" autoComplete="new-password" />
        <AuthFormField control={form.control} name="confirmNewPassword" label="Confirm password" type="password" autoComplete="new-password" />
        <AuthSubmit loading={form.formState.isSubmitting}>Update password</AuthSubmit>
      </form>
    </Form>
  );
}
