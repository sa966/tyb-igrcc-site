import { connection } from 'next/server';
import { teeRequestInput } from '@/lib/schema';
import { getContent, mutateSubs, newId, newRef } from '@/lib/store';
import { json, sameOrigin } from '@/lib/api';
import { CAPS, TOO_MANY, clientIp, rateLimited } from '@/lib/limit';
import { daysFrom, lagosNow, nearestOpen, slotsFor } from '@/lib/availability';

export async function POST(req: Request) {
  await connection();
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  if (rateLimited(`tee-requests:${clientIp(req)}`, 10, 3_600_000)) return json(TOO_MANY, 429);
  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return json({ error: 'Send JSON' }, 400);
  }
  const parsed = teeRequestInput.safeParse(body);
  if (!parsed.success) {
    return json({ error: 'Check the form', fields: Object.fromEntries(parsed.error.issues.map((i) => [String(i.path[0]), i.message])) }, 422);
  }
  const input = parsed.data;
  const c = await getContent();
  const now = lagosNow();
  if (!daysFrom(now.date, c.book.daysAhead).includes(input.date)) return json({ error: 'That day is outside the booking window' }, 422);
  if (input.players > c.book.maxPlayers) return json({ error: `Up to ${c.book.maxPlayers} players per time` }, 422);

  // Re-check inside the lock so two people cannot take the same time.
  const result = await mutateSubs((s) => {
    if (s.tee.length >= CAPS.tee) return { ok: false as const, status: 503, body: { error: 'Requests are paused. Please call the club.' } };
    const slots = slotsFor(c.book, input.date, s.tee, now);
    const slot = slots.find((x) => x.time === input.time);
    if (!slot) return { ok: false as const, status: 422, body: { error: 'That is not a tee time' } };
    if (slot.state === 'taken') return { ok: false as const, status: 409, body: { error: 'taken', nearest: nearestOpen(slots, input.time) } };
    const rec = { ...input, id: newId(), ref: newRef('TYB'), at: new Date().toISOString(), status: 'new' as const };
    s.tee.push(rec);
    return { ok: true as const, ref: rec.ref };
  });
  if (!result.ok) return json(result.body, result.status);
  return json({ ok: true, ref: result.ref }, 201);
}
