import { connection } from 'next/server';
import { ContentError, StaleError, readContentWithRev, saveContent } from '@/lib/store';
import { json, requireAdmin, sameOrigin } from '@/lib/api';

export async function GET() {
  await connection();
  const denied = await requireAdmin();
  if (denied) return denied;
  return json(await readContentWithRev());
}

/** Replace the content document. Body: { content, rev, note? }. 422 lists every invalid field, 409 means someone saved first. */
export async function PUT(req: Request) {
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  const denied = await requireAdmin();
  if (denied) return denied;
  let body: { content?: unknown; rev?: string; note?: string };
  try {
    body = await req.json();
  } catch {
    return json({ error: 'Send JSON' }, 400);
  }
  try {
    const out = await saveContent(body.content, body.rev, (body.note || 'Content saved').slice(0, 120));
    return json(out);
  } catch (e) {
    if (e instanceof ContentError) return json({ error: 'Some fields are not valid', issues: e.issues }, 422);
    if (e instanceof StaleError) return json({ error: 'The content was changed in another window. Reload to see the latest.' }, 409);
    throw e;
  }
}
