import { NextResponse } from 'next/server';
import { clientIp, rateLimited } from '@/lib/limit';
import { EMPTY_BOARD, liveBoard, type LiveBoard } from '@/lib/tournaments';

export const dynamic = 'force-dynamic';

let cached: { at: number; board: LiveBoard } | null = null;
const TTL = 5000;

/** The top three of the tournament in progress, for the home page. Public, no secrets, one backend read per five seconds for everyone. */
export async function GET(req: Request) {
  if (rateLimited(`live:${clientIp(req)}`, 120, 60_000)) return NextResponse.json({ error: 'Too many requests' }, { status: 429 });
  const now = Date.now();
  if (!cached || now - cached.at > TTL) {
    try {
      cached = { at: now, board: await liveBoard() };
    } catch {
      cached = { at: now, board: cached?.board ?? EMPTY_BOARD };
    }
  }
  return NextResponse.json(cached.board, { headers: { 'Cache-Control': 'public, s-maxage=5, stale-while-revalidate=10' } });
}
