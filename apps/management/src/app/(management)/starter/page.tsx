import { Suspense } from "react";
import { StarterClient } from "./StarterClient";

export default function StarterPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-primary/60">Loading starter desk...</div>}>
      <StarterClient />
    </Suspense>
  );
}
