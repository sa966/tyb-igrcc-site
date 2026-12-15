import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Bordered, dense layout primitives for operational tools (starter desk,
 * marshal console, etc.) -- deliberately the opposite of the app's
 * decorative gradient/glassmorphism card style. No shadows, no gradients,
 * subtle rounded-md corners, small mono labels. Modeled on real ops-tool
 * conventions (dense metric strips, bordered panels, status chips) rather
 * than a marketing dashboard look.
 */

export function PageHeader({
  title,
  subtitle,
  actions,
  className,
}: {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-end justify-between gap-3 border-b border-border bg-card px-4 py-3",
        className,
      )}
    >
      <div className="min-w-0">
        <h1 className="truncate text-lg font-semibold tracking-tight text-foreground">
          {title}
        </h1>
        {subtitle && <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function PageBody({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <div className={cn("space-y-4 p-4", className)}>{children}</div>;
}

export function Panel({
  title,
  description,
  actions,
  children,
  className,
  bodyClassName,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section
      data-slot="ops-panel"
      className={cn(
        "flex min-w-0 flex-col overflow-hidden rounded-lg border border-border bg-card",
        className,
      )}
    >
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-foreground">{title}</h2>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 items-center gap-1.5">{actions}</div>}
      </header>
      <div className={cn("min-w-0 flex-1", bodyClassName)}>{children}</div>
    </section>
  );
}

export function Metric({
  label,
  value,
  sub,
  tone = "default",
  className,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  tone?: "default" | "ok" | "warn" | "crit";
  className?: string;
}) {
  return (
    <div className={cn("min-w-0 rounded-lg border border-border bg-card p-4", className)}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div
        className={cn(
          "mt-1.5 truncate text-xl font-semibold leading-none tabular-nums",
          tone === "ok" && "text-primary",
          tone === "warn" && "text-amber-700",
          tone === "crit" && "text-red-700",
          tone === "default" && "text-foreground",
        )}
      >
        {value}
      </div>
      {sub && <div className="mt-1 truncate text-xs text-muted-foreground">{sub}</div>}
    </div>
  );
}

const STATUS_TONE: Record<string, { dot: string; text: string; label: string }> = {
  confirmed: { dot: "bg-primary", text: "text-primary", label: "Confirmed" },
  booked: { dot: "bg-primary", text: "text-primary", label: "Booked" },
  checked_in: { dot: "bg-blue-600", text: "text-blue-800", label: "Checked in" },
  validated: { dot: "bg-blue-600", text: "text-blue-800", label: "Validated" },
  pending: { dot: "bg-amber-500", text: "text-amber-800", label: "Pending" },
  cancelled: { dot: "bg-red-500", text: "text-red-800", label: "Cancelled" },
  complete: { dot: "bg-muted-foreground", text: "text-muted-foreground", label: "Complete" },
  in_progress: { dot: "bg-blue-600", text: "text-blue-800", label: "In progress" },
  stalled: { dot: "bg-amber-500", text: "text-amber-800", label: "Stalled" },
  active: { dot: "bg-primary", text: "text-primary", label: "Active" },
  inactive: { dot: "bg-muted-foreground", text: "text-muted-foreground", label: "Inactive" },
  default: { dot: "bg-muted-foreground", text: "text-muted-foreground", label: "Unknown" },
};

export function StatusChip({ status, className }: { status?: string | null; className?: string }) {
  const key = (status ?? "").toLowerCase().replace(/\s+/g, "_");
  const tone = STATUS_TONE[key] ?? { ...STATUS_TONE.default, label: status ?? "Unknown" };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border border-current/20 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide",
        tone.text,
        className,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", tone.dot)} />
      {tone.label}
    </span>
  );
}

export function EmptyState({ label }: { label: React.ReactNode }) {
  return (
    <div className="flex items-center justify-center rounded-md border border-dashed border-border px-4 py-10 text-xs text-muted-foreground">
      {label}
    </div>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center px-4 py-10 text-xs text-muted-foreground">
      {label}
    </div>
  );
}
