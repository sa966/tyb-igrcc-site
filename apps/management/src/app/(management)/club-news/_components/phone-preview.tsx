import { AlertTriangle, CalendarDays, ChevronLeft, Clock, MapPin, Share2, Tag, Trophy, Users } from "lucide-react";

import type { ClubNewsCta, ClubNewsImage, ClubNewsPostType, RichDoc } from "@/api/agents/club-news";
import { cn } from "@/lib/utils";

import { formatLagos, isDocEmpty, POST_TYPE_LABEL } from "./news-utils";
import { RichDocView } from "./rich-doc-view";

export type PreviewData = {
  title: string;
  summary: string | null;
  body_doc: RichDoc | null;
  post_type: ClubNewsPostType;
  image_url: string | null;
  gallery: ClubNewsImage[];
  cta: ClubNewsCta | null;
  is_urgent: boolean;
  is_pinned: boolean;
  tournament_name: string | null;
  valid_until: string | null;
  event_start: string | null;
  event_end: string | null;
  location: string | null;
  capacity: number | null;
  going_count?: number;
  publish_at?: string | null;
};

function ctaLabel(cta: ClubNewsCta | null, postType: ClubNewsPostType): string | null {
  if (cta?.label?.trim()) return cta.label.trim();
  if (cta?.type === "book_tee_time") return "Book a tee time";
  if (cta?.type === "open_tournament" || postType === "tournament") return "Register";
  if (cta?.type === "external_url") return "Learn more";
  return null;
}

/**
 * Approximation of the app's news detail screen, so editors see roughly what
 * golfers will: hero, type header, logistics, body, gallery and the action
 * button. Uses the same RichDoc renderer rules as the app (no raw HTML).
 */
export function PhonePreview({ data }: { data: PreviewData }) {
  const label = ctaLabel(data.cta, data.post_type);
  const start = data.event_start ? new Date(data.event_start) : null;
  const validStart = start && !Number.isNaN(start.getTime());
  const going = data.going_count ?? 0;
  const spotsLeft = data.capacity ? Math.max(0, data.capacity - going) : null;

  return (
    <div className="mx-auto w-[320px] rounded-[2.6rem] border-[10px] border-zinc-900 bg-zinc-900 shadow-xl">
      <div className="relative h-[640px] overflow-hidden rounded-[2rem] bg-[#f6f5f1]">
        <div className="absolute left-1/2 top-2 z-20 h-5 w-24 -translate-x-1/2 rounded-full bg-zinc-900" aria-hidden />
        <div className="h-full overflow-y-auto pb-24 [scrollbar-width:none]">
          <div className="relative">
            {data.image_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={data.image_url} alt="" className="aspect-[4/3] w-full object-cover" />
            ) : (
              <div className="flex aspect-[4/3] w-full items-center justify-center bg-gradient-to-br from-primary/20 to-primary/5 text-xs text-muted-foreground">
                No cover image
              </div>
            )}
            <div className="absolute inset-x-0 top-8 flex justify-between px-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/90 shadow">
                <ChevronLeft className="h-4 w-4" />
              </span>
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/90 shadow">
                <Share2 className="h-3.5 w-3.5" />
              </span>
            </div>
          </div>

          <div className="-mt-5 space-y-3 rounded-t-3xl bg-[#f6f5f1] px-4 pt-5">
            {data.is_urgent ? (
              <div className="flex items-center gap-2 rounded-xl bg-red-600 px-3 py-2 text-xs font-semibold text-white">
                <AlertTriangle className="h-3.5 w-3.5" /> Urgent club notice
              </div>
            ) : null}
            <p className="text-[10px] font-bold uppercase tracking-wider text-amber-700">
              {data.is_pinned ? "Pinned · " : ""}
              {POST_TYPE_LABEL[data.post_type]}
              {data.publish_at ? ` · ${formatLagos(data.publish_at, { day: "numeric", month: "short" })}` : ""}
            </p>
            <h2 className="text-[22px] font-extrabold leading-tight text-zinc-900">{data.title.trim() || "Untitled post"}</h2>

            {data.post_type === "event" ? (
              <div className="flex gap-3 rounded-2xl bg-white p-3 shadow-sm">
                <div className="flex w-12 shrink-0 flex-col items-center justify-center rounded-xl bg-primary/10 py-1.5 text-primary">
                  <span className="text-[10px] font-bold uppercase">
                    {validStart ? formatLagos(data.event_start, { month: "short" }) : "—"}
                  </span>
                  <span className="text-xl font-extrabold leading-none">
                    {validStart ? formatLagos(data.event_start, { day: "numeric" }) : "?"}
                  </span>
                </div>
                <div className="min-w-0 space-y-1 text-xs text-zinc-700">
                  <p className="flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5 shrink-0" />
                    {validStart ? formatLagos(data.event_start, { weekday: "short", hour: "2-digit", minute: "2-digit" }) : "Pick a start time"}
                    {data.event_end ? ` – ${formatLagos(data.event_end, { hour: "2-digit", minute: "2-digit" })}` : ""}
                  </p>
                  {data.location ? (
                    <p className="flex items-center gap-1.5">
                      <MapPin className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{data.location}</span>
                    </p>
                  ) : null}
                  <p className="flex items-center gap-1.5 font-semibold text-zinc-900">
                    <Users className="h-3.5 w-3.5 shrink-0" /> Going · {going}
                    {spotsLeft !== null ? <span className="font-normal text-zinc-500">· {spotsLeft} spots left</span> : null}
                  </p>
                </div>
              </div>
            ) : null}

            {data.post_type === "offer" && data.valid_until ? (
              <p className="flex items-center gap-1.5 rounded-xl bg-amber-100 px-3 py-2 text-xs font-semibold text-amber-900">
                <Tag className="h-3.5 w-3.5" /> Valid until {formatLagos(data.valid_until, { day: "numeric", month: "short", year: "numeric" })}
              </p>
            ) : null}

            {data.post_type === "tournament" ? (
              <p className="flex items-center gap-1.5 rounded-xl bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
                <Trophy className="h-3.5 w-3.5" /> {data.tournament_name || "Choose a tournament"}
              </p>
            ) : null}

            {data.post_type === "course_update" && !data.is_urgent ? (
              <p className="flex items-center gap-1.5 rounded-xl bg-orange-50 px-3 py-2 text-xs font-semibold text-orange-800">
                <CalendarDays className="h-3.5 w-3.5" /> Course update
              </p>
            ) : null}

            {data.summary?.trim() ? <p className="text-sm font-semibold leading-snug text-zinc-800">{data.summary}</p> : null}

            {!isDocEmpty(data.body_doc) ? (
              <RichDocView doc={data.body_doc} className="space-y-2.5 text-[13px] text-zinc-800" />
            ) : (
              <p className="text-xs italic text-zinc-400">The article body appears here.</p>
            )}

            {data.gallery.length ? (
              <div className="-mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none]">
                {data.gallery.map((img, i) => (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img key={`${img.url}-${i}`} src={img.thumb_url || img.url} alt="" className="h-24 w-32 shrink-0 snap-start rounded-xl object-cover" />
                ))}
              </div>
            ) : null}
          </div>
        </div>

        {label || data.post_type === "event" ? (
          <div className="absolute inset-x-0 bottom-0 space-y-2 bg-gradient-to-t from-[#f6f5f1] via-[#f6f5f1] to-transparent px-4 pb-6 pt-6">
            {data.post_type === "event" ? (
              <div className="rounded-full bg-primary py-3 text-center text-sm font-bold text-primary-foreground">I&apos;m going</div>
            ) : null}
            {label ? (
              <div
                className={cn(
                  "rounded-full py-3 text-center text-sm font-bold",
                  data.post_type === "event" ? "border border-zinc-300 bg-white text-zinc-900" : "bg-primary text-primary-foreground",
                )}
              >
                {label}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
