"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, ChevronDown, Loader2, RotateCcw, X } from "lucide-react";

import { apiClient } from "@/api/client";
import { Button } from "@/components/ui/button";
import { AppSheet } from "@/components/ui/app-dialog";
import { Switch } from "@/components/ui/switch";
import { useAccounts } from "@/hooks/api/use-accounts";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";

/** One flag as edited here (rollout and variants as typed). The server
 *  buckets each phone 0-99 per flag: rollout 20 = a stable 20% of phones,
 *  split evenly between the variants when there are any (an A/B test).
 *  Account types narrow it to those players (signed-out phones excluded);
 *  named players always get it, whatever the rollout. */
export type FeatureFlagForm = {
  key: string;
  description: string;
  enabled: boolean;
  rollout: string;
  /** Comma-separated variant keys, e.g. "control, compact". */
  variants: string;
  platforms: string[];
  minAppVersion: string;
  accountTypes: string[];
  accounts: { id: string; label: string }[];
};

const ACCOUNT_TYPES = [
  { value: "golfer", label: "Golfers" },
  { value: "guest", label: "Guests" },
  { value: "staff", label: "Staff" },
  { value: "starter", label: "Starters" },
  { value: "marshal", label: "Marshals" },
  { value: "admin", label: "Admins" },
];

const KEY_PATTERN = /^[a-z][a-z0-9_]{1,49}$/;
const PLATFORMS = [
  { value: "ios", label: "iOS" },
  { value: "android", label: "Android" },
];
const INPUT =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export function parseFeatureFlags(value: unknown): FeatureFlagForm[] {
  const flags = (value as { flags?: unknown } | null)?.flags;
  if (!Array.isArray(flags)) return [];
  return flags.map((raw) => {
    const f = (raw ?? {}) as Record<string, unknown>;
    const list = (v: unknown) => (Array.isArray(v) ? v.map(String) : []);
    return {
      key: String(f.key ?? ""),
      description: String(f.description ?? ""),
      enabled: f.enabled === true,
      rollout: String(f.rollout ?? 100),
      variants: list(f.variants).join(", "),
      platforms: list(f.platforms),
      minAppVersion: String(f.min_app_version ?? ""),
      accountTypes: list(f.account_types),
      accounts: Array.isArray(f.accounts)
        ? f.accounts.map((a: { id?: unknown; label?: unknown }) => ({ id: String(a?.id ?? ""), label: String(a?.label ?? "") })).filter((a) => a.id)
        : [],
    };
  });
}

function variantList(value: string): string[] {
  return value.split(",").map((v) => v.trim()).filter(Boolean);
}

export function featureFlagsPayload(flags: FeatureFlagForm[]) {
  return {
    flags: flags.map((f) => ({
      key: f.key.trim(),
      description: f.description.trim(),
      enabled: f.enabled,
      rollout: Number(f.rollout),
      variants: variantList(f.variants),
      platforms: f.platforms,
      min_app_version: f.minAppVersion.trim(),
      account_types: f.accountTypes,
      accounts: f.accounts,
    })),
  };
}

/** Errors keyed "featureFlags.<index>.<field>". */
export function validateFeatureFlags(flags: FeatureFlagForm[]): Record<string, string> {
  const errors: Record<string, string> = {};
  const seen = new Set<string>();
  flags.forEach((f, i) => {
    const key = f.key.trim();
    if (!KEY_PATTERN.test(key)) errors[`featureFlags.${i}.key`] = "Choose a feature.";
    else if (seen.has(key)) errors[`featureFlags.${i}.key`] = "This feature already has a flag.";
    seen.add(key);
    const rollout = Number(f.rollout);
    if (f.rollout.trim() === "" || !Number.isInteger(rollout) || rollout < 0 || rollout > 100) {
      errors[`featureFlags.${i}.rollout`] = "A whole number from 0 to 100.";
    }
    const variants = variantList(f.variants);
    if (variants.length && (variants.length < 2 || variants.length > 5 || new Set(variants).size !== variants.length || !variants.every((v) => KEY_PATTERN.test(v)))) {
      errors[`featureFlags.${i}.variants`] = "2 to 5 different keys, e.g. control, compact.";
    }
    if (f.minAppVersion.trim() && !/^\d+(\.\d+){0,2}$/.test(f.minAppVersion.trim())) {
      errors[`featureFlags.${i}.minAppVersion`] = "A version like 1.2.0.";
    }
  });
  return errors;
}

function Labeled({ label, error, children, className }: { label: string; error?: string; children: React.ReactNode; className?: string }) {
  return (
    <label className={cn("flex min-w-0 flex-col gap-1", className)}>
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      {children}
      {error ? <span className="text-xs text-red-600">{error}</span> : null}
    </label>
  );
}

const blankFlag = (key: string, enabled: boolean): FeatureFlagForm => ({
  key,
  description: "",
  enabled,
  rollout: "100",
  variants: "",
  platforms: [],
  minAppVersion: "",
  accountTypes: [],
  accounts: [],
});

/** Sections down the side; each lists every feature in it with an on/off
 *  switch. Rollout, A/B and who-gets-it sit under "More". A feature nobody
 *  has touched follows its default and isn't saved. */
export function FeatureFlagsEditor({
  flags,
  onChange,
  errors,
}: {
  flags: FeatureFlagForm[];
  onChange: (flags: FeatureFlagForm[]) => void;
  errors: Record<string, string>;
}) {
  const { features: catalog, appVersions } = useFeatureCatalog();
  const sections = Array.from(new Set(catalog.map((f) => f.section)));
  const [section, setSection] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const current = section ?? sections[0] ?? null;

  const indexOf = (key: string) => flags.findIndex((f) => f.key === key);
  const change = (key: string, enabledByDefault: boolean, patch: Partial<FeatureFlagForm>) => {
    const i = indexOf(key);
    onChange(i < 0 ? [...flags, { ...blankFlag(key, enabledByDefault), ...patch }] : flags.map((f, j) => (j === i ? { ...f, ...patch } : f)));
  };
  const reset = (key: string) => onChange(flags.filter((f) => f.key !== key));
  const hasError = (key: string) => {
    const i = indexOf(key);
    return i >= 0 && Object.keys(errors).some((k) => k.startsWith(`featureFlags.${i}.`));
  };

  if (!catalog.length) {
    return (
      <p className="flex items-center gap-2 rounded-lg border border-border bg-card p-6 text-sm text-muted-foreground">
        <Loader2 className="size-4 animate-spin" /> Loading features…
      </p>
    );
  }

  return (
    <section className="grid overflow-hidden rounded-lg border border-border bg-card md:grid-cols-[12rem_1fr]">
      <nav aria-label="Feature sections" className="flex gap-1 overflow-x-auto border-b border-border p-2 md:flex-col md:border-b-0 md:border-r">
        {sections.map((name) => {
          const changed = catalog.filter((f) => f.section === name && indexOf(f.key) >= 0).length;
          const invalid = catalog.some((f) => f.section === name && hasError(f.key));
          return (
            <button
              key={name}
              type="button"
              onClick={() => setSection(name)}
              className={cn(
                "flex shrink-0 items-center justify-between gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors",
                name === current ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
              )}
            >
              <span>{name}</span>
              {invalid ? (
                <span className="size-1.5 rounded-full bg-red-500" aria-label="Has errors" />
              ) : changed ? (
                <span className="text-xs text-muted-foreground">{changed}</span>
              ) : null}
            </button>
          );
        })}
      </nav>

      <div className="divide-y divide-border">
        {catalog
          .filter((f) => f.section === current)
          .map((feature) => {
            const i = indexOf(feature.key);
            const flag = i >= 0 ? flags[i] : null;
            const on = flag ? flag.enabled : feature.default;
            const expanded = open === feature.key;
            const e = (field: string) => (i >= 0 ? errors[`featureFlags.${i}.${field}`] : undefined);
            const partial = flag && on && Number(flag.rollout) < 100;
            return (
              <div key={feature.key} className="px-4 py-3">
                <div className="flex items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-foreground">
                      {feature.name}
                      {flag ? <span className="ml-2 text-xs font-normal text-muted-foreground">{partial ? `${flag.rollout}% of phones` : "changed"}</span> : null}
                    </p>
                    <p className="text-xs text-muted-foreground">{feature.description}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setOpen(expanded ? null : feature.key)}
                    className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                    aria-expanded={expanded}
                  >
                    More <ChevronDown className={cn("size-3.5 transition-transform", expanded && "rotate-180")} />
                  </button>
                  <Switch checked={on} onCheckedChange={(v) => change(feature.key, feature.default, { enabled: v })} aria-label={`${feature.name} on`} />
                </div>

                {expanded ? (
                  <div className="mt-3 grid gap-3 rounded-md bg-muted/40 p-3 sm:grid-cols-4">
                    <Labeled label="Rollout %" error={e("rollout")}>
                      <input
                        className={cn(INPUT, e("rollout") && "border-red-500")}
                        inputMode="numeric"
                        value={flag?.rollout ?? "100"}
                        onChange={(ev) => change(feature.key, feature.default, { rollout: ev.target.value })}
                      />
                    </Labeled>
                    <Labeled label="A/B variants" error={e("variants")} className="sm:col-span-2">
                      <input
                        className={cn(INPUT, e("variants") && "border-red-500")}
                        value={flag?.variants ?? ""}
                        placeholder="e.g. control, compact"
                        onChange={(ev) => change(feature.key, feature.default, { variants: ev.target.value })}
                      />
                    </Labeled>
                    <Labeled label="Min app version" error={e("minAppVersion")}>
                      <select
                        className={cn(INPUT, e("minAppVersion") && "border-red-500")}
                        value={flag?.minAppVersion ?? ""}
                        onChange={(ev) => change(feature.key, feature.default, { minAppVersion: ev.target.value })}
                      >
                        <option value="">Any</option>
                        {[...new Set([...(flag?.minAppVersion ? [flag.minAppVersion] : []), ...appVersions])].map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </Labeled>
                    <CheckGroup
                      label="Phones"
                      options={PLATFORMS}
                      value={flag?.platforms ?? []}
                      onChange={(platforms) => change(feature.key, feature.default, { platforms })}
                    />
                    <CheckGroup
                      label="Only for"
                      options={ACCOUNT_TYPES}
                      value={flag?.accountTypes ?? []}
                      onChange={(accountTypes) => change(feature.key, feature.default, { accountTypes })}
                      className="sm:col-span-3"
                    />
                    <div className="sm:col-span-4">
                      <PlayerPicker value={flag?.accounts ?? []} onChange={(accounts) => change(feature.key, feature.default, { accounts })} />
                    </div>
                    <div className="flex items-center justify-between gap-3 sm:col-span-4">
                      <FlagResultsButton flagKey={feature.key} />
                      {flag ? (
                        <Button size="sm" variant="ghost" onClick={() => reset(feature.key)}>
                          <RotateCcw className="size-3.5" /> Reset to default ({feature.default ? "on" : "off"})
                        </Button>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </div>
            );
          })}
      </div>
    </section>
  );
}

function CheckGroup({
  label,
  options,
  value,
  onChange,
  className,
}: {
  label: string;
  options: { value: string; label: string }[];
  value: string[];
  onChange: (value: string[]) => void;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <span className="text-xs font-medium text-muted-foreground">
        {label} <span className="font-normal">(none = all)</span>
      </span>
      <div className="flex min-h-9 flex-wrap items-center gap-x-4 gap-y-1">
        {options.map((o) => (
          <label key={o.value} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={value.includes(o.value)}
              onChange={(ev) => onChange(ev.target.checked ? [...value, o.value] : value.filter((x) => x !== o.value))}
            />
            {o.label}
          </label>
        ))}
      </div>
    </div>
  );
}

/** Named players who always get the feature (e.g. staff testing on prod),
 *  on any phone they've signed in on. */
function PlayerPicker({
  value,
  onChange,
}: {
  value: { id: string; label: string }[];
  onChange: (value: { id: string; label: string }[]) => void;
}) {
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search.trim()), 250);
    return () => clearTimeout(timer);
  }, [search]);
  const results = useAccounts({ page: 1, pageSize: 5, search: debounced }, { enabled: debounced.length >= 2, staleTime: 30_000 });
  const chosen = new Set(value.map((a) => a.id));
  const anchor = useRef<HTMLDivElement>(null);
  const [rect, setRect] = useState<DOMRect | null>(null);
  // Keep the floating results under the search box as the page scrolls.
  useEffect(() => {
    if (debounced.length < 2) return;
    const place = () => setRect(anchor.current?.getBoundingClientRect() ?? null);
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [debounced]);

  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs font-medium text-muted-foreground">Always on for</span>
      {value.length ? (
        <div className="flex flex-wrap gap-2">
          {value.map((a) => (
            <span key={a.id} className="inline-flex items-center gap-1 rounded-full border border-border bg-muted/50 py-0.5 pl-2.5 pr-1 text-xs">
              {a.label || a.id.slice(0, 8)}
              <button
                type="button"
                aria-label={`Remove ${a.label}`}
                className="rounded-full p-0.5 hover:bg-muted"
                onClick={() => onChange(value.filter((x) => x.id !== a.id))}
              >
                <X className="size-3" />
              </button>
            </span>
          ))}
        </div>
      ) : null}
      <div ref={anchor} className="max-w-md">
        <input
          className={INPUT}
          value={search}
          placeholder="Search players"
          onChange={(ev) => setSearch(ev.target.value)}
          onKeyDown={(ev) => {
            if (ev.key === "Escape") setSearch("");
          }}
        />
        {debounced.length >= 2 && rect && typeof document !== "undefined" ? createPortal(
          <div
            style={{ position: "fixed", top: rect.bottom + 4, left: rect.left, width: rect.width }}
            className="z-50 overflow-hidden rounded-md border border-border bg-popover shadow-lg"
          >
          {results.isLoading ? (
            <p className="px-3 py-2 text-sm text-muted-foreground">Searching…</p>
          ) : (results.data?.items ?? []).length === 0 ? (
            <p className="px-3 py-2 text-sm text-muted-foreground">No players found</p>
          ) : (
            (results.data?.items ?? []).map((account) => {
              const name = [account.firstName, account.lastName].filter(Boolean).join(" ") || account.email || "Player";
              const detail = [account.membershipNumber, account.email].filter(Boolean).join(" · ");
              return (
                <button
                  key={account.id}
                  type="button"
                  disabled={chosen.has(String(account.id))}
                  className="flex w-full flex-col items-start px-3 py-2 text-left text-sm hover:bg-muted disabled:opacity-50"
                  onClick={() => {
                    onChange([...value, { id: String(account.id), label: name }]);
                    setSearch("");
                  }}
                >
                  <span className="font-medium">{name}</span>
                  {detail ? <span className="text-xs text-muted-foreground">{detail}</span> : null}
                </button>
              );
            })
          )}
        </div>,
        document.body,
      ) : null}
    </div>
  </div>
);
}

type FlagArm = {
arm: string;
phones: number;
since?: string | null;
rates: Record<Metric, number>;
significant: Partial<Record<Metric, boolean>>;
} & Record<Metric, number>;

type Metric = "signed_in" | "signed_up" | "booked" | "paid";

const METRICS: { key: Metric; label: string }[] = [
{ key: "signed_in", label: "Signed in" },
{ key: "signed_up", label: "New account" },
{ key: "booked", label: "Booked" },
{ key: "paid", label: "Paid" },
];

/** How each group of phones did since it was put in its group. */
function FlagResultsButton({ flagKey }: { flagKey: string }) {
const [open, setOpen] = useState(false);
const results = useQuery({
  queryKey: ["management", "feature-flag-results", flagKey],
  queryFn: async () => {
    const res = await apiClient.get(`/config/flags/${flagKey}/results/`);
    return (res.data?.data ?? res.data) as { baseline: string | null; arms: FlagArm[] };
  },
  enabled: open,
});
const arms = results.data?.arms ?? [];

return (
  <>
    <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
      <BarChart3 className="size-3.5" /> Results
    </Button>
    <AppSheet
      open={open}
      onOpenChange={setOpen}
      size="xl"
      title="Experiment results"
      description="Outcomes by group. A dot marks a statistically significant difference."
    >
        {results.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" /> Loading…
          </p>
        ) : results.error ? (
          <p className="text-sm text-red-600">{getErrorMessage(results.error, "Couldn't load the results")}</p>
        ) : arms.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No data yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">Group</th>
                  <th className="py-2 pr-3 text-right font-medium">Phones</th>
                  {METRICS.map((m) => (
                    <th key={m.key} className="py-2 pr-3 text-right font-medium">{m.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {arms.map((arm) => (
                  <tr key={arm.arm} className="border-b border-border/60 last:border-0">
                    <td className="py-2 pr-3 font-mono text-xs">{arm.arm}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{arm.phones.toLocaleString()}</td>
                    {METRICS.map((m) => (
                      <td key={m.key} className="py-2 pr-3 text-right tabular-nums">
                        {(arm.rates[m.key] * 100).toFixed(1)}%
                        <span className="ml-1 text-xs text-muted-foreground">({arm[m.key]})</span>
                        {arm.significant[m.key] ? <span className="ml-1 text-primary" title="Unlikely to be chance">●</span> : null}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </AppSheet>
    </>
  );
}

type CatalogFeature = { key: string; section: string; name: string; description: string; default: boolean };

/** Every feature the app can switch, and the app versions in use
 *  (GET /config/flags/catalog/). */
function useFeatureCatalog(): { features: CatalogFeature[]; appVersions: string[] } {
  const query = useQuery({
    queryKey: ["management", "feature-catalog"],
    queryFn: async () => {
      const res = await apiClient.get("/config/flags/catalog/");
      const data = (res.data?.data ?? res.data) as { features?: CatalogFeature[]; app_versions?: string[] };
      return { features: data?.features ?? [], appVersions: data?.app_versions ?? [] };
    },
    staleTime: 5 * 60_000,
  });
  return query.data ?? { features: [], appVersions: [] };
}
