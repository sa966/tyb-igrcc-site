import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthShell } from "@/components/auth/auth-shell";
import { LoginClient } from "./LoginClient";

export const metadata: Metadata = {
  title: "Sign in | TYB IGRCC",
  description: "TYB International Golf & Country Club staff console.",
  robots: { index: false, follow: false },
};


export default function LoginPage() {
  return (
    <Suspense fallback={<AuthShell title="Sign in" />}>
      <LoginClient />
    </Suspense>
  );
}
