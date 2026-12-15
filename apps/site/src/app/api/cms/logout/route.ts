import { cookies } from 'next/headers';
import { json } from '@/lib/api';
import { SESSION_COOKIE, cookieOptions } from '@/lib/auth';

export async function POST() {
  const jar = await cookies();
  jar.set(SESSION_COOKIE, '', cookieOptions(0));
  return json({ ok: true });
}
