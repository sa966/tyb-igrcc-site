import { beforeAll, describe, expect, it, vi } from 'vitest';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

let dir: string;
let store: typeof import('@/lib/store');

beforeAll(async () => {
  dir = await fs.mkdtemp(path.join(os.tmpdir(), 'tyb-store-'));
  vi.stubEnv('DATA_DIR', dir);
  vi.resetModules();
  store = await import('@/lib/store');
});

describe('submissions store', () => {
  it('starts from clearly marked sample rows when the file does not exist', async () => {
    const s = await store.getSubmissions();
    expect(s.subscribers.every((x) => x.sample)).toBe(true);
  });
  it('refuses to overwrite a damaged file with sample rows', async () => {
    const file = path.join(dir, 'submissions.json');
    const damaged = '{"tee": [ {"name": "Real Person"';
    await fs.writeFile(file, damaged);
    await expect(store.mutateSubs((s) => s.subscribers.push({ id: 'x', email: 'a@b.org', interests: [], at: '' }))).rejects.toThrow();
    expect(await fs.readFile(file, 'utf8')).toBe(damaged);
  });
});
