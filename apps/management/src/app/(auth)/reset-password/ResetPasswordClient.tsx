"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { AUTH_LINK, AuthShell } from "@/components/auth/auth-shell";
import { ResetForm } from "@/components/auth/reset-form";

/** Landing page for the emailed reset link (?email=…&code=…). */
export function ResetPasswordClient() {
  const searchParams = useSearchParams();
  const email = searchParams.get("email") ?? undefined;

  return (
    <AuthShell
      title="Reset your password"
      subtitle={email ? <span className="font-medium text-foreground">{email}</span> : undefined}
      footer={
        <Link href="/login" className={AUTH_LINK}>
          Back to sign in
        </Link>
      }
    >
      <ResetForm email={email} code={searchParams.get("code") ?? ""} />
    </AuthShell>
  );
}
