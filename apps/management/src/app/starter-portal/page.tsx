import type { Metadata } from "next";
import { Suspense } from "react";

import { StarterClient } from "../(management)/starter/StarterClient";

export const metadata: Metadata = {
  title: "Starter | TYB IGRCC",
  description: "TYB International Golf & Country Club starter desk.",
  robots: { index: false, follow: false },
};


export default function StarterPortalPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-primary/60">Loading starter desk...</div>}>
      <StarterClient />
    </Suspense>
  );
}
