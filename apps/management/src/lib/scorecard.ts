import { headers } from "next/headers";

/** One player's public scorecard (API: GET /rounds/{id}/follow/scorecard/). */
export type PublicScore = { hole_number: number; strokes: number; net?: number | null; stableford_points?: number | null };
export type PublicCard = {
  competition?: string | null;
  date?: string | null;
  hole_type?: string | null;
  scoring_format?: string | null;
  course_rating?: number | null;
  slope_rating?: number | null;
  holes: { hole_number: number; par?: number | null; stroke_index?: number | null }[];
  player: {
    name: string;
    avatar_url?: string | null;
    handicap?: number | null;
    playing_hcp?: number | null;
    tee_box_name?: string | null;
    gross?: number | null;
    net?: number | null;
    stableford_total?: number | null;
    scores: PublicScore[];
  };
};

export const COURSE_NAME = "TYB International Golf Resort";

const API_BASE = process.env.API_INTERNAL_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL || "";
const ID = /^[0-9a-fA-F-]{8,64}$/;

export async function fetchPlayerCard(roundId: string, player?: string | null): Promise<PublicCard | null> {
  if (!API_BASE || !ID.test(roundId) || (player && !ID.test(player))) return null;
  const query = player ? `?player=${encodeURIComponent(player)}` : "";
  try {
    const res = await fetch(
      `${API_BASE.replace(/\/+$/, "")}/rounds/${encodeURIComponent(roundId)}/follow/scorecard/${query}`,
      { headers: { Accept: "application/json" }, cache: "no-store", signal: AbortSignal.timeout(5000) },
    );
    if (!res.ok) return null;
    const json = (await res.json()) as { data?: PublicCard };
    return json.data?.player ? json.data : null;
  } catch {
    return null;
  }
}

/** "2026-10-15…" → "10/15/2026", as on the club's printed card. */
export function cardDate(iso?: string | null): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[2]}/${m[3]}/${m[1]}` : "";
}

/** Golf convention: a plus handicap (stored negative) reads "+0.7". */
export function golfHcp(n: number, digits = 0): string {
  return n < 0 ? `+${Math.abs(n).toFixed(digits)}` : n.toFixed(digits);
}

export function hcpLine(card: PublicCard): string | null {
  const { handicap, playing_hcp } = card.player;
  if (handicap == null) return null;
  const hcp = `HCP ${golfHcp(Number(handicap), 1)}`;
  return playing_hcp != null ? `${hcp} (PHCP ${golfHcp(Number(playing_hcp))})` : hcp;
}

export function scoreLine(card: PublicCard): string {
  const p = card.player;
  return card.scoring_format === "stableford" ? `${p.stableford_total ?? 0} pts` : `${p.gross ?? 0}/${p.net ?? 0}`;
}

/** Holes the round plays (front/back nine or all 18), plus any scored. */
export function cardHoles(card: PublicCard): number[] {
  const t = (card.hole_type ?? "").toLowerCase();
  const base = t === "front_9" ? [1, 2, 3, 4, 5, 6, 7, 8, 9] : t === "back_9" ? [10, 11, 12, 13, 14, 15, 16, 17, 18] : Array.from({ length: 18 }, (_, i) => i + 1);
  const set = new Set(base);
  for (const s of card.player.scores) set.add(s.hole_number);
  return [...set].sort((a, b) => a - b);
}

/** This site's origin as the visitor reached it (staging or prod), for absolute OG urls. */
export async function siteOrigin(): Promise<string> {
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "admin.tybigrcc.ng";
  const proto = h.get("x-forwarded-proto") ?? (host.startsWith("localhost") ? "http" : "https");
  return `${proto.split(",")[0]}://${host.split(",")[0]}`;
}
