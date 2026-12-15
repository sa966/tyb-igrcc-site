import { Suspense } from "react";
import { MarshalClient } from "./MarshalClient";

export default function MarshalPage() {
  return (
    <Suspense fallback={null}>
      <MarshalClient />
    </Suspense>
  );
}
