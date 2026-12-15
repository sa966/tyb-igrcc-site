import type { Metadata } from "next";

import { LegalPage } from "@/components/legal/legal-page";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Privacy Policy | TYB IGRCC",
  description: "Privacy Policy for TYB International Golf & Country Club",
};

export default function PrivacyPage() {
  return <LegalPage slug="privacy" fallbackTitle="Privacy Policy" path="/privacy" />;
}
