import { describe, expect, it } from 'vitest';
import { KEYS, NEWS_SNOOZE_MS, afterApp, afterNewsDismiss, afterSubscribed, initialStage, newsEligible, resetPopups, validEmail, type Env, type KV } from '@/lib/popup-logic';

const mem = (): KV & { data: Record<string, string> } => {
  const data: Record<string, string> = {};
  return { data, getItem: (k) => data[k] ?? null, setItem: (k, v) => void (data[k] = v), removeItem: (k) => void delete data[k] };
};
const env = (over: Partial<Env> = {}): Env => ({ enabled: true, pathname: '/', session: mem(), local: mem(), now: 1_700_000_000_000, ...over });

describe('popup sequence', () => {
  it('first load of a session opens the app popup', () => {
    expect(initialStage(env())).toBe('app');
  });
  it('closing the app popup then offers the club-news sign-up', () => {
    const e = env();
    expect(afterApp(e)).toBe('news');
    expect(e.session.getItem(KEYS.appSeen)).toBe('1');
  });
  it('does not repeat in the same session', () => {
    const e = env();
    afterApp(e);
    expect(initialStage(e)).toBe('none');
  });
  it('never opens in the CMS or when disabled', () => {
    expect(initialStage(env({ pathname: '/cms/pages' }))).toBe('none');
    expect(initialStage(env({ enabled: false }))).toBe('none');
    expect(newsEligible(env({ pathname: '/cms' }))).toBe(false);
  });
  it('remembers a dismissed sign-up for a week, then asks again', () => {
    const e = env();
    afterNewsDismiss(e);
    expect(newsEligible({ ...e, session: mem() })).toBe(false);
    expect(newsEligible({ ...e, session: mem(), now: e.now + NEWS_SNOOZE_MS + 1 })).toBe(true);
  });
  it('never asks a subscriber again', () => {
    const e = env();
    expect(afterSubscribed(e)).toBe('success');
    expect(afterApp({ ...e, session: mem() })).toBe('none');
  });
  it('survives storage that throws', () => {
    const boom: KV = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); }, removeItem: () => {} };
    const e = env({ session: boom, local: boom });
    expect(initialStage(e)).toBe('app');
    expect(afterApp(e)).toBe('news');
  });
  it('can be reset for a preview', () => {
    const e = env();
    afterApp(e);
    afterSubscribed(e);
    resetPopups(e);
    expect(initialStage(e)).toBe('app');
    expect(newsEligible(e)).toBe(true);
  });
});

describe('email check', () => {
  it('accepts plain addresses and rejects incomplete ones', () => {
    expect(validEmail('name@example.com')).toBe(true);
    expect(validEmail(' name@example.co ')).toBe(true);
    for (const bad of ['', 'name', 'name@example', 'name@', '@example.com', 'a b@c.com']) expect(validEmail(bad)).toBe(false);
  });
});
