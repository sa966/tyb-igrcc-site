// Screenshots for visual review. Usage: node scripts/shots.mjs [base] [pageName...]
import { chromium } from 'playwright';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const base = process.argv[2] || 'http://localhost:3100';
const only = process.argv.slice(3);
const out = fileURLToPath(new URL('../.run/shots/', import.meta.url));
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
const sizes = { d: { width: 1440, height: 900 }, m: { width: 390, height: 844 } };

async function shoot(name, size, fn, { full = true } = {}) {
  if (only.length && !only.includes(name)) return;
  const ctx = await browser.newContext({ viewport: sizes[size], deviceScaleFactor: 1, reducedMotion: 'no-preference' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(String(e)));
  await fn(page);
  await page.screenshot({ path: `${out}${name}-${size}.png`, fullPage: full });
  if (errors.length) console.log(`console errors on ${name}-${size}:`, errors.slice(0, 5));
  await ctx.close();
}
const noPopup = async (page) => { await page.addInitScript(() => sessionStorage.setItem('tyb.popup.app', '1')); };
const scrollAll = async (page) => { await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { window.scrollTo({ top: y, behavior: 'instant' }); await new Promise((r) => setTimeout(r, 90)); } window.scrollTo({ top: 0, behavior: 'instant' }); }); await page.waitForTimeout(600); };

for (const s of ['d', 'm']) {
  await shoot('home', s, async (p) => { await noPopup(p); await p.goto(base + '/'); await p.waitForTimeout(3200); await scrollAll(p); });
  await shoot('home-hero', s, async (p) => { await noPopup(p); await p.goto(base + '/'); await p.waitForTimeout(3200); }, { full: false });
  await shoot('popup-app', s, async (p) => { await p.goto(base + '/'); await p.waitForTimeout(2600); }, { full: false });
  await shoot('popup-news', s, async (p) => { await p.goto(base + '/'); await p.waitForSelector('.dlg-app'); await p.click('.notnow'); await p.waitForTimeout(800); }, { full: false });
  await shoot('popup-success', s, async (p) => { await p.goto(base + '/'); await p.waitForSelector('.dlg-app'); await p.click('.notnow'); await p.waitForSelector('.dlg-news input[type=email]'); await p.fill('.dlg-news input[type=email]', 'guest@example.com'); await p.click('.dlg-news .chip >> nth=0'); await p.click('.dlg-news button[type=submit]'); await p.waitForSelector('.dlg-ok'); await p.waitForTimeout(700); }, { full: false });
  for (const [n, u] of [['course', '/course'], ['membership', '/membership'], ['scoreboard', '/scoreboard'], ['book', '/book'], ['news', '/news']]) {
    await shoot(n, s, async (p) => { await noPopup(p); await p.goto(base + u); await p.waitForTimeout(1500); await scrollAll(p); });
  }
  await shoot('cms-login', s, async (p) => { await p.goto(base + '/cms/login'); await p.waitForTimeout(600); }, { full: false });
}
await browser.close();
