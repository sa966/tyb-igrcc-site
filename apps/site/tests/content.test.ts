import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { PAGES } from '@/cms/pages';
import { getPageEditorSections } from '@/cms/page-sections';

let dir = '';
let store: typeof import('@/lib/store');
let schema: typeof import('@/lib/schema');
let seed: typeof import('@/lib/seed');

beforeAll(async () => {
  dir = await fs.mkdtemp(path.join(os.tmpdir(), 'tyb-test-'));
  vi.stubEnv('DATA_DIR', dir);
  vi.resetModules();
  store = await import('@/lib/store');
  schema = await import('@/lib/schema');
  seed = await import('@/lib/seed');
});
afterAll(async () => {
  vi.unstubAllEnvs();
  await fs.rm(dir, { recursive: true, force: true });
});

describe('the live content file', () => {
  it('data/content.json satisfies the schema, so no edit is silently dropped for the seed copy', async () => {
    const raw = await fs.readFile(path.join(process.cwd(), 'data', 'content.json'), 'utf8');
    const r = schema.contentSchema.safeParse(JSON.parse(raw));
    expect(r.success ? [] : r.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`)).toEqual([]);
    if (r.success) {
      expect(r.data.membership.primary.href).toBe('#apply');
      expect(r.data.membership.previewPlans).toHaveLength(5);
      expect(r.data.home.game.previewLink.href).toBe('https://scoreboard.tybigrcc.ng/');
      expect(r.data.book.previewAppNote).toContain('saved locally');
      expect(r.data.newsPage.previewPost.title).toBe('On arrival: show your QR code to the Starter');
      expect(r.data.home.story.heading).toBe('Eighteen holes. One beautiful Abuja morning.');
      expect(r.data.home.story.chapters[0].line).toBe('');
    }
  });
});

describe('website copy from the Google Sheet', () => {
  it('keeps the round heading and intro, with no chapter title or line', () => {
    const content = seed.seedContent();
    expect(content.home.story.heading).toBe('Eighteen holes. One beautiful Abuja morning.');
    expect(content.home.story.intro).toBe('Fresh air, open skies and good company. From the first tee to the last putt, every hole asks something of you and gives back a story to share at the clubhouse.');
    for (const chapter of content.home.story.chapters) {
      expect(chapter.title).toBe('');
      expect(chapter.line).toBe('');
    }
  });

  it('still tells all eighteen holes, each with its photograph', () => {
    const chapters = seed.seedContent().home.story.chapters;
    expect(chapters).toHaveLength(18);
    expect(chapters.every((ch) => ch.photo)).toBe(true);
  });

  it('drops every pretext eyebrow so sections open on the heading', () => {
    const home = seed.seedContent().home;
    for (const key of ['story', 'land', 'membership', 'game', 'caddies', 'app', 'finale', 'gallery'] as const) {
      expect(home[key].eyebrow).toBe('');
    }
  });

  it('leaves the Moments at TYB gallery intro blank', () => {
    expect(seed.seedContent().home.gallery.intro).toBe('');
  });

  it('removes tribute quotes and exposes the current club management roster', () => {
    const tribute = seed.seedContent().home.tribute;
    expect(tribute.heading).toBe('A life of service. A legacy beyond the course.');
    expect('quotes' in tribute).toBe(false);
    expect(tribute.role).toBe('Former Chief of Army Staff & Former Nigerian Ambassador to the Republic of Benin');
    expect(tribute.officers).toHaveLength(9);
    expect(tribute.officers[0].name).toBe('Brig.-Gen. Nicholas Ashinze');
    for (const officer of tribute.officers) expect(officer.photo).toBe('');
  });

  it('points the land call-to-action at the Our Impact section', () => {
    const land = seed.seedContent().home.land;
    expect(land.link).toEqual({ label: 'Our Impact', href: '#impact' });
  });

  it('gives Our Impact real club facts rather than empty placeholders', () => {
    const impact = seed.seedContent().home.impact;
    expect(impact.heading).toBe('Recent milestones.');
    expect(impact.items.map((i) => i.figure)).toEqual(['113', '2026', '250+']);
    for (const item of impact.items) {
      expect(item.line).not.toContain('to be confirmed');
      expect(item.line).not.toContain('[00]');
      expect(item.source.href).toMatch(/^https:\/\//);
    }
  });

  it('uses the revised footer legal line and credits AIQ', () => {
    const footer = seed.seedContent().footer;
    expect(footer.legal).toBe('© Tukur Yusuf Buratai International Golf Resort & Country Club. All rights reserved');
    expect(footer.credit).toBe('Designed and developed by AIQ Limited.');
  });

  it('fills the footer credit for stored content saved before it existed', () => {
    const stored = seed.seedContent() as { footer: { credit?: string } };
    delete stored.footer.credit;
    const r = schema.contentSchema.safeParse(stored);
    expect(r.success).toBe(true);
    if (r.success) expect(r.data.footer.credit).toBe('Designed and developed by AIQ Limited.');
  });
});

describe('CMS page sections', () => {
  it('lists editable pages in website navigation order', () => {
    expect(PAGES.map((page) => page.path)).toEqual(['/', '/course', '/membership', '/news', '/book']);
  });

  describe('membership copy', () => {
    it('does not describe annual fees on the membership page', () => {
      const content = seed.seedContent();
      expect(content.membership.plansNote).not.toMatch(/annual fees|current figure|naira/i);
    });
  });

  it('lists home sections in homepage display order, without the removed competition section', () => {
    const content = seed.seedContent() as unknown as Record<string, Record<string, unknown>>;
    const home = PAGES.find((p) => p.key === 'home');
    expect(getPageEditorSections('home', content.home, home?.omit).keys).toEqual([
      'hero',
      'tribute',
      'story',
      'course',
      'land',
      'membership',
      'impact',
      'gallery',
      'caddies',
      'app',
      'finale',
      'seo',
    ]);
  });

  it('exposes every page section and keeps membership plan fields grouped', () => {
    const content = seed.seedContent() as unknown as Record<string, Record<string, unknown>>;
    for (const page of PAGES) {
      expect(getPageEditorSections(page.key, content[page.key], page.omit).keys.length).toBeGreaterThan(0);
    }

    const membership = getPageEditorSections('membership', content.membership);
    expect(membership.keys).toContain('__plans');
    expect(membership.keys).not.toContain('previewPlans');
    expect(membership.scalars).not.toContain('plansHeading');
  });
});

describe('content store', () => {
  it('the seed copy satisfies the schema', () => {
    expect(() => schema.contentSchema.parse(seed.seedContent())).not.toThrow();
  });

  it('creates content.json from the seed on first read', async () => {
    const c = await store.readContent();
    expect(c.brand.siteTitle).toBe('TYB IGRCC');
    const raw = JSON.parse(await fs.readFile(path.join(dir, 'content.json'), 'utf8'));
    expect(raw.home.hero.headlineB).toBe('Recreate.');
  });

  it('saves valid content atomically and leaves no temp files', async () => {
    const { content, rev } = await store.readContentWithRev();
    content.home.hero.subline = 'A new line from the CMS.';
    const out = await store.saveContent(content, rev, 'test edit');
    expect(out.content.home.hero.subline).toBe('A new line from the CMS.');
    expect((await store.readContent()).home.hero.subline).toBe('A new line from the CMS.');
    const files = await fs.readdir(dir);
    expect(files.filter((f) => f.endsWith('.tmp'))).toEqual([]);
  });

  it('rejects invalid content and lists the failing field paths', async () => {
    const { content, rev } = await store.readContentWithRev();
    const bad = structuredClone(content);
    bad.book.maxPlayers = 99;
    bad.home.hero.headlineA = 'x'.repeat(200);
    await expect(store.saveContent(bad, rev)).rejects.toMatchObject({ issues: expect.arrayContaining([expect.objectContaining({ path: 'book.maxPlayers' }), expect.objectContaining({ path: 'home.hero.headlineA' })]) });
    // nothing was written
    expect((await store.readContent()).book.maxPlayers).toBe(content.book.maxPlayers);
  });

  it('refuses to overwrite a newer save (stale revision)', async () => {
    const a = await store.readContentWithRev();
    const b = structuredClone(a.content);
    b.brand.siteTitle = 'First save';
    await store.saveContent(b, a.rev);
    const c = structuredClone(a.content);
    c.brand.siteTitle = 'Second save from a stale page';
    await expect(store.saveContent(c, a.rev)).rejects.toBeInstanceOf(store.StaleError);
    expect((await store.readContent()).brand.siteTitle).toBe('First save');
  });

  it('keeps the file valid under concurrent updates', async () => {
    await Promise.all(Array.from({ length: 12 }, (_, i) => store.updateContent((c) => { c.home.gallery.heading = String(i); }, `n${i}`)));
    const raw = await fs.readFile(path.join(dir, 'content.json'), 'utf8');
    expect(() => schema.contentSchema.parse(JSON.parse(raw))).not.toThrow();
  });

  it('falls back to the seed when the file is damaged, without crashing the site', async () => {
    await fs.writeFile(path.join(dir, 'content.json'), '{ not json');
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    const c = await store.readContent();
    expect(c.home.hero.headlineA).toBe('Come and');
    err.mockRestore();
  });
});

describe('form schemas', () => {
  it('requires unique IDs for editable local-preview plans', () => {
    const c = seed.seedContent();
    c.membership.previewPlans[1].id = c.membership.previewPlans[0].id;
    expect(schema.contentSchema.safeParse(c).success).toBe(false);
    const empty = seed.seedContent();
    empty.membership.previewPlans = [];
    expect(schema.contentSchema.safeParse(empty).success).toBe(false);
  });

  it('accepts a good tee request and rejects a bad one', async () => {
    const ok = schema.teeRequestInput.safeParse({ date: '2026-11-14', time: '07:04', players: 2, kind: 'member', name: 'A Player', whatsapp: '0803 000 0000', rules: true });
    expect(ok.success).toBe(true);
    const bad = schema.teeRequestInput.safeParse({ date: 'tomorrow', time: '7am', players: 9, kind: 'x', name: '', whatsapp: 'abc', rules: false });
    expect(bad.success).toBe(false);
  });
  it('requires consent, a valid email, a plan and a birth date on a membership application', () => {
    const good = { planId: 'plan-1', firstName: 'An', lastName: 'Applicant', dateOfBirth: '1980-05-17', gender: 'male', email: 'a@b.co', phone: '0803 000 0000', consent: true };
    expect(schema.joinInput.safeParse(good).success).toBe(true);
    expect(schema.joinInput.safeParse({ ...good, email: 'nope' }).success).toBe(false);
    expect(schema.joinInput.safeParse({ ...good, consent: false }).success).toBe(false);
    expect(schema.joinInput.safeParse({ ...good, gender: 'other' }).success).toBe(false);
    expect(schema.joinInput.safeParse({ ...good, dateOfBirth: '17/05/1980' }).success).toBe(false);
    expect(schema.joinInput.safeParse({ ...good, planId: '' }).success).toBe(false);
  });
  it('keeps older content valid and supplies defaults for new local-preview fields', () => {
    const old = structuredClone(seed.seedContent()) as unknown as Record<string, unknown>;
    old.news = [{ slug: 'x' }];
    old.scoreboard = { events: [] };
    const membership = old.membership as Record<string, unknown>;
    membership.plans = [{ id: 'men' }];
    delete membership.previewPlans;
    delete membership.previewPlansNote;
    delete membership.previewFormNote;
    const home = old.home as Record<string, unknown>;
    const game = home.game as Record<string, unknown>;
    delete game.previewText;
    delete game.previewLink;
    const oldCourse = home.course as Record<string, unknown>;
    oldCourse.eyebrow = 'The course';
    oldCourse.cards = [{ title: 'The dogleg' }];
    const book = old.book as Record<string, unknown>;
    delete book.sampleBadgeLabel;
    delete book.previewAppNote;
    const newsPage = old.newsPage as Record<string, unknown>;
    delete newsPage.previewNotice;
    delete newsPage.previewArticleNotice;
    delete newsPage.previewPost;

    const parsed = schema.contentSchema.parse(old);
    expect(parsed.membership.previewPlans).toHaveLength(5);
    expect(parsed.home.game.previewLink.href).toBe('https://scoreboard.tybigrcc.ng/');
    expect(parsed.book.previewAppNote).toContain('saved locally');
    expect(parsed.newsPage.previewPost.title).toBe('On arrival: show your QR code to the Starter');
    expect(parsed.home.course).toEqual({ link: { label: 'See all eighteen holes', href: '/course' } });
  });
});
