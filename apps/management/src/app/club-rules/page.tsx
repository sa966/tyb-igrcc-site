import type { Metadata } from "next";

import { LegalPage } from "@/components/legal/legal-page";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Club Rules | TYB IGRCC",
  description: "Club Rules for TYB International Golf & Country Club",
};

export default function ClubRulesPage() {
  return <LegalPage slug="club_rules" fallbackTitle="Club Rules" path="/club-rules" />;
}
