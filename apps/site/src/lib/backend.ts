/** Read-only access to the club's backend (the same data the admin edits). Never throws: callers get null when it is down. */
const base = () => (process.env.API_BASE_URL || '').replace(/\/$/, '');

export const backendConfigured = () => base() !== '';

/** The shared envelope: { data, meta }. */
export type Envelope<T> = { data?: T; meta?: { page?: number; page_size?: number; total?: number; total_pages?: number } };

export async function backendGet<T>(path: string, revalidate = 20): Promise<Envelope<T> | null> {
  const root = base();
  if (!root) return null;
  try {
    const r = await fetch(root + path, { headers: { accept: 'application/json' }, next: { revalidate }, signal: AbortSignal.timeout(4000) });
    if (!r.ok) return null;
    return (await r.json()) as Envelope<T>;
  } catch {
    return null;
  }
}

export const str = (v: unknown, fallback = ''): string => (typeof v === 'string' ? v : v == null ? fallback : String(v));
export const rec = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' ? (v as Record<string, unknown>) : {});
/** First present key, so snake_case and camelCase responses both work. */
export const pick = (o: Record<string, unknown>, ...keys: string[]): unknown => keys.map((k) => o[k]).find((v) => v !== undefined && v !== null);
