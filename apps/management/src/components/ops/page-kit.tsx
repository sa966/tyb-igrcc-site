"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpDown, ChevronDown, MoreHorizontal, Search } from "lucide-react";

import {
  AppDropdown,
  AppDropdownContent,
  AppDropdownItem,
  AppDropdownRadioGroup,
  AppDropdownRadioItem,
  AppDropdownSeparator,
  AppDropdownTrigger,
} from "@/components/ui/app-dropdown";
import { OpsInput } from "@/components/ops/controls";
import { cn } from "@/lib/utils";
import { canAccessRoute } from "@/lib/roles";
import { useMyAccess } from "@/hooks/use-access";

/**
 * The admin's page building blocks (the Accounts page is the reference):
 * a title row, tabs, a search box, "Label: Value" filter and sort menus,
 * a row "⋯" menu and status dots. Pages compose these instead of styling
 * their own.
 */

export type Option = { label: string; value: string };

/** Page title, one short line under it, and the page's buttons. */
export function PageTitle({
  title,
  subtitle,
  actions,
  back,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  /** Small link above the title, e.g. back to a list. */
  back?: ReactNode;
}) {
  return (
    <header data-slot="ops-page-title" className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex min-w-0 flex-col gap-1">
        {back ? <div className="text-sm text-muted-foreground">{back}</div> : null}
        <h1 className="truncate text-xl font-medium tracking-tight text-foreground">{title}</h1>
        {subtitle ? <p className="text-sm text-muted-foreground">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

/** Underlined tabs for a page's main split (e.g. account type, status). */
export function TabNav({
  tabs,
  value,
  onChange,
  label,
}: {
  tabs: Array<Option & { count?: number; alert?: boolean }>;
  value: string;
  onChange: (value: string) => void;
  label: string;
}) {
  return (
    <nav data-slot="ops-tabs" className="-mx-1 flex gap-1 overflow-x-auto border-b border-border" aria-label={label}>
      {tabs.map((tab) => {
        const active = value === tab.value;
        return (
          <button
            key={tab.value}
            type="button"
            onClick={() => onChange(tab.value)}
            aria-current={active ? "page" : undefined}
            className={cn(
              "-mb-px inline-flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 pb-2.5 pt-1 text-sm transition-colors",
              active
                ? "border-foreground font-medium text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {tab.label}
            {tab.count != null ? (
              <span className="rounded-full bg-muted px-1.5 text-xs tabular-nums text-muted-foreground">{tab.count}</span>
            ) : null}
            {tab.alert ? <span className="size-1.5 rounded-full bg-red-500" /> : null}
          </button>
        );
      })}
    </nav>
  );
}

export function SearchBox({
  value,
  onChange,
  placeholder = "Search",
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  className?: string;
}) {
  return (
    <div className={cn("relative w-full sm:w-72", className)}>
      <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
      <OpsInput
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-9 pl-9"
      />
    </div>
  );
}

export const MENU_BUTTON =
  "inline-flex h-9 items-center gap-1.5 rounded-md border border-border bg-card px-3 text-sm transition-colors hover:bg-muted";

/** A filter as a compact menu button: "Status: Active ▾". Highlighted when
 *  it isn't on its default (the first option unless given). */
export function FilterMenu({
  label,
  value,
  onChange,
  options,
  defaultValue = options[0]?.value,
  className,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Option[];
  defaultValue?: string;
  className?: string;
}) {
  const changed = value !== defaultValue;
  const current = options.find((o) => o.value === value)?.label ?? "Any";
  return (
    <AppDropdown>
      <AppDropdownTrigger asChild>
        <button type="button" className={cn(MENU_BUTTON, changed && "border-foreground/30 bg-muted", className)} title={current}>
          <span className="shrink-0 text-muted-foreground">{label}:</span>
          <span className={cn("min-w-0 truncate text-left text-foreground", changed && "font-medium")}>{current}</span>
          <ChevronDown className="size-3.5 shrink-0 text-muted-foreground" />
        </button>
      </AppDropdownTrigger>
      <AppDropdownContent align="start" className="max-h-80 w-52 overflow-y-auto">
        <AppDropdownRadioGroup value={value} onValueChange={onChange}>
          {options.map((o) => (
            <AppDropdownRadioItem key={o.value} value={o.value}>
              {o.label}
            </AppDropdownRadioItem>
          ))}
        </AppDropdownRadioGroup>
      </AppDropdownContent>
    </AppDropdown>
  );
}

/** "Sort: Newest ▾". */
export function SortMenu({ value, onChange, options, className }: { value: string; onChange: (value: string) => void; options: Option[]; className?: string }) {
  const current = options.find((o) => o.value === value)?.label ?? "Custom";
  return (
    <AppDropdown>
      <AppDropdownTrigger asChild>
        <button type="button" className={cn(MENU_BUTTON, className)} title={current}>
          <ArrowUpDown className="size-3.5 shrink-0 text-muted-foreground" />
          <span className="shrink-0 text-muted-foreground">Sort:</span>
          <span className="min-w-0 truncate text-left font-medium text-foreground">{current}</span>
        </button>
      </AppDropdownTrigger>
      <AppDropdownContent align="end" className="w-48">
        <AppDropdownRadioGroup value={value} onValueChange={onChange}>
          {options.map((o) => (
            <AppDropdownRadioItem key={o.value} value={o.value}>
              {o.label}
            </AppDropdownRadioItem>
          ))}
        </AppDropdownRadioGroup>
      </AppDropdownContent>
    </AppDropdown>
  );
}

/** Search, filters and (on the right) sort, in one wrapping row. */
export function Toolbar({ children, end }: { children: ReactNode; end?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {children}
      {end ? <div className="ml-auto flex items-center gap-2">{end}</div> : null}
    </div>
  );
}

export type RowAction = {
  label: string;
  onSelect: () => void;
  destructive?: boolean;
  hidden?: boolean;
  /** Draw a divider above this item. */
  separated?: boolean;
};

/** A row's actions behind one "⋯" button. Clicks don't open the row. */
export function RowMenu({ actions, label = "Actions" }: { actions: RowAction[]; label?: string }) {
  const shown = actions.filter((a) => !a.hidden);
  if (shown.length === 0) return null;
  return (
    <div className="flex justify-end" onClick={(e) => e.stopPropagation()}>
      <AppDropdown>
        <AppDropdownTrigger asChild>
          <button
            type="button"
            aria-label={label}
            className="inline-flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <MoreHorizontal className="size-4" />
          </button>
        </AppDropdownTrigger>
        <AppDropdownContent align="end" className="w-52">
          {shown.map((a, i) => (
            <span key={a.label}>
              {a.separated && i > 0 ? <AppDropdownSeparator /> : null}
              <AppDropdownItem
                onSelect={a.onSelect}
                className={a.destructive ? "text-destructive focus:text-destructive" : undefined}
              >
                {a.label}
              </AppDropdownItem>
            </span>
          ))}
        </AppDropdownContent>
      </AppDropdown>
    </div>
  );
}

const DOT_TONE = {
  good: "bg-emerald-500",
  warn: "bg-amber-500",
  bad: "bg-red-500",
  muted: "bg-muted-foreground/50",
  info: "bg-sky-500",
} as const;

export type DotTone = keyof typeof DOT_TONE;

/** "● Active" — a status as a coloured dot and a word. */
export function StatusDot({ tone, children, className }: { tone: DotTone; children: ReactNode; className?: string }) {
  return (
    <span data-slot="ops-status" data-tone={tone} className={cn("inline-flex items-center gap-1.5 whitespace-nowrap text-sm text-foreground", className)}>
      <span className={cn("size-2 shrink-0 rounded-full", DOT_TONE[tone])} />
      {children}
    </span>
  );
}

/** Tone for the status words used across the club's records. */
export function toneFor(status?: string | null): DotTone {
  const s = (status ?? "").toLowerCase();
  if (["active", "paid", "success", "confirmed", "approved", "published", "completed", "resolved", "open", "checked_in"].includes(s))
    return "good";
  if (["pending", "new", "processing", "scheduled", "in_progress", "pending_approval", "draft", "waitlisted", "open_registration"].includes(s))
    return "warn";
  if (["failed", "cancelled", "rejected", "expired", "unpaid", "refunded", "inactive"].includes(s)) return "bad";
  return "muted";
}

/** "in_progress" -> "In progress". */
export function humanize(value?: string | null): string {
  if (!value) return "—";
  const text = value.replace(/[_-]+/g, " ").trim().toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Tabs that are pages (merged sections share one title and switch by URL).
 *  A tab shows only if the user may open its page. */
export function RouteTabs({ tabs, label }: { tabs: ReadonlyArray<{ label: string; href: string }>; label: string }) {
  const pathname = usePathname() ?? "";
  const { data: access } = useMyAccess(true);
  const shown = tabs.filter((t) => canAccessRoute(access, t.href));
  if (shown.length < 2) return null;
  const matching = shown.filter((t) => pathname === t.href || pathname.startsWith(`${t.href}/`));
  // The most specific tab wins (/broadcast/email over /broadcast).
  const current = matching.reduce<string | null>((best, t) => (best === null || t.href.length > best.length ? t.href : best), null);
  return (
    <nav data-slot="ops-route-tabs" className="-mx-1 flex gap-1 overflow-x-auto border-b border-border" aria-label={label}>
      {shown.map((t) => {
        const active = t.href === current;
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "-mb-px whitespace-nowrap border-b-2 px-3 pb-2.5 pt-1 text-sm transition-colors",
              active ? "border-foreground font-medium text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
