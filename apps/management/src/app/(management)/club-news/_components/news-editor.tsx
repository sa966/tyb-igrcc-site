"use client";

import { DetailHeader } from "@/components/ops/detail-header";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowLeft, Newspaper, Save } from "lucide-react";
import { toast } from "sonner";

import {
  CTA_TYPES,
  POST_TYPES,
  type ClubNews,
  type ClubNewsCtaType,
  type ClubNewsImage,
  type ClubNewsInput,
  type ClubNewsPostType,
  type RichDoc,
} from "@/api/agents/club-news";
import { Button } from "@/components/ui/button";
import { FormField, SelectField, TextareaField } from "@/components/ui/form-fields";
import { Switch } from "@/components/ui/switch";
import { useClubNewsItem, useSaveClubNews } from "@/hooks/api/use-club-news";
import { useTournaments } from "@/hooks/api/use-tournaments";
import { useMe } from "@/hooks/use-me";
import { getErrorMessage } from "@/lib/errors";
import { isAdminRole } from "@/lib/roles";
import { cn } from "@/lib/utils";

import { CoverUploader, GalleryUploader } from "./image-uploader";
import { useNewsActions } from "./news-actions";
import {
  displayStatusOf,
  formatLagos,
  isDocEmpty,
  isHttpUrl,
  isoToLagosInput,
  lagosInputToIso,
  POST_TYPE_CLASS,
  POST_TYPE_LABEL,
  STATUS_CLASS,
  STATUS_LABEL,
} from "./news-utils";
import { PhonePreview } from "./phone-preview";
import { RichTextEditor } from "./rich-text-editor";
import { useCanManage } from "@/hooks/use-access";

type CtaChoice = ClubNewsCtaType | "none";

/** Editor state: datetimes are Lagos wall-clock "YYYY-MM-DDTHH:mm" strings. */
type FormState = {
  title: string;
  summary: string;
  post_type: ClubNewsPostType;
  body_doc: RichDoc | null;
  image_url: string | null;
  image_thumb_url: string | null;
  gallery: ClubNewsImage[];
  cta_type: CtaChoice;
  cta_label: string;
  cta_url: string;
  tournament_id: string;
  valid_until: string;
  is_urgent: boolean;
  is_pinned: boolean;
  expires_at: string;
  event_start: string;
  event_end: string;
  location: string;
  capacity: string;
  show_attendees: boolean;
};

const EMPTY: FormState = {
  title: "",
  summary: "",
  post_type: "announcement",
  body_doc: null,
  image_url: null,
  image_thumb_url: null,
  gallery: [],
  cta_type: "none",
  cta_label: "",
  cta_url: "",
  tournament_id: "",
  valid_until: "",
  is_urgent: false,
  is_pinned: false,
  expires_at: "",
  event_start: "",
  event_end: "",
  location: "",
  capacity: "",
  show_attendees: true,
};

function fromNews(item: ClubNews): FormState {
  return {
    title: item.title ?? "",
    summary: item.summary ?? "",
    post_type: item.post_type ?? "announcement",
    body_doc: item.body_doc ?? null,
    image_url: item.image_url ?? null,
    image_thumb_url: item.image_thumb_url ?? null,
    gallery: item.gallery ?? [],
    cta_type: item.cta?.type ?? "none",
    cta_label: item.cta?.label ?? "",
    cta_url: item.cta?.url ?? "",
    tournament_id: item.tournament_id ?? item.cta?.tournament_id ?? "",
    valid_until: isoToLagosInput(item.valid_until),
    is_urgent: Boolean(item.is_urgent),
    is_pinned: Boolean(item.is_pinned),
    expires_at: isoToLagosInput(item.expires_at),
    event_start: isoToLagosInput(item.event_start),
    event_end: isoToLagosInput(item.event_end),
    location: item.location ?? "",
    capacity: item.capacity ? String(item.capacity) : "",
    show_attendees: item.show_attendees ?? true,
  };
}

const CTA_DEFAULT_LABEL: Record<ClubNewsCtaType, string> = {
  book_tee_time: "Book a tee time",
  open_tournament: "Register",
  external_url: "Learn more",
};

function toPayload(f: FormState, isAdmin: boolean): ClubNewsInput {
  const type = f.post_type;
  const cta =
    f.cta_type === "none"
      ? null
      : {
          type: f.cta_type,
          label: f.cta_label.trim() || CTA_DEFAULT_LABEL[f.cta_type],
          url: f.cta_type === "external_url" ? f.cta_url.trim() : null,
          tournament_id: f.cta_type === "open_tournament" ? f.tournament_id || null : null,
        };
  const capacity = Number.parseInt(f.capacity, 10);
  const payload: ClubNewsInput = {
    title: f.title.trim(),
    summary: f.summary.trim() || null,
    body_doc: isDocEmpty(f.body_doc) ? null : f.body_doc,
    post_type: type,
    image_url: f.image_url,
    image_thumb_url: f.image_thumb_url,
    gallery: f.gallery,
    cta,
    tournament_id: type === "tournament" || f.cta_type === "open_tournament" ? f.tournament_id || null : null,
    valid_until: type === "offer" ? lagosInputToIso(f.valid_until) : null,
    is_pinned: f.is_pinned,
    expires_at: lagosInputToIso(f.expires_at),
    event_start: type === "event" ? lagosInputToIso(f.event_start) : null,
    event_end: type === "event" ? lagosInputToIso(f.event_end) : null,
    location: type === "event" ? f.location.trim() || null : null,
    capacity: type === "event" && capacity > 0 ? capacity : null,
    show_attendees: f.show_attendees,
  };
  // The API only accepts the urgent flag from admins.
  if (isAdmin) payload.is_urgent = f.is_urgent;
  return payload;
}

function validate(f: FormState): string | null {
  if (!f.title.trim()) return "Add a title";
  if (f.title.trim().length > 200) return "Title is too long (200 characters max)";
  if (f.summary.length > 500) return "Summary is too long (500 characters max)";
  if (f.post_type === "tournament" && !f.tournament_id) return "Pick the tournament this post is about";
  if (f.post_type === "event") {
    if (!lagosInputToIso(f.event_start)) return "Set when the event starts";
    if (f.event_end && Date.parse(lagosInputToIso(f.event_end) ?? "") <= Date.parse(lagosInputToIso(f.event_start) ?? ""))
      return "The event must end after it starts";
    if (f.capacity && !(Number.parseInt(f.capacity, 10) > 0)) return "Capacity must be a whole number above 0";
  }
  if (f.cta_type === "external_url" && !isHttpUrl(f.cta_url)) return "The button link must start with http:// or https://";
  if (f.cta_type === "open_tournament" && !f.tournament_id) return "Pick a tournament for the button";
  if (f.cta_label.length > 40) return "Button label is too long (40 characters max)";
  return null;
}

function Section({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-4 rounded-lg border border-border bg-card p-5">
      <div>
        <h2 className="text-sm font-semibold text-foreground">{title}</h2>
        {description ? <p className="mt-0.5 text-xs text-muted-foreground">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}

function DateTimeField({
  label,
  value,
  onChange,
  helperText,
  required,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  helperText?: string;
  required?: boolean;
}) {
  return (
    <label className="flex flex-col gap-2 text-xs font-semibold text-foreground">
      <span>
        {label}
        {required ? <span className="ml-1 text-red-500">*</span> : null}
      </span>
      <div className="flex items-center gap-2">
        <input
          type="datetime-local"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="h-10 flex-1 rounded-xl border border-primary/15 bg-card px-3 text-sm font-normal text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
        {value ? (
          <button type="button" onClick={() => onChange("")} className="text-xs font-normal text-muted-foreground hover:text-foreground">
            Clear
          </button>
        ) : null}
      </div>
      <span className="text-[11px] font-normal text-muted-foreground">{helperText ?? "Lagos time (WAT)"}</span>
    </label>
  );
}

function EditorForm({ item, isAdmin }: { item: ClubNews | null; isAdmin: boolean }) {
  const canManage = useCanManage("club_news");
  const router = useRouter();
  const save = useSaveClubNews();
  const tournamentsQuery = useTournaments({ pageSize: 100 });
  const initial = useMemo(() => (item ? fromNews(item) : EMPTY), [item]);
  const [form, setForm] = useState<FormState>(initial);
  const { actionsFor, dialogs } = useNewsActions({ isAdmin, onDeleted: () => router.push("/club-news") });

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((prev) => ({ ...prev, [key]: value }));

  const savedSnapshot = useMemo(() => JSON.stringify(toPayload(initial, isAdmin)), [initial, isAdmin]);
  const dirty = JSON.stringify(toPayload(form, isAdmin)) !== savedSnapshot;

  const tournaments = useMemo(() => tournamentsQuery.data?.items ?? [], [tournamentsQuery.data]);
  const tournamentName =
    tournaments.find((t) => t.id === form.tournament_id)?.name ?? (form.tournament_id === item?.tournament_id ? item?.tournament_name ?? null : null);
  const tournamentOptions = useMemo(() => {
    const options = tournaments.map((t) => ({
      value: t.id,
      label: `${t.name}${t.startDate ? ` · ${formatLagos(t.startDate, { dateStyle: "medium" })}` : ""}`,
    }));
    if (item?.tournament_id && !options.some((o) => o.value === item.tournament_id)) {
      options.unshift({ value: item.tournament_id, label: item.tournament_name ?? "Current tournament" });
    }
    return options;
  }, [tournaments, item]);

  const status = item ? displayStatusOf(item) : "draft";
  const live = status === "published" || status === "expired";
  const eventTimeChanged =
    Boolean(item) &&
    live &&
    form.post_type === "event" &&
    (form.event_start !== initial.event_start || form.event_end !== initial.event_end || form.location.trim() !== initial.location.trim());

  const handleSave = async () => {
    const problem = validate(form);
    if (problem) {
      toast.error(problem);
      return;
    }
    try {
      const saved = await save.mutateAsync({ id: item?.id, payload: toPayload(form, isAdmin) });
      if (!item) {
        toast.success("Draft saved");
        router.replace(`/club-news/${saved.id}`);
      } else if (item.status === "scheduled" && saved.status === "pending_approval") {
        toast.success("Saved — sent back for admin approval");
      } else {
        toast.success(eventTimeChanged ? "Saved — golfers going were told about the change" : "Changes saved");
      }
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't save the post"));
    }
  };

  const actions = item ? actionsFor(item) : [];

  const preview = {
    title: form.title,
    summary: form.summary || null,
    body_doc: form.body_doc,
    post_type: form.post_type,
    image_url: form.image_url,
    gallery: form.gallery,
    cta: form.cta_type === "none" ? null : { type: form.cta_type, label: form.cta_label },
    is_urgent: form.is_urgent,
    is_pinned: form.is_pinned,
    tournament_name: tournamentName,
    valid_until: lagosInputToIso(form.valid_until),
    event_start: lagosInputToIso(form.event_start),
    event_end: lagosInputToIso(form.event_end),
    location: form.location || null,
    capacity: Number.parseInt(form.capacity, 10) > 0 ? Number.parseInt(form.capacity, 10) : null,
    going_count: item?.rsvp?.going_count ?? 0,
    publish_at: item?.published_at ?? item?.publish_at ?? null,
  };

  return (
    <div className="flex flex-col gap-6">
      <DetailHeader
        back={
          <Link href="/club-news" className="inline-flex items-center gap-1.5 hover:text-foreground">
            <ArrowLeft className="size-4" /> Club news
          </Link>
        }
        title={item ? item.title || "Edit post" : "New post"}
        subtitle={item ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase", STATUS_CLASS[status])}>
              {STATUS_LABEL[status]}
            </span>
            {item.event_cancelled_at ? <span className="text-xs font-medium text-destructive">Event cancelled</span> : null}
            <span className="text-xs">
              {status === "scheduled" || status === "pending_approval"
                ? `${status === "scheduled" ? "Publishes" : "Requested for"} ${formatLagos(item.publish_at)}`
                : live ? `Published ${formatLagos(item.published_at)}` : `Updated ${formatLagos(item.updated_at ?? item.created_at)}`}
            </span>
          </div>
        ) : undefined}
        actions={
          <>
          {actions
            .filter((a) => a.key !== "delete")
            .map((a) => (
              <Button
                key={a.key}
                type="button"
                size="sm"
                variant={a.danger ? "outline" : "secondary"}
                disabled={dirty && a.key !== "attendees"}
                title={dirty && a.key !== "attendees" ? "Save your changes first" : undefined}
                onClick={a.run}
                className={cn(a.danger && "text-red-600")}
              >
                {a.icon} {a.label}
              </Button>
            ))}
          {canManage ? (
            <Button type="button" onClick={() => void handleSave()} disabled={save.isPending || (Boolean(item) && !dirty)}>
              <Save /> {save.isPending ? "Saving…" : item ? "Save changes" : "Save draft"}
            </Button>
          ) : null}
          </>
        }
      />

      {item && !isAdmin && status === "scheduled" && dirty ? (
        <p className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
          Saving changes sends this scheduled post back for approval.
        </p>
      ) : null}
      {eventTimeChanged ? (
        <p className="flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
          You changed the event&apos;s time or place. Everyone going is notified when you save.
        </p>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex min-w-0 flex-col gap-6">
          <Section title="Post type">
            <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Post type">
              {POST_TYPES.map((t) => (
                <button
                  key={t.value}
                  type="button"
                  role="radio"
                  aria-checked={form.post_type === t.value}
                  onClick={() => {
                    set("post_type", t.value);
                    if (t.value === "tournament" && form.cta_type === "none") {
                      setForm((prev) => ({ ...prev, post_type: t.value, cta_type: "open_tournament", cta_label: prev.cta_label || "Register" }));
                    }
                  }}
                  className={cn(
                    "rounded-full border px-3 py-1.5 text-xs font-semibold transition",
                    form.post_type === t.value ? POST_TYPE_CLASS[t.value] : "border-border bg-card text-muted-foreground hover:bg-muted",
                    form.post_type === t.value && "ring-2 ring-offset-1 ring-primary/30",
                  )}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </Section>

          <Section title="Story">
            <FormField
              label="Title"
              required
              value={form.title}
              onChange={(e) => set("title", e.target.value)}
              placeholder="Back nine reopens Saturday"
              helperText={`${form.title.length}/200`}
            />
            <TextareaField
              label="Summary"
              rows={2}
              value={form.summary}
              onChange={(e) => set("summary", e.target.value)}
              placeholder="One or two lines — shown on the card and used as the notification text."
              helperText={`${form.summary.length}/500`}
            />
            <div className="flex flex-col gap-2">
              <span className="text-xs font-semibold text-foreground">Article</span>
              <RichTextEditor initialValue={initial.body_doc} onChange={(doc) => set("body_doc", doc)} />
              <span className="text-[11px] text-muted-foreground">
                Headings, bold, italic, lists, quotes and links.
              </span>
            </div>
          </Section>

          {form.post_type === "event" ? (
            <Section title="Event details">
              <div className="grid gap-4 md:grid-cols-2">
                <DateTimeField label="Starts" required value={form.event_start} onChange={(v) => set("event_start", v)} />
                <DateTimeField label="Ends" value={form.event_end} onChange={(v) => set("event_end", v)} />
                <FormField label="Location" value={form.location} onChange={(e) => set("location", e.target.value)} placeholder="Clubhouse terrace" />
                <FormField
                  label="Capacity"
                  type="number"
                  value={form.capacity}
                  onChange={(e) => set("capacity", e.target.value.replace(/[^0-9]/g, ""))}
                  placeholder="Unlimited"
                  helperText={item?.rsvp ? `${item.rsvp.going_count} going so far` : "Leave empty for no limit"}
                />
              </div>
              <label className="flex items-center gap-3 text-sm text-foreground">
                <Switch checked={form.show_attendees} onCheckedChange={(checked) => set("show_attendees", checked)} />
                Show who&apos;s going (first names) to golfers
              </label>
            </Section>
          ) : null}

          {form.post_type === "tournament" || form.cta_type === "open_tournament" ? (
            <Section title="Tournament">
              <SelectField
                label="Tournament"
                value={form.tournament_id}
                onChange={(v) => set("tournament_id", v)}
                options={tournamentOptions}
                placeholder={tournamentsQuery.isLoading ? "Loading tournaments…" : "Choose a tournament"}
                helperText={tournamentsQuery.isError ? getErrorMessage(tournamentsQuery.error, "Couldn't load tournaments") : undefined}
              />
            </Section>
          ) : null}

          {form.post_type === "offer" ? (
            <Section title="Offer">
              <DateTimeField
                label="Valid until"
                value={form.valid_until}
                onChange={(v) => set("valid_until", v)}
                helperText="Shown on the card; the button is hidden after this (Lagos time)."
              />
            </Section>
          ) : null}

          <Section title="Images">
            <div className="flex flex-col gap-2">
              <span className="text-xs font-semibold text-foreground">Cover image</span>
              <CoverUploader
                url={form.image_url}
                onChange={(img) => setForm((prev) => ({ ...prev, image_url: img?.url ?? null, image_thumb_url: img?.thumb_url ?? null }))}
              />
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-xs font-semibold text-foreground">Gallery</span>
              <GalleryUploader images={form.gallery} onChange={(g) => set("gallery", g)} />
            </div>
          </Section>

          <Section title="Action button">
            <div className="grid gap-4 md:grid-cols-2">
              <SelectField
                label="Button"
                value={form.cta_type}
                onChange={(v) => {
                  const next = v as CtaChoice;
                  setForm((prev) => ({
                    ...prev,
                    cta_type: next,
                    cta_label: next === "none" ? "" : prev.cta_label || CTA_DEFAULT_LABEL[next],
                  }));
                }}
                options={[{ value: "none", label: "No button" }, ...CTA_TYPES.map((c) => ({ value: c.value, label: c.label }))]}
                enableSearch={false}
              />
              {form.cta_type !== "none" ? (
                <FormField
                  label="Label"
                  value={form.cta_label}
                  onChange={(e) => set("cta_label", e.target.value.slice(0, 40))}
                  placeholder={CTA_DEFAULT_LABEL[form.cta_type]}
                  helperText={`${form.cta_label.length}/40`}
                />
              ) : null}
              {form.cta_type === "external_url" ? (
                <div className="md:col-span-2">
                  <FormField
                    label="Link"
                    required
                    value={form.cta_url}
                    onChange={(e) => set("cta_url", e.target.value)}
                    placeholder="https://…"
                    helperText="http:// or https:// only. Golfers confirm before leaving the app."
                  />
                </div>
              ) : null}
            </div>
          </Section>

          <Section title="Visibility">
            <label className="flex items-center gap-3 text-sm text-foreground">
              <Switch checked={form.is_pinned} onCheckedChange={(checked) => set("is_pinned", checked)} />
              Pin to the top of the feed
            </label>
            {isAdmin ? (
              <div className={cn("flex flex-col gap-1 rounded-md p-3", form.is_urgent ? "border border-red-200 bg-red-50" : "bg-muted/40")}>
                <label className="flex items-center gap-3 text-sm font-medium text-foreground">
                  <Switch checked={form.is_urgent} onCheckedChange={(checked) => set("is_urgent", checked)} />
                  Urgent notice
                </label>
                <p className="text-xs text-muted-foreground">
                  Shows a banner on the app&apos;s Home screen and pushes to every golfer, even those who turned club
                  news off, ignoring the 4-hour push limit.
                  {form.post_type === "course_update" ? " Use it for closures and safety notices." : ""}
                </p>
              </div>
            ) : form.post_type === "course_update" ? (
              <p className="text-xs text-muted-foreground">Need this sent as urgent (closure, safety)? Ask an admin to flag it.</p>
            ) : null}
            <div className="max-w-sm">
              <DateTimeField
                label="Hide after (optional)"
                value={form.expires_at}
                onChange={(v) => set("expires_at", v)}
                helperText="The post leaves the feed at this time (Lagos time)."
              />
            </div>
          </Section>
        </div>

        <aside className="flex flex-col gap-3 xl:sticky xl:top-4 xl:self-start">
          <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground">
            <Newspaper className="h-3.5 w-3.5" aria-hidden /> Phone preview · {POST_TYPE_LABEL[form.post_type]}
          </div>
          <PhonePreview data={preview} />
        </aside>
      </div>

      {dialogs}
    </div>
  );
}

export function NewsEditor({ newsId }: { newsId?: string }) {
  const { account } = useMe();
  const isAdmin = isAdminRole(account?.accountType);
  const itemQuery = useClubNewsItem(newsId);

  if (newsId && itemQuery.isLoading) return <p className="p-6 text-sm text-muted-foreground">Loading…</p>;
  if (newsId && (itemQuery.isError || !itemQuery.data)) {
    return (
      <div className="flex flex-col gap-3 p-6">
        <p className="text-sm text-red-600">{getErrorMessage(itemQuery.error, "Couldn't load this post")}</p>
        <Link href="/club-news" className="text-sm text-primary underline">
          Back to club news
        </Link>
      </div>
    );
  }
  const item = itemQuery.data ?? null;
  // Re-key on the saved version so the form (and the TipTap document)
  // reloads after a save or a status change.
  return <EditorForm key={item ? `${item.id}:${item.updated_at ?? ""}:${item.status ?? ""}` : "new"} item={item} isAdmin={isAdmin} />;
}
