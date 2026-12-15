import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export type StatusBadgeTone = "success" | "accent" | "destructive" | "neutral";

const TONE_CLASSES: Record<StatusBadgeTone, string> = {
  success: "border-primary/40 bg-muted text-primary",
  accent: "border-amber-400/40 bg-amber-50 text-amber-700",
  destructive: "border-red-200 bg-red-100 text-red-700",
  neutral: "border-primary/20 bg-card text-foreground",
};

/**
 * Small uppercase pill used across the admin pages for a resource's status.
 * Pages map their own domain status (tee time, payment, tournament, ...) to
 * one of these four tones -- this is just the shared shell, previously
 * reimplemented with near-identical markup in six different pages.
 */
export function StatusBadge({
  tone,
  children,
  className,
}: {
  tone: StatusBadgeTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex min-w-[6rem] items-center justify-center rounded-full border px-3 py-1 text-[11px] font-semibold uppercase",
        TONE_CLASSES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
