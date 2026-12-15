import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export type InfoRow = {
  label: string;
  value: ReactNode;
};

/**
 * A grid of bordered label/value cards, used across most of the admin
 * detail views (tee times, payments, rounds, scorecards, tournaments) --
 * previously five byte-for-byte-identical copies of this same markup.
 */
export function InfoGrid({ rows, className }: { rows: InfoRow[]; className?: string }) {
  return (
    <dl data-overlay-record className={cn("grid gap-3 sm:grid-cols-2", className)}>
      {rows.map((row) => (
        <div
          key={row.label}
          className="flex flex-col gap-1 rounded-md border border-border bg-card px-3 py-2"
        >
          <dt className="text-[11px] text-muted-foreground">{row.label}</dt>
          <dd className="text-sm font-medium text-foreground">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}
