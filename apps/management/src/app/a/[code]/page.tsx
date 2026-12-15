import type { Metadata } from "next";
import Image from "next/image";
import { notFound } from "next/navigation";

import { GetAppBanner } from "@/components/app-links/get-app-banner";
import { getStoreLinks, smartAppBanner } from "@/lib/app-links";

/**
 * Public achievement verification — what a golfer's shared QR code / link
 * opens. No auth: the unguessable share code is the secret, and the API
 * only exposes the achievement, first name + last initial, and the date.
 */

type PublicAchievement = {
  key: string;
  name: string;
  description?: string | null;
  icon_name?: string | null;
  category?: string | null;
  earned_at?: string | null;
  share_code: string;
  player_name: string;
  club_name?: string | null;
};

type PageProps = { params: Promise<{ code: string }> };

async function fetchAchievement(code: string): Promise<PublicAchievement | null> {
  // Server-side: needs an absolute address (the browser one may be a path).
  const base = process.env.API_INTERNAL_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "";
  if (!base || !/^[A-Za-z0-9]{1,16}$/.test(code)) return null;
  try {
    const res = await fetch(`${base}/public/achievements/${encodeURIComponent(code)}/`, {
      next: { revalidate: 300 },
    });
    if (!res.ok) return null;
    const json = (await res.json()) as { data?: PublicAchievement };
    return json.data ?? null;
  } catch {
    return null;
  }
}

const TIERS: Record<string, { label: string; from: string; to: string; ink: string }> = {
  milestone: { label: "Milestone", from: "#2E8B57", to: "#0D3B20", ink: "#E8F5EC" },
  skill: { label: "Skill", from: "#E0B355", to: "#9A6F16", ink: "#FFF8E6" },
  general: { label: "Achievement", from: "#4B6B5C", to: "#1E3329", ink: "#EEF3F0" },
};

function formatEarned(value?: string | null): string {
  if (!value) return "";
  const d = new Date(value);
  return Number.isNaN(d.getTime())
    ? ""
    : d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { code } = await params;
  const a = await fetchAchievement(code);
  const other = smartAppBanner(`/a/${encodeURIComponent(code)}`);
  if (!a) return { title: "Achievement not found | TYB IGRCC", other };
  const title = `${a.player_name} unlocked “${a.name}” | TYB IGRCC`;
  const description = a.description ?? undefined;
  const images = [{ url: "/og-image.png", width: 1200, height: 630, alt: title }];
  return {
    title,
    description,
    openGraph: { title, description, images },
    twitter: { card: "summary_large_image", title, description, images: ["/og-image.png"] },
    other,
  };
}

export default async function SharedAchievementPage({ params }: PageProps) {
  const { code } = await params;
  const [a, stores] = await Promise.all([fetchAchievement(code), getStoreLinks()]);
  if (!a) notFound();

  const tier = TIERS[a.category ?? ""] ?? TIERS.general;
  const earned = formatEarned(a.earned_at);

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-[#EFE9DC] px-4 py-12">
      <article className="w-full max-w-md overflow-hidden rounded-3xl bg-white shadow-[0_24px_60px_-20px_rgba(18,53,36,0.35)]">
        <header
          className="relative flex flex-col items-center gap-4 px-8 pb-10 pt-10 text-center"
          style={{ background: `linear-gradient(160deg, ${tier.from}, ${tier.to})`, color: tier.ink }}
        >
          <Image src="/logo.png" alt="" width={56} height={56} className="rounded-full bg-white/90 p-1" />
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] opacity-80">
            {a.club_name || "TYB Golf"} · Verified achievement
          </p>
          <div
            className="flex h-28 w-28 items-center justify-center rounded-full border-4 border-white/40 text-5xl font-extrabold shadow-inner"
            style={{ background: "rgba(255,255,255,0.14)" }}
            aria-hidden
          >
            ★
          </div>
          <h1 className="text-3xl font-extrabold leading-tight">{a.name}</h1>
          <span className="rounded-full bg-white/15 px-3 py-1 text-xs font-semibold uppercase tracking-wider">
            {tier.label}
          </span>
        </header>

        <section className="space-y-5 px-8 py-8 text-center">
          {a.description ? <p className="text-base text-neutral-600">{a.description}</p> : null}
          <div className="rounded-2xl bg-[#F6F3EC] px-5 py-4">
            <p className="text-xs uppercase tracking-wider text-neutral-500">Earned by</p>
            <p className="mt-1 text-xl font-bold text-[#123524]">{a.player_name}</p>
            {earned ? <p className="mt-1 text-sm text-neutral-500">on {earned}</p> : null}
          </div>
          <p className="text-xs text-neutral-400">
            Certificate code <span className="font-mono font-semibold tracking-widest text-neutral-600">{a.share_code}</span>
          </p>
        </section>
      </article>
      <div className="w-full max-w-md">
        <GetAppBanner path={`/a/${a.share_code}`} stores={stores} title="Earn your own badges" />
      </div>
    </main>
  );
}
