import { connection } from 'next/server';
import { subscribeInput } from '@/lib/schema';
import { mutateSubs, newId } from '@/lib/store';
import { json, sameOrigin } from '@/lib/api';
import { CAPS, TOO_MANY, clientIp, rateLimited } from '@/lib/limit';

export async function POST(req: Request) {
  await connection();
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  if (rateLimited(`subscribe:${clientIp(req)}`, 10, 3_600_000)) return json(TOO_MANY, 429);
  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return json({ error: 'Send JSON' }, 400);
  }
  const parsed = subscribeInput.safeParse(body);
  if (!parsed.success) return json({ error: 'That address looks incomplete. Check it and try again.', fields: { email: 'invalid' } }, 422);
  const email = parsed.data.email.toLowerCase();
  const full = await mutateSubs((s) => {
    if (s.subscribers.length >= CAPS.subscribers && !s.subscribers.some((x) => x.email.toLowerCase() === email)) return true;
    const existing = s.subscribers.find((x) => x.email.toLowerCase() === email);
    if (existing) existing.interests = Array.from(new Set([...existing.interests, ...parsed.data.interests]));
    else s.subscribers.push({ id: newId(), email, interests: parsed.data.interests, at: new Date().toISOString() });
    return false;
  });
  if (full) return json({ error: 'Sign-ups are paused. Please try again later.' }, 503);
  return json({ ok: true }, 201);
}
