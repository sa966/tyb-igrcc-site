import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { cookies } from 'next/headers';
import { DATA_DIR } from './paths';

export const SESSION_COOKIE = 'tyb_cms';
const MAX_AGE = 60 * 60 * 8;
const DEV_PASSWORD = 'tyb-dev-password';

let cachedSecret: string | null = null;
/** SESSION_SECRET from env, else a random secret generated once and kept in data/.session-secret. */
function secret(): string {
  if (process.env.SESSION_SECRET && process.env.SESSION_SECRET.length >= 16) return process.env.SESSION_SECRET;
  if (cachedSecret) return cachedSecret;
  const file = path.join(DATA_DIR, '.session-secret');
  try {
    cachedSecret = fs.readFileSync(file, 'utf8').trim();
    if (cachedSecret.length >= 32) return cachedSecret;
  } catch {}
  cachedSecret = crypto.randomBytes(32).toString('hex');
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(file, cachedSecret, { mode: 0o600 });
  } catch {}
  return cachedSecret;
}

const sha = (v: string) => crypto.createHash('sha256').update(v).digest();

/** The bootstrap password from CMS_PASSWORD, compared in constant time. Used only until a password has been set from the admin. */
export function checkPassword(given: string): boolean {
  const expected = process.env.CMS_PASSWORD;
  if (!expected) return false;
  // The documented development default must never unlock a production CMS.
  if (process.env.NODE_ENV === 'production' && expected === DEV_PASSWORD) return false;
  const a = sha(given);
  const b = sha(expected);
  return crypto.timingSafeEqual(a, b);
}

const b64 = (b: Buffer) => b.toString('base64url');
function sign(payload: string): string {
  return b64(crypto.createHmac('sha256', secret()).update(payload).digest());
}

export function makeToken(now = Date.now()): string {
  const payload = b64(Buffer.from(JSON.stringify({ u: 'admin', exp: now + MAX_AGE * 1000 })));
  return `${payload}.${sign(payload)}`;
}

export function verifyToken(token: string | undefined, now = Date.now()): boolean {
  if (!token) return false;
  const [payload, sig] = token.split('.');
  if (!payload || !sig) return false;
  const good = Buffer.from(sign(payload));
  const got = Buffer.from(sig);
  if (good.length !== got.length || !crypto.timingSafeEqual(good, got)) return false;
  try {
    const { exp } = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8')) as { exp: number };
    return typeof exp === 'number' && exp > now;
  } catch {
    return false;
  }
}

export const cookieOptions = (maxAge = MAX_AGE) => ({ httpOnly: true, sameSite: 'strict' as const, secure: process.env.NODE_ENV === 'production', path: '/', maxAge });

export async function isAdmin(): Promise<boolean> {
  const jar = await cookies();
  return verifyToken(jar.get(SESSION_COOKIE)?.value);
}

/* very small in-memory login throttle: 8 failures per 10 minutes per client */
const fails = new Map<string, number[]>();
export function throttled(key: string, now = Date.now(), limit = 8): boolean {
  const list = (fails.get(key) ?? []).filter((t) => now - t < 600_000);
  fails.set(key, list);
  return list.length >= limit;
}
export function recordFail(key: string, now = Date.now()) {
  fails.set(key, [...(fails.get(key) ?? []), now]);
}
export function clearFails(key: string) {
  fails.delete(key);
}

export type CmsPasswordCheck = { ok: boolean; source: 'admin' | 'env' | 'denied' };

/**
 * The CMS password lives in the admin (Settings, Website CMS), the club's one source of truth.
 * - The backend says "configured": only its answer counts.
 * - The backend says "not configured yet": the CMS_PASSWORD bootstrap value is accepted.
 * - The backend is unreachable or errors: nobody gets in. An outage never opens the door.
 * - No backend set up (local development): CMS_PASSWORD alone.
 */
export async function verifyCmsPassword(given: string, fetchImpl: typeof fetch = fetch): Promise<CmsPasswordCheck> {
  const base = (process.env.API_BASE_URL || '').replace(/\/$/, '');
  const key = process.env.WEBSITE_SITE_KEY || '';
  if (!base || !key) return { ok: checkPassword(given), source: 'env' };
  try {
    const r = await fetchImpl(`${base}/public/website-cms/verify/`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-site-key': key },
      body: JSON.stringify({ password: given }),
      signal: AbortSignal.timeout(4000),
      cache: 'no-store',
    });
    if (!r.ok) return { ok: false, source: 'denied' };
    const j = (await r.json()) as { ok?: boolean; configured?: boolean; data?: { ok?: boolean; configured?: boolean } };
    const d = j.data ?? j;
    if (d.configured) return { ok: d.ok === true, source: 'admin' };
    if (d.configured === false) return { ok: checkPassword(given), source: 'env' };
    return { ok: false, source: 'denied' };
  } catch {
    return { ok: false, source: 'denied' };
  }
}
