import { describe, expect, it } from 'vitest';
import { clientIp, rateLimited } from '@/lib/limit';
import { contentSchema } from '@/lib/schema';
import { seedContent } from '@/lib/seed';

const req = (h: Record<string, string>) => new Request('http://x.test/', { headers: h });

describe('rate limiter', () => {
  it('allows the limit then refuses, and recovers after the window', () => {
    const k = 'test:a';
    const t = 1_000_000;
    for (let i = 0; i < 3; i++) expect(rateLimited(k, 3, 1000, t + i)).toBe(false);
    expect(rateLimited(k, 3, 1000, t + 4)).toBe(true);
    expect(rateLimited(k, 3, 1000, t + 5000)).toBe(false);
  });
  it('keeps keys apart', () => {
    for (let i = 0; i < 5; i++) rateLimited('test:b', 2, 1000, 10 + i);
    expect(rateLimited('test:c', 2, 1000, 20)).toBe(false);
  });
});

describe('client address', () => {
  it('trusts the last forwarded entry (the proxy), not a client-supplied first one', () => {
    expect(clientIp(req({ 'x-forwarded-for': '6.6.6.6, 203.0.113.9' }))).toBe('203.0.113.9');
    expect(clientIp(req({ 'x-forwarded-for': '203.0.113.9' }))).toBe('203.0.113.9');
  });
  it('falls back to x-real-ip then local', () => {
    expect(clientIp(req({ 'x-real-ip': '198.51.100.4' }))).toBe('198.51.100.4');
    expect(clientIp(req({}))).toBe('local');
  });
});

describe('link fields', () => {
  const withNav = (href: string) => ({ ...seedContent(), nav: [{ label: 'x', href, show: true }] });
  it('accepts paths, anchors, https, mailto and tel', () => {
    for (const h of ['/book', '#apply', '/membership#apply', 'https://example.org/x', 'mailto:a@b.org', 'tel:+2348000000000'])
      expect(contentSchema.safeParse(withNav(h)).success, h).toBe(true);
  });
  it('rejects script and data URLs', () => {
    for (const h of ['javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,<b>', 'vbscript:x', '//evil.test'])
      expect(contentSchema.safeParse(withNav(h)).success, h).toBe(false);
  });
});
