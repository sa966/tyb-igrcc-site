import { cookies } from 'next/headers';
import { json, sameOrigin } from '@/lib/api';
import { clientIp } from '@/lib/limit';
import { SESSION_COOKIE, verifyCmsPassword, clearFails, cookieOptions, makeToken, recordFail, throttled } from '@/lib/auth';

export async function POST(req: Request) {
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  const key = clientIp(req);
  // A per-address limit, plus a global one so a spread-out guessing run is bounded too.
  if (throttled(key) || throttled('*all*', Date.now(), 40)) return json({ error: 'Too many attempts. Wait ten minutes and try again.' }, 429);
  // With the admin connected, its password decides; CMS_PASSWORD is only the bootstrap until one is set there.
  const adminConnected = !!(process.env.API_BASE_URL && process.env.WEBSITE_SITE_KEY);
  if (!adminConnected && !process.env.CMS_PASSWORD) return json({ error: 'CMS_PASSWORD is not set on the server. See README.md.' }, 503);
  if (!adminConnected && process.env.NODE_ENV === 'production' && process.env.CMS_PASSWORD === 'tyb-dev-password') return json({ error: 'CMS_PASSWORD is still the development default. Set a real one on the server.' }, 503);
  let password = '';
  try {
    const b = (await req.json()) as { password?: unknown };
    password = typeof b.password === 'string' ? b.password.slice(0, 200) : '';
  } catch {}
  if (!(await verifyCmsPassword(password)).ok) {
    recordFail(key);
    recordFail('*all*');
    return json({ error: 'That password is not right.' }, 401);
  }
  clearFails(key);
  (await cookies()).set(SESSION_COOKIE, makeToken(), cookieOptions());
  return json({ ok: true });
}
