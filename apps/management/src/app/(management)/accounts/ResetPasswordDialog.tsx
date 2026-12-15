"use client";

import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

import { resetAccountPassword, type ResetPasswordMode, type ResetPasswordResult } from "@/api/agents/accounts";
import { ConfirmShell } from "@/components/ui/app-dialog";
import { PasswordReveal } from "@/components/ui/password-reveal";
import { getErrorMessage } from "@/lib/errors";

export type ResetPasswordTarget = { id: string; label: string; email?: string | null };

const MODES: { value: ResetPasswordMode; title: string; hint: string }[] = [
  { value: "email", title: "Email it to the user", hint: "The new password is sent to their email address." },
  { value: "manual", title: "Show it so I can copy it", hint: "Shown once, here. Send it to them yourself." },
];

/** Reset a password: pick how to deliver it, confirm, then see the outcome. */
export function ResetPasswordDialog({
  account,
  onClose,
}: {
  account: ResetPasswordTarget | null;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<ResetPasswordMode>(account?.email ? "email" : "manual");
  const [result, setResult] = useState<ResetPasswordResult | null>(null);
  const reset = useMutation({ mutationFn: (m: ResetPasswordMode) => resetAccountPassword(account!.id, m) });

  useEffect(() => {
    setMode(account?.email ? "email" : "manual");
    setResult(null);
    reset.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [account?.id]);

  const close = () => {
    setResult(null);
    onClose();
  };

  const submit = () => {
    reset.mutate(mode, {
      onSuccess: (data) => setResult(data),
      onError: (error) => toast.error(getErrorMessage(error, "Couldn't reset the password")),
    });
  };

  if (!account) return null;

  if (result) {
    const password = result.temporary_password;
    return (
      <ConfirmShell
        open
        onOpenChange={(next) => !next && close()}
        title="Password reset"
        description={`${account.label} has been signed out of every device.`}
        confirmLabel="Done"
        showCancel={false}
        onConfirm={close}
      >
        {password ? (
          <PasswordReveal
            password={password}
            note="This is the only time the password is shown. Copy it now and send it to them; they should change it after signing in."
          />
        ) : result.email_sent ? (
          <p className="text-sm text-foreground">The new password was emailed to {account.email}.</p>
        ) : (
          <p className="text-sm text-destructive">
            The password was reset but the email could not be sent, so they cannot sign in yet. Reset it again and choose
            to show the password instead.
          </p>
        )}
      </ConfirmShell>
    );
  }

  return (
    <ConfirmShell
      open
      onOpenChange={(next) => !next && close()}
      title="Reset password?"
      description={`${account.label} is signed out everywhere and gets a new random password. The old one stops working.`}
      confirmLabel="Reset password"
      tone="danger"
      busy={reset.isPending}
      onConfirm={submit}
    >
      <fieldset className="flex flex-col gap-2" disabled={reset.isPending}>
        <legend className="sr-only">How to deliver the new password</legend>
        {MODES.map((m) => {
          const unavailable = m.value === "email" && !account.email;
          return (
            <label
              key={m.value}
              className="flex cursor-pointer items-start gap-2 rounded-md border border-border p-3 text-sm has-[:checked]:border-primary aria-disabled:opacity-50"
              aria-disabled={unavailable}
            >
              <input
                type="radio"
                name="reset-password-mode"
                className="mt-1"
                value={m.value}
                checked={mode === m.value}
                disabled={unavailable}
                onChange={() => setMode(m.value)}
              />
              <span>
                <span className="block font-medium text-foreground">{m.title}</span>
                <span className="block text-muted-foreground">
                  {unavailable ? "This account has no email address." : m.hint}
                </span>
              </span>
            </label>
          );
        })}
      </fieldset>
    </ConfirmShell>
  );
}
