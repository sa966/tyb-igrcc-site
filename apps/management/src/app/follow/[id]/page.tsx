import type { Metadata } from "next";

import { AutoRefresh } from "@/components/app-links/auto-refresh";
import { GetAppBanner } from "@/components/app-links/get-app-banner";
import { ANDROID_PACKAGE, APP_SCHEME, IOS_APP_STORE_ID, getStoreLinks, smartAppBanner } from "@/lib/app-links";
import { WebScorecard } from "@/components/scorecard/web-scorecard";
import { COURSE_NAME, cardDate, fetchPlayerCard, hcpLine, scoreLine, siteOrigin } from "@/lib/scorecard";

/**
 * Public "follow my round" spectator board — what the app's round share link
 * opens. Reads the API's public follow view (the round id is the secret).
 */

type FollowParticipant = {
  name?: string | null;
  position_display?: string | null;
  position?: number | null;
  thru_display?: string | null;
  total_strokes?: number | null;
  score_to_par?: number | null;
  stableford_total?: number | null;
};

type FollowRound = {
  id: string;
  name?: string | null;
  hole_count?: number | null;
  is_complete?: boolean | null;
  scoring_format?: string | null;
  participants?: FollowParticipant[];
};

type PageProps = { params: Promise<{ id: string }>; searchParams: Promise<{ player?: string }> };

export const dynamic = "force-dynamic";

const API_BASE = process.env.API_INTERNAL_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "";
const ROUND_ID = /^[0-9a-fA-F-]{8,64}$/;

async function fetchRound(id: string): Promise<FollowRound | null> {
  if (!API_BASE || !ROUND_ID.test(id)) return null;
  try {
    const res = await fetch(`${API_BASE.replace(/\/+$/, "")}/rounds/${encodeURIComponent(id)}/follow/`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!res.ok) return null;
    const json = (await res.json()) as { data?: FollowRound };
    return json.data ?? null;
  } catch {
    return null;
  }
}

function toPar(value?: number | null): string {
  if (value == null) return "–";
  if (value === 0) return "E";
  return value > 0 ? `+${value}` : String(value);
}

export async function generateMetadata({ params, searchParams }: PageProps): Promise<Metadata> {
  const { id } = await params;
  const { player } = await searchParams;
  const origin = await siteOrigin();
  const path = `/follow/${encodeURIComponent(id)}${player ? `?player=${encodeURIComponent(player)}` : ""}`;
  const url = `${origin}${path}`;
  const [round, card] = await Promise.all([fetchRound(id), fetchPlayerCard(id, player)]);
  const title = card
    ? `${card.player.name} · ${scoreLine(card)} at ${COURSE_NAME}`
    : round?.name
      ? `${round.name} · live leaderboard | TYB Golf`
      : "Follow a round | TYB Golf";
  const description = card
    ? [`Game ${cardDate(card.date)}`, hcpLine(card), `CR ${card.course_rating ?? "–"} · Slope ${card.slope_rating ?? "–"}`, "View the full scorecard on TYB Golf."]
        .filter(Boolean)
        .join(" · ")
    : `Follow the round live at ${COURSE_NAME}.`;
  const image = `${origin}/follow/${encodeURIComponent(id)}/og${player ? `?player=${encodeURIComponent(player)}` : ""}`;
  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      title,
      description,
      url,
      siteName: "TYB Golf",
      type: "website",
      images: [{ url: image, width: 1200, height: 630, alt: title }],
    },
    twitter: { card: "summary_large_image", title, description, images: [image] },
    appLinks: {
      android: { package: ANDROID_PACKAGE, url: `${APP_SCHEME}:/${path}` },
      ios: { app_store_id: IOS_APP_STORE_ID, url: `${APP_SCHEME}:/${path}` },
    },
    other: smartAppBanner(path),
  };
}

export default async function FollowRoundPage({ params, searchParams }: PageProps) {
  const { id } = await params;
  const { player } = await searchParams;
  const [round, stores, card] = await Promise.all([fetchRound(id), getStoreLinks(), player ? fetchPlayerCard(id, player) : null]);
  const stableford = round?.scoring_format === "stableford";
  const players = [...(round?.participants ?? [])].sort(
    (a, b) => (a.position ?? Number.MAX_SAFE_INTEGER) - (b.position ?? Number.MAX_SAFE_INTEGER),
  );

  return (
    <main className="flex min-h-screen flex-col items-center gap-6 bg-[#EFE9DC] px-4 py-10">
      {round && !round.is_complete ? <AutoRefresh seconds={30} /> : null}
      {card ? <WebScorecard card={card} /> : null}
      <article className="w-full max-w-md overflow-hidden rounded-3xl bg-white shadow-[0_24px_60px_-20px_rgba(18,53,36,0.35)]">
        <header className="bg-[#123524] px-6 py-6 text-white">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/70">
            {round ? (round.is_complete ? "Final leaderboard" : "Live leaderboard") : "TYB Golf"}
          </p>
          <h1 className="mt-1 text-2xl font-extrabold leading-tight">{round?.name || "Round not found"}</h1>
        </header>
        {round ? (
          players.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs uppercase tracking-wider text-neutral-500">
                  <th className="px-4 py-2 font-semibold">Pos</th>
                  <th className="px-2 py-2 font-semibold">Player</th>
                  <th className="px-2 py-2 text-right font-semibold">Thru</th>
                  <th className="px-4 py-2 text-right font-semibold">{stableford ? "Pts" : "To par"}</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p, i) => (
                  <tr key={`${p.name}-${i}`} className="border-b last:border-0">
                    <td className="px-4 py-3 font-bold text-[#123524]">{p.position_display || p.position || "–"}</td>
                    <td className="px-2 py-3 font-medium">{p.name || "Player"}</td>
                    <td className="px-2 py-3 text-right text-neutral-500">{p.thru_display || "–"}</td>
                    <td className="px-4 py-3 text-right font-bold">
                      {stableford ? (p.stableford_total ?? "–") : toPar(p.score_to_par)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="px-6 py-8 text-center text-neutral-500">No scores posted yet.</p>
          )
        ) : (
          <p className="px-6 py-8 text-center text-neutral-500">This round link is invalid or no longer available.</p>
        )}
      </article>
      <div className="w-full max-w-md">
        <GetAppBanner
          path={`/follow/${encodeURIComponent(id)}${player ? `?player=${encodeURIComponent(player)}` : ""}`}
          stores={stores}
          title={card ? "See every scorecard in the TYB Golf app" : "Follow every shot in the TYB Golf app"}
        />
      </div>
    </main>
  );
}
