import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getPost, listPosts, mapPost } from '@/lib/news';
import { getPlans, mapPlan } from '@/lib/plans';
import { naira, per } from '@/lib/plans.shared';
import { isLive, liveBoard, mapBoard } from '@/lib/tournaments';
import { verifyCmsPassword } from '@/lib/auth';

const ok = (data: unknown, meta?: unknown) => new Response(JSON.stringify({ data, meta }), { status: 200, headers: { 'content-type': 'application/json' } });

describe('news from the admin', () => {
  it('maps a post and tolerates camelCase', () => {
    const p = mapPost({ id: 'a1', title: 'T', summary: 'S', body: 'B', image_url: 'https://x/y.jpg', is_pinned: true, published_at: '2026-11-01T10:00:00Z', post_type: 'announcement' });
    expect(p).toMatchObject({ id: 'a1', title: 'T', image: 'https://x/y.jpg', pinned: true, postType: 'announcement' });
    expect(mapPost({ id: 'b', imageUrl: 'https://x/z.jpg' })?.image).toBe('https://x/z.jpg');
    expect(mapPost({ title: 'no id' })).toBeNull();
  });

  it('shows the latest published article in local preview when the backend is not configured', async () => {
    vi.stubEnv('API_BASE_URL', '');
    try {
      const { posts, ok } = await listPosts();
      expect(ok).toBe(true);
      expect(posts[0]).toMatchObject({ title: 'On arrival: show your QR code to the Starter', previewOnly: true });
      expect((await getPost(posts[0].id))?.body).toContain('show your payment confirmation QR code');
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it('does not show preview articles when a configured backend is unavailable', async () => {
    vi.stubEnv('API_BASE_URL', 'http://api.test/api/v1');
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down'); }));
    try {
      expect(await listPosts()).toEqual({ posts: [], ok: false });
      expect(await getPost('3c0352a4-6555-4870-9c10-a260bb99354f')).toBeNull();
    } finally {
      vi.unstubAllEnvs();
      vi.unstubAllGlobals();
    }
  });
});

describe('plans from the admin', () => {
  it('maps fees, months and benefits', () => {
    const p = mapPlan({ id: 'p', plan_name: 'Family', description: 'Up to four', final_price: '1500000.00', duration_months: 12, benefits: ['Play', '', 7] });
    expect(p).toMatchObject({ id: 'p', name: 'Family', price: 1500000, months: 12, benefits: ['Play'] });
    expect(naira(1500000)).toBe('₦1,500,000');
    expect(per(12)).toBe('per year');
    expect(per(6)).toBe('per 6 months');
    expect(mapPlan({ id: 'q', plan_name: 'X' })?.price).toBeNull();
  });

  it('shows the published reference plans for local preview only when no backend is configured', async () => {
    vi.stubEnv('API_BASE_URL', '');
    try {
      const plans = await getPlans();
      expect(plans?.map((p) => [p.name, p.price])).toEqual([
        ['Corporate Membership', 7_000_000],
        ['Family Membership', 1_500_000],
        ['Individual Female Membership', 800_000],
        ['Individual Male Membership', 1_000_000],
        ['Junior Membership', 100_000],
      ]);
      expect(plans?.every((p) => p.previewOnly)).toBe(true);
    } finally {
      vi.unstubAllEnvs();
    }
  });

  it('does not use preview plans when a configured backend is unavailable', async () => {
    vi.stubEnv('API_BASE_URL', 'http://api.test/api/v1');
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down'); }));
    try {
      expect(await getPlans()).toBeNull();
    } finally {
      vi.unstubAllEnvs();
      vi.unstubAllGlobals();
    }
  });
});

describe('tournaments from the admin', () => {
  const board = (status: string, entries: unknown[]) => ({ tournament: { id: 't1', name: 'Captain’s Prize', status }, rounds: [{ round_number: 1, is_complete: false }], entries });
  const entry = (pos: string, name: string, toPar: string, thru: string, has = true) => ({ position_label: pos, player: { display_name: name }, to_par_label: toPar, thru, has_score: has });

  it('reads the status words that mean in progress', () => {
    expect(['in_progress', 'In Progress', 'live', 'ongoing'].every(isLive)).toBe(true);
    expect(['completed', 'upcoming', 'draft'].some(isLive)).toBe(false);
  });
  it('maps ranked entries', () => {
    const b = mapBoard(board('in_progress', [entry('1', 'Ada', '-3', '12'), entry('T2', 'Bola', 'E', 'F')]));
    expect(b?.entries.map((e) => [e.pos, e.name, e.toPar, e.thru])).toEqual([['1', 'Ada', '-3', '12'], ['T2', 'Bola', 'E', 'F']]);
  });

  describe('live board', () => {
    beforeEach(() => vi.stubEnv('API_BASE_URL', 'http://api.test/api/v1'));
    afterEach(() => { vi.unstubAllEnvs(); vi.restoreAllMocks(); });
    it('shows the live tournament first, top three with scores only', async () => {
      vi.stubGlobal('fetch', vi.fn(async (u: string) => {
        if (u.endsWith('/scoreboards/all/')) return ok([{ tournament_id: 'old', name: 'Old', status: 'completed', start_date: '2026-01-01' }, { tournament_id: 't1', name: 'Captain’s Prize', status: 'in_progress', start_date: '2026-11-08' }]);
        if (u.includes('/t1/scoreboard/')) return ok(board('in_progress', [entry('1', 'Ada', '-3', '12'), entry('2', 'Bola', '-1', '10'), entry('3', 'Chi', 'E', '9'), entry('4', 'Dee', '+2', '8'), entry('-', 'Eve', '–', '0', false)]));
        return new Response('nope', { status: 404 });
      }));
      const b = await liveBoard();
      expect(b.tournament).toMatchObject({ id: 't1', live: true });
      expect(b.top.map((r) => r.name)).toEqual(['Ada', 'Bola', 'Chi']);
    });
    it('is empty, never an error, when the backend is down', async () => {
      vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down'); }));
      const b = await liveBoard();
      expect(b.tournament).toBeNull();
      expect(b.top).toEqual([]);
    });
  });
});

describe('CMS password from the admin', () => {
  beforeEach(() => {
    vi.stubEnv('API_BASE_URL', 'http://api.test/api/v1');
    vi.stubEnv('WEBSITE_SITE_KEY', 'site-key');
    vi.stubEnv('CMS_PASSWORD', 'bootstrap-pass');
    vi.stubEnv('NODE_ENV', 'test');
  });
  afterEach(() => vi.unstubAllEnvs());
  const reply = (body: unknown, status = 200) => (async () => new Response(JSON.stringify(body), { status })) as unknown as typeof fetch;

  it('sends the site key and trusts only the admin once a password is set there', async () => {
    const spy = vi.fn(reply({ data: { ok: false, configured: true } }));
    expect(await verifyCmsPassword('bootstrap-pass', spy as unknown as typeof fetch)).toEqual({ ok: false, source: 'admin' });
    const [, init] = spy.mock.calls[0] as unknown as [string, RequestInit];
    expect((init.headers as Record<string, string>)['x-site-key']).toBe('site-key');
    expect(await verifyCmsPassword('right', reply({ data: { ok: true, configured: true } }))).toEqual({ ok: true, source: 'admin' });
  });
  it('accepts the bootstrap password only while the admin has none', async () => {
    expect((await verifyCmsPassword('bootstrap-pass', reply({ data: { ok: false, configured: false } }))).ok).toBe(true);
    expect((await verifyCmsPassword('other', reply({ data: { ok: false, configured: false } }))).ok).toBe(false);
  });
  it('denies everyone when the admin cannot be reached or errors', async () => {
    const down = (async () => { throw new Error('down'); }) as unknown as typeof fetch;
    expect(await verifyCmsPassword('bootstrap-pass', down)).toEqual({ ok: false, source: 'denied' });
    expect((await verifyCmsPassword('bootstrap-pass', reply({ message: 'x' }, 500))).ok).toBe(false);
    expect((await verifyCmsPassword('bootstrap-pass', reply({ unexpected: true }))).ok).toBe(false);
  });
  it('uses CMS_PASSWORD alone when no backend is set up (local development)', async () => {
    vi.stubEnv('API_BASE_URL', '');
    expect((await verifyCmsPassword('bootstrap-pass')).ok).toBe(true);
    expect((await verifyCmsPassword('nope')).ok).toBe(false);
  });
});
