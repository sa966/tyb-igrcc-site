import { Suspense } from "react";
import { TeeTimesClient } from "./TeeTimesClient";

export default function TeeTimesPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-primary/60">Loading tee times...</div>}>
      <TeeTimesClient />
    </Suspense>
  );
}
