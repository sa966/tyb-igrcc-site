import type { Metadata } from "next";
import { Suspense } from "react";

import { AuthShell } from "@/components/auth/auth-shell";
import { ResetPasswordClient } from "./ResetPasswordClient";

export const metadata: Metadata = {
  title: "Reset password | TYB IGRCC",
  description: "TYB International Golf & Country Club staff console.",
  robots: { index: false, follow: false },
};


export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<AuthShell title="Set a new password" />}>
      <ResetPasswordClient />
    </Suspense>
  );
}
