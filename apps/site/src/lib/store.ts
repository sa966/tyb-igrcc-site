import fs from 'node:fs/promises';
import crypto from 'node:crypto';
import { cache } from 'react';
import { contentSchema, type Content, type Submissions } from './schema';
import { seedContent } from './seed';
import { CONTENT_FILE, SUBMISSIONS_FILE } from './paths';
import { writeFileAtomic, withLock } from './fsx';

export class ContentError extends Error {
  constructor(public issues: { path: string; message: string }[]) {
    super('Content failed validation');
  }
}
export class StaleError extends Error {}

export const revOf = (c: Content | string) => crypto.createHash('sha1').update(typeof c === 'string' ? c : JSON.stringify(c)).digest('hex').slice(0, 12);

async function readRaw(): Promise<string> {
  try {
    return await fs.readFile(CONTENT_FILE, 'utf8');
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code !== 'ENOENT') throw e;
    return withLock('content', async () => {
      try {
        return await fs.readFile(CONTENT_FILE, 'utf8');
      } catch {
        const raw = JSON.stringify(contentSchema.parse(seedContent()), null, 2) + '\n';
        await writeFileAtomic(CONTENT_FILE, raw);
        return raw;
      }
    });
  }
}

/** Read and validate the content store. Falls back to the seed (never throws on a damaged file) so the site stays up. */
export async function readContent(): Promise<Content> {
  const raw = await readRaw();
  try {
    return contentSchema.parse(JSON.parse(raw));
  } catch (e) {
    const issues = (e as { issues?: { path: (string | number)[]; message: string }[] }).issues;
    const why = issues?.length
      ? issues.slice(0, 12).map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`).join('; ') + (issues.length > 12 ? `; and ${issues.length - 12} more` : '')
      : e instanceof Error
        ? e.message.slice(0, 300)
        : String(e);
    console.error(`[tyb] content.json is invalid, so the site is showing the built-in copy until it is fixed. ${why}`);
    return seedContent();
  }
}

/** Content plus a short revision id of the stored document, for optimistic concurrency in the CMS. */
export async function readContentWithRev(): Promise<{ content: Content; rev: string }> {
  const raw = await readRaw();
  let rev = '';
  try {
    rev = revOf(JSON.stringify(JSON.parse(raw)));
  } catch {}
  return { content: await readContent(), rev };
}

/** One read per request. */
export const getContent = cache(readContent);

export async function validateContent(input: unknown): Promise<Content> {
  const r = contentSchema.safeParse(input);
  if (!r.success) {
    throw new ContentError(r.error.issues.map((i) => ({ path: i.path.join('.'), message: i.message })));
  }
  return r.data;
}

/** Replace the whole content document. baseRev guards against overwriting someone else's save. */
export async function saveContent(input: unknown, baseRev?: string, note = 'Content saved'): Promise<{ content: Content; rev: string }> {
  const next = await validateContent(input);
  return withLock('content', async () => {
    const curRaw = await readRaw();
    if (baseRev && revOf(JSON.stringify(JSON.parse(curRaw))) !== baseRev) throw new StaleError('Content changed since you opened it');
    await writeFileAtomic(CONTENT_FILE, JSON.stringify(next, null, 2) + '\n');
    await logActivity(note);
    return { content: next, rev: revOf(JSON.stringify(next)) };
  });
}

/** Change content using a mutation function (used by media upload etc.). */
export async function updateContent(fn: (c: Content) => Content | void, note: string): Promise<Content> {
  return withLock('content', async () => {
    const cur = contentSchema.parse(JSON.parse(await readRaw()));
    const draft = structuredClone(cur);
    const out = fn(draft) ?? draft;
    const next = await validateContent(out);
    await writeFileAtomic(CONTENT_FILE, JSON.stringify(next, null, 2) + '\n');
    await logActivity(note);
    return next;
  });
}

/* ---------- submissions ---------- */
const sampleSubmissions = (): Submissions => ({
  tee: [
    { id: 's1', ref: 'TYB-SAMP1', at: '2026-11-06T08:12:00.000Z', status: 'new', date: '2026-11-14', time: '07:04', players: 2, kind: 'member', name: 'Sample Member One', memberNumber: 'TYB-0000', whatsapp: '0803 000 0001', email: 'sample1@example.com', handicap: '', guests: 1, rules: true, sample: true },
    { id: 's2', ref: 'TYB-SAMP2', at: '2026-11-06T09:40:00.000Z', status: 'confirmed', date: '2026-11-14', time: '07:20', players: 4, kind: 'visitor', name: 'Sample Visitor Two', memberNumber: '', whatsapp: '0803 000 0002', email: '', handicap: '', guests: 0, rules: true, sample: true },
  ],
  subscribers: [
    { id: 'n1', email: 'sample.one@example.com', interests: ['Results'], at: '2026-11-03T12:00:00.000Z', sample: true },
    { id: 'n2', email: 'sample.two@example.com', interests: ['Induction days', 'Tournaments'], at: '2026-11-04T12:00:00.000Z', sample: true },
  ],
  activity: [],
});

async function readSubs(): Promise<Submissions> {
  try {
    const j = JSON.parse(await fs.readFile(SUBMISSIONS_FILE, 'utf8')) as Submissions;
    return { tee: j.tee ?? [], subscribers: j.subscribers ?? [], activity: j.activity ?? [] };
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code === 'ENOENT') return sampleSubmissions();
    // Never fall back to sample rows here: the next write would replace the real submissions with them.
    console.error('[tyb] submissions.json is unreadable; refusing to continue so real data is not overwritten', e);
    throw new Error('submissions.json is unreadable');
  }
}
export const getSubmissions = readSubs;

export async function mutateSubs<T>(fn: (s: Submissions) => T): Promise<T> {
  return withLock('subs', async () => {
    const s = await readSubs();
    const out = fn(s);
    s.activity = s.activity.slice(-200);
    await writeFileAtomic(SUBMISSIONS_FILE, JSON.stringify(s, null, 2) + '\n');
    return out;
  });
}

export async function logActivity(what: string) {
  await mutateSubs((s) => {
    s.activity.push({ at: new Date().toISOString(), what });
  });
}

export const newRef = (prefix = 'TYB') => `${prefix}-${crypto.randomBytes(3).toString('hex').toUpperCase()}`;
export const newId = () => crypto.randomBytes(6).toString('hex');
