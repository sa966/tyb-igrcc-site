import { NextResponse } from 'next/server';
import { isAdmin } from './auth';

export const json = (data: unknown, init?: number | ResponseInit) =>
  NextResponse.json(data, { ...(typeof init === 'number' ? { status: init } : init), headers: { 'Cache-Control': 'no-store' } });

/** Returns a 401 response when the caller is not signed in to the CMS, else null. */
export async function requireAdmin() {
  return (await isAdmin()) ? null : json({ error: 'Sign in required' }, 401);
}

/** Cheap same-origin check for state-changing requests (cookies are SameSite=strict as well). */
export function sameOrigin(req: Request): boolean {
  const origin = req.headers.get('origin');
  if (!origin) return true;
  try {
    return new URL(origin).host === req.headers.get('host');
  } catch {
    return false;
  }
}
