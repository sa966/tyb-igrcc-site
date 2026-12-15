"use client";

import { Button } from "@/components/ui/button";

/** Shown instead of a crashed page. Never shows the error itself. */
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 px-4 text-center">
      <h1 className="text-lg font-medium text-foreground">Something went wrong</h1>
      <p className="max-w-sm text-sm text-muted-foreground">This page didn&apos;t load. Try again, or come back in a moment.</p>
      <Button onClick={reset}>Try again</Button>
    </div>
  );
}
