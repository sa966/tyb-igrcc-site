"use client";

import { PageTitle } from "@/components/ops/page-kit";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { SelectionBar, useListSelection } from "@/components/ops/list-selection";
import { Checkbox } from "@/components/ui/checkbox";
import { useState } from "react";
import { ArrowDown, ArrowUp, BellRing, Eye, Plus, Save, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import {
  NOTIFICATION_CATEGORIES,
  TEMPLATE_TONES,
  type NotificationTemplate,
  type RenderedVariant,
  type TemplateVariant,
} from "@/api/agents/notification-center";
import {
  useNotificationTemplates,
  usePreviewNotificationTemplate,
  useSaveNotificationTemplate,
} from "@/hooks/api/use-notification-center";
import { useCanManage } from "@/hooks/use-access";

const PLACEHOLDER_HINTS: Record<string, string[]> = {
  booking_nudge: ["{{first_name}}", "{{day}}", "{{date}}"],
  booking_reminder: ["{{first_name}}", "{{for_date}}", "{{day}}", "{{date}}", "{{note}}"],
  club_news: ["{{title}}", "{{summary}}", "{{first_name}}"],
};

const categoryLabel = (key: string) =>
  NOTIFICATION_CATEGORIES.find((c) => c.key === key)?.label ?? key;

const inputClass =
  "w-full rounded-md border border-primary/20 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/**
 * Admin editor for notification copy. Each template has several variants in
 * different tones; the server picks one per golfer per day (rotating, so the
 * daily booking nudge never reads the same two days running) and fills the
 * {{placeholders}}. A template with no saved row uses the built-in defaults.
 */
export const TemplatesClient = () => {
  const templatesQuery = useNotificationTemplates();
  const templates = templatesQuery.data ?? [];
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const canManage = useCanManage();
  const save = useSaveNotificationTemplate();
  const selection = useListSelection(templates, (t) => t.key, () => canManage);
  const setActive = (t: (typeof templates)[number], isActive: boolean) =>
    save.mutateAsync({
      key: t.key,
      payload: { name: t.name, category: t.category, variants: t.variants, channels: t.channels, is_active: isActive },
    });
  const selected = templates.find((t) => t.key === selectedKey) ?? templates[0] ?? null;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Notification templates" />

      {templatesQuery.isLoading ? (
        <p className="text-sm text-muted-foreground">Loading templates…</p>
      ) : templatesQuery.isError ? (
        <p className="text-sm text-red-600">
          {getErrorMessage(templatesQuery.error, "Couldn't load templates")}
        </p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <nav className="flex flex-col gap-1 rounded-lg border border-border bg-card p-2" aria-label="Templates">
            {canManage ? (
              <SelectionBar
                count={selection.selected.length}
                total={templates.length}
                allSelected={selection.allSelected}
                onToggleAll={selection.toggleAll}
                onClear={selection.clear}
              >
                <BulkActionButton
                  rows={selection.selected}
                  label="Turn on"
                  done="turned on"
                  rowLabel={(t) => t.name}
                  run={(t) => setActive(t, true)}
                  onDone={selection.clear}
                />
                <BulkActionButton
                  rows={selection.selected}
                  label="Turn off"
                  done="turned off"
                  rowLabel={(t) => t.name}
                  run={(t) => setActive(t, false)}
                  onDone={selection.clear}
                />
              </SelectionBar>
            ) : null}
            {templates.map((t) => (
              <div key={t.key} className="flex items-start gap-2">
              {canManage ? (
                <Checkbox
                  aria-label={`Select ${t.name}`}
                  checked={selection.isSelected(t)}
                  onCheckedChange={(on) => selection.toggle(t, on === true)}
                  className="mt-3"
                />
              ) : null}
              <button
                type="button"
                onClick={() => setSelectedKey(t.key)}
                className={cn(
                  "flex flex-1 flex-col items-start gap-0.5 rounded-md px-3 py-2 text-left transition-colors",
                  selected?.key === t.key ? "bg-primary/10 text-foreground" : "hover:bg-muted",
                )}
              >
                <span className="flex w-full items-center justify-between gap-2 text-sm font-medium">
                  {t.name}
                  {!t.is_active && (
                    <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                      Off
                    </span>
                  )}
                </span>
                <span className="text-xs text-muted-foreground">
                  {categoryLabel(t.category)} · {t.variants.length} variant
                  {t.variants.length === 1 ? "" : "s"}
                  {t.is_default ? " · default copy" : ""}
                </span>
              </button>
              </div>
            ))}
          </nav>

          {selected ? <TemplateEditor key={`${selected.key}-${selected.updated_at ?? "default"}`} template={selected} /> : null}
        </div>
      )}
    </div>
  );
};

function TemplateEditor({ template }: { template: NotificationTemplate }) {
  const canManage = useCanManage();
  const [name, setName] = useState(template.name);
  const [isActive, setIsActive] = useState(template.is_active);
  const [channels, setChannels] = useState(template.channels);
  const [variants, setVariants] = useState<TemplateVariant[]>(template.variants);
  const [previews, setPreviews] = useState<RenderedVariant[] | null>(null);
  const save = useSaveNotificationTemplate();
  const preview = usePreviewNotificationTemplate();

  const updateVariant = (index: number, patch: Partial<TemplateVariant>) => {
    setVariants((prev) => prev.map((v, i) => (i === index ? { ...v, ...patch } : v)));
    setPreviews(null);
  };
  const move = (index: number, delta: number) => {
    setVariants((prev) => {
      const next = [...prev];
      const target = index + delta;
      if (target < 0 || target >= next.length) return prev;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
    setPreviews(null);
  };
  const invalid = variants.length === 0 || variants.some((v) => !v.title.trim() || !v.body.trim());

  const handleSave = async () => {
    try {
      await save.mutateAsync({
        key: template.key,
        payload: { name: name.trim() || template.name, category: template.category, variants, channels, is_active: isActive },
      });
      toast.success("Template saved");
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't save the template"));
    }
  };

  const handlePreview = async () => {
    try {
      setPreviews(await preview.mutateAsync({ key: template.key, variants }));
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't render a preview"));
    }
  };

  return (
    <section className="flex flex-col gap-5 rounded-lg border border-border bg-card p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <label className="flex flex-col gap-1">
            <span className="text-xs font-semibold text-foreground">Name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
          </label>
          <p className="text-xs text-muted-foreground">
            Key <span className="font-mono">{template.key}</span> · {categoryLabel(template.category)}
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm text-foreground">
          <Switch checked={isActive} onCheckedChange={setIsActive} />
          {isActive ? "Sending" : "Switched off"}
        </label>
      </div>

      <div className="flex flex-wrap gap-4 rounded-md border border-border p-3 text-sm">
        <span className="font-semibold text-foreground">Channels</span>
        {(["push", "in_app", "email"] as const)
          .filter((channel) => channel !== "email" || !template.key.startsWith("booking_nudge"))
          .map((channel) => (
          <label key={channel} className="flex items-center gap-2 text-foreground">
            <Switch
              checked={channels[channel]}
              onCheckedChange={(checked) => setChannels((prev) => ({ ...prev, [channel]: checked }))}
            />
            {channel === "in_app" ? "In-app" : channel === "push" ? "Push" : "Email"}
          </label>
        ))}
      </div>

      {PLACEHOLDER_HINTS[template.key] ? (
        <p className="text-xs text-muted-foreground">
          Placeholders:{" "}
          {PLACEHOLDER_HINTS[template.key].map((p) => (
            <code key={p} className="mr-1.5 rounded bg-muted px-1 py-0.5 font-mono text-[11px] text-foreground">
              {p}
            </code>
          ))}
        </p>
      ) : null}

      <ol className="flex flex-col gap-3">
        {variants.map((variant, index) => (
          <li key={index} className="flex flex-col gap-3 rounded-md border border-border p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-muted-foreground">Variant {index + 1}</span>
                <select
                  value={variant.tone}
                  onChange={(e) => updateVariant(index, { tone: e.target.value })}
                  className="rounded-md border border-primary/20 bg-card px-2 py-1 text-xs capitalize text-foreground"
                  aria-label={`Variant ${index + 1} tone`}
                >
                  {Array.from(new Set([...TEMPLATE_TONES, variant.tone])).map((tone) => (
                    <option key={tone} value={tone}>
                      {tone}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-center gap-1">
                <Button type="button" variant="ghost" size="icon-sm" aria-label="Move up" disabled={index === 0} onClick={() => move(index, -1)}>
                  <ArrowUp />
                </Button>
                <Button type="button" variant="ghost" size="icon-sm" aria-label="Move down" disabled={index === variants.length - 1} onClick={() => move(index, 1)}>
                  <ArrowDown />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Remove variant"
                  disabled={variants.length === 1}
                  onClick={() => {
                    setVariants((prev) => prev.filter((_, i) => i !== index));
                    setPreviews(null);
                  }}
                >
                  <Trash2 />
                </Button>
              </div>
            </div>
            <input
              value={variant.title}
              onChange={(e) => updateVariant(index, { title: e.target.value })}
              placeholder="Title"
              maxLength={255}
              className={inputClass}
            />
            <textarea
              value={variant.body}
              onChange={(e) => updateVariant(index, { body: e.target.value })}
              placeholder="Message"
              rows={2}
              maxLength={1000}
              className={inputClass}
            />
            {previews?.[index] ? (
              <div className="flex items-start gap-3 rounded-md bg-muted/50 p-3">
                <BellRing className="mt-0.5 h-4 w-4 text-primary" aria-hidden />
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-foreground">{previews[index].title}</p>
                  <p className="text-sm text-muted-foreground">{previews[index].body}</p>
                </div>
              </div>
            ) : null}
          </li>
        ))}
      </ol>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setVariants((prev) => [...prev, { tone: "friendly", title: "", body: "" }]);
            setPreviews(null);
          }}
        >
          <Plus /> Add variant
        </Button>
        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" onClick={handlePreview} disabled={invalid || preview.isPending}>
            <Eye /> {preview.isPending ? "Rendering…" : "Preview"}
          </Button>
          {canManage ? (
            <Button type="button" onClick={handleSave} disabled={invalid || save.isPending}>
              <Save /> {save.isPending ? "Saving…" : "Save template"}
            </Button>
          ) : null}
        </div>
      </div>
    </section>
  );
}
