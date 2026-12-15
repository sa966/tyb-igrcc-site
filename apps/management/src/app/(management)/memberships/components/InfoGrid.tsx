"use client";

import type { InfoRow } from "../types";

type InfoGridProps = {
  rows: InfoRow[];
};

export function InfoGrid({ rows }: InfoGridProps) {
  return (
    <dl className="grid gap-3 sm:grid-cols-2">
      {rows.map((row) => (
        <div
          key={row.label}
          className="flex flex-col gap-1 rounded-[14px] border border-primary/12 bg-white/85 px-3 py-2"
        >
          <dt className="text-[11px] uppercase text-primary/60">
            {row.label}
          </dt>
          <dd className="text-sm font-medium text-foreground">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}
