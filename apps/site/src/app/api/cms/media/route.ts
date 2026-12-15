import path from 'node:path';
import fs from 'node:fs/promises';
import { json, requireAdmin, sameOrigin } from '@/lib/api';
import { updateContent, newId, revOf } from '@/lib/store';
import { UPLOAD_DIR } from '@/lib/paths';
import { writeFileAtomic } from '@/lib/fsx';
import { detectImage } from '@/lib/sniff';

const MAX = 10 * 1024 * 1024;
const slug = (s: string) => s.toLowerCase().replace(/\.[a-z0-9]+$/, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 50) || 'image';

/** multipart/form-data: file, alt?, replaceId? . Replacing keeps the media id and swaps the file. */
export async function POST(req: Request) {
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  const denied = await requireAdmin();
  if (denied) return denied;
  const form = await req.formData().catch(() => null);
  const file = form?.get('file');
  if (!form || !(file instanceof File)) return json({ error: 'Choose an image file' }, 400);
  if (file.size > MAX) return json({ error: 'Images can be up to 10 MB' }, 413);
  const buf = Buffer.from(await file.arrayBuffer());
  const type = detectImage(buf);
  if (!type) return json({ error: 'Only JPG, PNG or WebP images are accepted' }, 415);
  const alt = String(form.get('alt') ?? '').slice(0, 200);
  const replaceId = String(form.get('replaceId') ?? '');
  const stored = `${slug(file.name)}-${newId().slice(0, 6)}.${type.ext}`;
  await fs.mkdir(UPLOAD_DIR, { recursive: true });
  await writeFileAtomic(path.join(UPLOAD_DIR, stored), buf);
  let id = '';
  const next = await updateContent((c) => {
    const today = new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
    const existing = replaceId ? c.media.find((m) => m.id === replaceId) : undefined;
    if (existing) {
      existing.file = stored;
      if (alt) existing.alt = alt;
      existing.added = today;
      id = existing.id;
    } else {
      id = `${slug(file.name)}-${newId().slice(0, 4)}`;
      c.media.push({ id, file: stored, alt: alt || slug(file.name).replace(/-/g, ' '), kind: 'photo', added: today });
    }
  }, replaceId ? `Image replaced: ${replaceId}` : `Image uploaded: ${stored}`);
  const record = next.media.find((m) => m.id === id);
  return json({ ok: true, id, file: stored, record, rev: revOf(JSON.stringify(next)) }, 201);
}
