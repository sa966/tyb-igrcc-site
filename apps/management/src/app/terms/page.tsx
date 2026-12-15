import type { Metadata } from "next";

import { LegalPage } from "@/components/legal/legal-page";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Terms of Use | TYB IGRCC",
  description: "Terms of Use for TYB International Golf & Country Club",
};

export default function TermsPage() {
  return <LegalPage slug="terms" fallbackTitle="Terms of Use" path="/terms" />;
}
