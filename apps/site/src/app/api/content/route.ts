import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { json } from '@/lib/api';

/** Public, read-only page content (copy, navigation, media). News, plans and scores come from the admin's data, not from here. */
export async function GET() {
  await connection();
  return json(await getContent());
}
