import { beforeAll, describe, expect, it, vi } from 'vitest';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

let auth: typeof import('@/lib/auth');

beforeAll(async () => {
  vi.stubEnv('DATA_DIR', await fs.mkdtemp(path.join(os.tmpdir(), 'tyb-auth-')));
  vi.stubEnv('CMS_PASSWORD', 'correct horse battery');
  vi.stubEnv('SESSION_SECRET', '');
  vi.resetModules();
  auth = await import('@/lib/auth');
});

describe('cms auth', () => {
  it('accepts only the configured password', () => {
    expect(auth.checkPassword('correct horse battery')).toBe(true);
    expect(auth.checkPassword('correct horse batter')).toBe(false);
    expect(auth.checkPassword('')).toBe(false);
  });
  it('denies everything when CMS_PASSWORD is unset', async () => {
    vi.stubEnv('CMS_PASSWORD', '');
    expect(auth.checkPassword('')).toBe(false);
    expect(auth.checkPassword('anything')).toBe(false);
    vi.stubEnv('CMS_PASSWORD', 'correct horse battery');
  });
  it('refuses the development default password in production', () => {
    vi.stubEnv('CMS_PASSWORD', 'tyb-dev-password');
    expect(auth.checkPassword('tyb-dev-password')).toBe(true);
    vi.stubEnv('NODE_ENV', 'production');
    expect(auth.checkPassword('tyb-dev-password')).toBe(false);
    vi.stubEnv('NODE_ENV', 'test');
    vi.stubEnv('CMS_PASSWORD', 'correct horse battery');
  });
  it('signs and verifies session tokens', () => {
    const t = auth.makeToken();
    expect(auth.verifyToken(t)).toBe(true);
  });
  it('rejects tampered, truncated, empty and expired tokens', () => {
    const t = auth.makeToken(1_000);
    expect(auth.verifyToken(t, 1_000 + 60_000)).toBe(true);
    expect(auth.verifyToken(t, 1_000 + 9 * 3600_000)).toBe(false);
    const [p, s] = t.split('.');
    const forged = Buffer.from(JSON.stringify({ u: 'admin', exp: 9e15 })).toString('base64url');
    expect(auth.verifyToken(`${forged}.${s}`)).toBe(false);
    expect(auth.verifyToken(`${p}.AAAA`)).toBe(false);
    expect(auth.verifyToken(p)).toBe(false);
    expect(auth.verifyToken('')).toBe(false);
    expect(auth.verifyToken(undefined)).toBe(false);
  });
  it('throttles repeated failures', () => {
    for (let i = 0; i < 8; i++) auth.recordFail('1.2.3.4', 5_000);
    expect(auth.throttled('1.2.3.4', 6_000)).toBe(true);
    expect(auth.throttled('1.2.3.4', 5_000 + 11 * 60_000)).toBe(false);
    auth.clearFails('1.2.3.4');
    expect(auth.throttled('1.2.3.4', 6_000)).toBe(false);
  });
});
