// Signs in to the CMS (dev password from .env.local) and captures its screens.
import { chromium } from 'playwright';
import fs from 'node:fs';
const base = process.argv[2] || 'http://localhost:3100';
const env = fs.existsSync(new URL('../.env.local', import.meta.url)) ? fs.readFileSync(new URL('../.env.local', import.meta.url), 'utf8') : '';
const pw = process.env.CMS_PASSWORD || /CMS_PASSWORD=(.*)/.exec(env)?.[1]?.trim();
const out = new URL('../.run/shots/', import.meta.url).pathname;
const b = await chromium.launch();
for (const [tag, vp] of [['d', { width: 1440, height: 900 }], ['m', { width: 390, height: 844 }]]) {
  const ctx = await b.newContext({ viewport: vp });
  const p = await ctx.newPage();
  const errs = [];
  p.on('console', (m) => m.type() === 'error' && errs.push(m.text()));
  p.on('pageerror', (e) => errs.push(String(e)));
  await p.goto(base + '/cms');
  await p.waitForURL('**/cms/login');
  await p.fill('#pw', pw);
  await p.click('button[type=submit]');
  await p.waitForURL((u) => u.pathname === '/cms');
  const pages = [['dashboard', '/cms'], ['pages', '/cms/pages'], ['page-editor', '/cms/pages/home'], ['page-editor-course', '/cms/pages/course'], ['media', '/cms/media'], ['managed', '/cms/managed'], ['tee-sheet', '/cms/tee-sheet'], ['subscribers', '/cms/subscribers'], ['navigation', '/cms/navigation'], ['brand', '/cms/brand'], ['users', '/cms/users']];
  for (const [n, u] of pages) {
    await p.goto(base + u);
    await p.waitForTimeout(n.startsWith('page-editor') ? 2500 : 900);
    await p.screenshot({ path: `${out}cms-${n}-${tag}.png`, fullPage: tag === 'd' });
  }
  if (errs.length) console.log(tag, 'console errors:', [...new Set(errs)].slice(0, 6));
  await ctx.close();
}
await b.close();
