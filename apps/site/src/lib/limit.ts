/** Small in-memory rate limiter for public endpoints. One process only (the app runs as a single instance). */
const hits = new Map<string, number[]>();

/** The caller's address. Behind a trusted reverse proxy the LAST X-Forwarded-For entry is the one the proxy appended; earlier entries are client-supplied and must not be trusted. */
export function clientIp(req: Request): string {
  const last = req.headers.get('x-forwarded-for')?.split(',').map((p) => p.trim()).filter(Boolean).pop();
  return last || req.headers.get('x-real-ip') || 'local';
}

/** Records a hit and returns true when `key` has used up `limit` hits in the last `windowMs`. */
export function rateLimited(key: string, limit: number, windowMs: number, now = Date.now()): boolean {
  const list = (hits.get(key) ?? []).filter((t) => now - t < windowMs);
  list.push(now);
  hits.set(key, list);
  if (hits.size > 5000) for (const [k, v] of hits) if (!v.some((t) => now - t < windowMs)) hits.delete(k);
  return list.length > limit;
}

export const TOO_MANY = { error: 'Too many requests. Please wait a while and try again.' };
/** Hard ceilings so the data file cannot grow without bound. */
export const CAPS = { tee: 5000, subscribers: 20000 };
