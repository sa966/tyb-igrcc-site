import type { Metadata } from "next";
import { ForgotPasswordClient } from "./ForgotPasswordClient";

export const metadata: Metadata = {
  title: "Forgot password | TYB IGRCC",
  description: "TYB International Golf & Country Club staff console.",
  robots: { index: false, follow: false },
};


export default function ForgotPasswordPage() {
  return <ForgotPasswordClient />;
}
