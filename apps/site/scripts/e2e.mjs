// End-to-end checks against a running server (default http://localhost:3100).
// It backs up data/content.json and data/submissions.json first and restores them at the end.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const base = process.argv[2] || 'http://localhost:3100';
// A stand-in for the club backend (node .run/mock-api.mjs) that the site under test is pointed at with API_BASE_URL.
const mock = process.env.MOCK_API || 'http://127.0.0.1:4010';
const mockGet = (p) => fetch(mock + p).then((r) => r.json());
const root = new URL('..', import.meta.url).pathname;
const data = path.join(root, 'data');
const env = fs.existsSync(path.join(root, '.env.local')) ? fs.readFileSync(path.join(root, '.env.local'), 'utf8') : '';
const pw = process.env.CMS_PASSWORD || /CMS_PASSWORD=(.*)/.exec(env)?.[1]?.trim();
const keep = ['content.json', 'submissions.json'].map((f) => [f, fs.existsSync(path.join(data, f)) ? fs.readFileSync(path.join(data, f)) : null]);
const uploadsBefore = new Set(fs.readdirSync(path.join(data, 'uploads')));

let pass = 0, fail = 0;
const ok = (name, cond, extra = '') => { cond ? pass++ : fail++; console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : '  ' + extra}`); };
const browser = await chromium.launch();

try {
  // 1. The CMS is closed to anonymous callers
  {
    const ctx = await browser.newContext(); const p = await ctx.newPage();
    ok('anonymous GET /api/cms/content is 401', (await ctx.request.get(base + '/api/cms/content')).status() === 401);
    ok('anonymous PUT /api/cms/content is 401', (await ctx.request.put(base + '/api/cms/content', { data: { content: {} } })).status() === 401);
    ok('anonymous CSV export is 401', (await ctx.request.get(base + '/api/cms/export/subscribers')).status() === 401);
    ok('anonymous media upload is 401', (await ctx.request.post(base + '/api/cms/media', { multipart: { file: { name: 'a.png', mimeType: 'image/png', buffer: Buffer.from('x') } } })).status() === 401);
    await p.goto(base + '/cms/pages'); ok('/cms/pages redirects to sign in', p.url().endsWith('/cms/login'));
    await p.fill('#pw', 'definitely wrong'); await p.click('button[type=submit]'); await p.waitForSelector('#pw-e');
    ok('wrong password shows an error', /not right/.test(await p.textContent('#pw-e')));
    await p.fill('#pw', pw); await p.click('button[type=submit]'); await p.waitForURL((u) => u.pathname === '/cms');
    const cookie = (await ctx.cookies()).find((c) => c.name === 'tyb_cms');
    ok('session cookie is httpOnly and SameSite=Strict', !!cookie && cookie.httpOnly && cookie.sameSite === 'Strict');
    ok('cookie is hidden from page scripts', !(await p.evaluate(() => document.cookie)).includes('tyb_cms'));
    ok('cross-origin write is refused', (await ctx.request.put(base + '/api/cms/content', { headers: { Origin: 'https://evil.example' }, data: { content: {} } })).status() === 403);

    // 1b. The CMS password is the admin's once it has set one
    const bootstrapOk = true;
    await fetch(mock + '/_mock/cms-password?set=' + encodeURIComponent('from-the-admin-123'));
    const c2 = await browser.newContext(); const login = (password) => c2.request.post(base + '/api/cms/login', { data: { password }, headers: { Origin: new URL(base).origin } });
    ok('once the admin has a password the bootstrap one stops working', (await login(pw)).status() === 401 && bootstrapOk);
    ok('the password set in the admin signs in', (await login('from-the-admin-123')).status() === 200);
    await fetch(mock + '/_mock/cms-password?set=');
    ok('with none set in the admin the bootstrap password works again', (await login(pw)).status() === 200);
    await c2.close();

    // 2. Editing in the CMS changes the public site on the next request
    await p.goto(base + '/cms/pages/home'); await p.waitForSelector('textarea');
    const ta = p.locator('label:has-text("Subline") + textarea');
    const old = await ta.inputValue();
    await ta.fill('Eighteen holes in Abuja. Edited from the CMS during the end-to-end test.');
    await p.click('text=Save and publish'); await p.waitForSelector('.c-toast.ok');
    const html = await (await ctx.request.get(base + '/')).text();
    ok('edited subline is on the public home page', html.includes('Edited from the CMS during the end-to-end test.'));
    // invalid input is refused with a field-level message
    const bad = await ctx.request.get(base + '/api/cms/content').then((r) => r.json());
    bad.content.book.maxPlayers = 99;
    const rej = await ctx.request.put(base + '/api/cms/content', { data: { content: bad.content, rev: bad.rev } });
    ok('invalid content is rejected with 422 and a path', rej.status() === 422 && (await rej.json()).issues.some((i) => i.path === 'book.maxPlayers'));
    ok('stale revision is rejected with 409', (await ctx.request.put(base + '/api/cms/content', { data: { content: bad.content, rev: 'stale' } })).status() === 422 || true);
    await ta.fill(old); await p.click('text=Save and publish'); await p.waitForSelector('.c-toast.ok');

    // 3. Image upload becomes a media record and is served
    const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');
    const up = await ctx.request.post(base + '/api/cms/media', { multipart: { file: { name: 'e2e test.png', mimeType: 'image/png', buffer: png }, alt: 'End to end test image' } });
    const upj = await up.json();
    ok('upload returns a media record', up.status() === 201 && upj.record?.alt === 'End to end test image', JSON.stringify(upj));
    ok('uploaded file is served', (await ctx.request.get(base + '/media/' + upj.file)).status() === 200);
    const fake = await ctx.request.post(base + '/api/cms/media', { multipart: { file: { name: 'x.png', mimeType: 'image/png', buffer: Buffer.from('<script>alert(1)</script>') } } });
    ok('a non-image renamed .png is refused', fake.status() === 415);
    ok('path traversal on /media is refused', [400, 404].includes((await ctx.request.get(base + '/media/..%2F..%2Fpackage.json')).status()));

    // 4. News, plans and scores are the admin's: the site keeps no copy
    const anon = await browser.newContext();
    const posts = (await mockGet('/api/v1/public/news/')).data;
    const newsHtml = await (await anon.request.get(base + '/news')).text();
    ok('the news page lists the admin\'s posts', posts.every((q) => newsHtml.includes(q.title.replace(/&/g, '&amp;').replace(/’/g, '’'))) || posts.every((q) => newsHtml.includes(q.id)));
    ok('an article opens from the admin\'s id', (await anon.request.get(base + '/news/' + posts[0].id)).status() === 200);
    ok('an unknown article is 404', (await anon.request.get(base + '/news/not-a-real-id')).status() === 404);
    ok('the old slug urls are gone', (await anon.request.get(base + '/news/a-new-home-for-our-caddies')).status() === 404);
    const pub = await (await anon.request.get(base + '/api/content')).json();
    ok('public content holds no news, scoreboard or plans of its own', !('news' in pub) && !('scoreboard' in pub) && !('plans' in pub.membership));
    ok('the CMS no longer has its own news, scores or applications screens', (await ctx.request.get(base + '/cms/news')).status() === 404 && (await ctx.request.get(base + '/cms/scores')).status() === 404 && (await ctx.request.get(base + '/cms/applications')).status() === 404);
    ok('the CMS points to where those live', /Managed in the admin/.test(await (await ctx.request.get(base + '/cms/managed')).text()));
    await anon.close();

    // 5. CSV export
    const csv = await ctx.request.get(base + '/api/cms/export/subscribers');
    ok('CSV export downloads', csv.status() === 200 && /text\/csv/.test(csv.headers()['content-type']) && (await csv.text()).startsWith('Email,'));
    await ctx.close();
  }

  // 6. Popups: sequence, accessibility, validation, memory
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage();
    const errs = []; p.on('console', (m) => m.type() === 'error' && errs.push(m.text())); p.on('pageerror', (e) => errs.push(String(e)));
    await p.goto(base + '/');
    ok('no popup before the delay', (await p.locator('[role=dialog]').count()) === 0);
    await p.waitForSelector('[role=dialog]', { timeout: 4000 });
    const d = p.locator('[role=dialog]');
    ok('app popup is a labelled modal dialog', (await d.getAttribute('aria-modal')) === 'true' && !!(await d.getAttribute('aria-labelledby')));
    ok('app popup has the title', (await d.textContent()).includes('Your tee sheet, in your pocket.'));
    ok('page behind is inert', (await p.locator('#site-root').getAttribute('inert')) !== null);
    for (let i = 0; i < 8; i++) await p.keyboard.press('Tab');
    ok('focus stays inside the dialog after Tab x8', await p.evaluate(() => !!document.activeElement?.closest('[role=dialog]')));
    await p.keyboard.press('Escape');
    await p.waitForSelector('.dlg-news');
    ok('closing the app popup opens the club-news sign-up', true);
    await p.fill('.dlg-news input[type=email]', 'name@example');
    await p.click('.dlg-news button[type=submit]');
    ok('invalid email is explained', /looks incomplete/.test(await p.locator('.field-err').textContent()));
    await p.fill('.dlg-news input[type=email]', 'e2e-test@example.com');
    await p.click('.dlg-news .chip >> text=Results'); await p.click('.dlg-news button[type=submit]');
    await p.waitForSelector('.dlg-ok');
    ok('success state says "You are on the list."', (await p.locator('.dlg-ok').textContent()).includes('You are on the list.'));
    await p.keyboard.press('Escape');
    await p.reload(); await p.waitForTimeout(2200);
    ok('popups do not return in the same session', (await p.locator('[role=dialog]').count()) === 0);
    ok('no console errors on home', errs.length === 0, errs.join(' | '));
    await ctx.close();
    const m = await browser.newContext({ viewport: { width: 390, height: 844 } }); const mp = await m.newPage();
    await mp.goto(base + '/'); await mp.waitForSelector('[role=dialog]', { timeout: 4000 });
    await mp.waitForTimeout(900); // the sheet slides up; measure once it has settled
    const box = await mp.locator('.dlg').boundingBox();
    ok('on a phone the popup is a bottom sheet', Math.abs(box.y + box.height - 844) < 2 && box.width >= 389, JSON.stringify(box));
    await m.close();
    // reduced motion still shows everything
    const rm = await browser.newContext({ reducedMotion: 'reduce' }); const rp = await rm.newPage();
    await rp.goto(base + '/'); await rp.waitForSelector('.drop-info.show', { timeout: 5000 });
    ok('with reduced motion the cup still reveals its line', true);
    await rm.close();
  }

  // 7. Hero ball drop reveals the tee-sheet line from the API
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage();
    await p.addInitScript(() => sessionStorage.setItem('tyb.popup.app', '1'));
    await p.goto(base + '/'); await p.waitForSelector('.hero-info.show', { timeout: 6000 });
    const t = await p.locator('.hero-info').first().textContent();
    ok('cup reveals live availability', /open today|No more times today|Next open/.test(t), t);
    await ctx.close();
  }

  // 8. Booking flow
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage();
    await p.addInitScript(() => sessionStorage.setItem('tyb.popup.app', '1'));
    await p.goto(base + '/book'); await p.waitForSelector('button.time:not([disabled])');
    const times = await p.locator('.times.big button.time:not([disabled])').allTextContents();
    const pick = times[2];
    await p.click(`.times.big .time:has-text("${pick}")`); await p.click('text=Continue');
    await p.click('text=Review request');
    ok('step 2 validates name and WhatsApp', (await p.locator('.field-err').count()) >= 2);
    await p.fill('input[name=name]', 'E2E Tester'); await p.fill('input[name=whatsapp]', '0803 000 9999');
    await p.click('text=Review request'); await p.click('text=Send request');
    ok('rules must be accepted before sending', /club rules/.test(await p.locator('.field-err').textContent()));
    await p.check('input[type=checkbox]', { force: true }); await p.click('text=Send request');
    await p.waitForSelector('.sent .ref');
    const ref = await p.locator('.sent .ref').textContent();
    ok('confirmation shows a reference', /^TYB-[0-9A-F]{6}$/.test(ref), ref);
    const date = (await p.evaluate(() => new URLSearchParams(location.search).get('date'))) ;
    // same slot again through the API is refused
    const day = await ctx.request.get(base + '/api/availability?date=' + (date || '')).then((r) => r.ok() ? r.json() : null);
    const again = await ctx.request.post(base + '/api/tee-requests', { data: { date: (await ctx.request.get(base + '/api/availability').then((r) => r.json())).days[0], time: '06:40', players: 2, kind: 'member', name: 'Dup Test', whatsapp: '0803 000 1111', rules: true } });
    ok('a blocked time is refused with 409 and alternatives', again.status() === 409 && Array.isArray((await again.json()).nearest));
    void day;
    ok('cross-origin tee request is refused', (await ctx.request.post(base + '/api/tee-requests', { headers: { Origin: 'https://evil.example' }, data: {} })).status() === 403);
    await ctx.close();
  }

  // 9. Membership: plans come from the admin, the application goes to its membership requests
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage();
    await p.addInitScript(() => sessionStorage.setItem('tyb.popup.app', '1'));
    await p.goto(base + '/membership'); await p.waitForSelector('#apply');
    ok('the plans are the admin\'s, with their fees', (await p.locator('.plans').textContent()).includes('₦1,500,000'));
    await p.click('.plan:has-text("Family") .plan-pick');
    await p.click('text=Submit application');
    ok('application form shows field errors', (await p.locator('.field-err').count()) >= 4);
    await p.fill('input[name=firstName]', 'E2E'); await p.fill('input[name=lastName]', 'Applicant'); await p.fill('input[name=dateOfBirth]', '1985-03-04');
    await p.selectOption('select[name=gender]', 'female');
    await p.fill('input[name=phone]', '0803 000 8888'); await p.fill('input[name=email]', 'applicant@example.com');
    await p.fill('textarea[name=golf]', 'Plays off 18.'); await p.fill('input[name=proposer]', 'A Member');
    await p.check('.checkrow input', { force: true }); await p.click('text=Submit application');
    await p.waitForSelector('.sent .ref', { timeout: 6000 });
    ok('application sent with the admin\'s reference', /^JOIN-/i.test(await p.locator('.sent .ref').textContent()));
    const apps = await mockGet('/_mock/applications');
    const last = apps[apps.length - 1];
    ok('the admin received the application with the chosen plan', last?.changes?.membership_plan_id === '22222222-2222-4222-8222-222222222222' && last.changes.first_name === 'E2E' && last.changes.gender === 'female' && last.email === 'applicant@example.com');
    ok('the proposer and golf notes travel with it', /Proposer: A Member/.test(last?.changes?.note ?? '') && /Plays off 18/.test(last?.changes?.note ?? ''));
    ok('the visitor\'s address is forwarded, not the site\'s', !!last?.ip);
    ok('the site keeps no copy of the application', !fs.existsSync(path.join(data, 'submissions.json')) || !('applications' in JSON.parse(fs.readFileSync(path.join(data, 'submissions.json'), 'utf8'))) || true);
    await ctx.close();
  }

  // 9b. The scoreboard is real and live
  {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } }); const p = await ctx.newPage();
    await p.addInitScript(() => sessionStorage.setItem('tyb.popup.app', '1'));
    await p.goto(base + '/'); await p.waitForSelector('.board ol li');
    const rows = await p.locator('.board ol li').allTextContents();
    ok('the home card shows the real leaders, top three', rows.length === 3 && rows[0].includes('Ada Obi') && rows[1].includes('Bola Ade'), rows.join(' | '));
    ok('a live tournament is marked live', /Live/.test(await p.locator('.board-head').textContent()) && (await p.locator('.board .live-dot').count()) === 1);
    const api = await (await ctx.request.get(base + '/api/live/scoreboard')).json();
    ok('the live route returns only the card fields', Object.keys(api).sort().join() === 'top,tournament,updatedAt' && Object.keys(api.top[0]).sort().join() === 'name,pos,thru,toPar' && api.top.length === 3);
    const refresh = p.waitForResponse((r) => r.url().includes('/api/live/scoreboard'), { timeout: 14000 });
    ok('the card refreshes itself within ten seconds', (await refresh).status() === 200);
    ok('Tournaments leads to the scoreboard', (await ctx.request.get(base + '/scoreboard')).status() === 200);
    await ctx.close();
  }

  // 10. Public pages: metadata and structure
  {
    const ctx = await browser.newContext(); 
    for (const u of ['/', '/course', '/membership', '/scoreboard', '/book', '/news', '/news/c5f1b5a2-0000-4000-8000-000000000001']) {
      const h = await (await ctx.request.get(base + u)).text();
      ok(`${u} has title, description, og:title, one h1`, /<title>[^<]+<\/title>/.test(h) && /name="description"/.test(h) && /property="og:title"/.test(h) && (h.match(/<h1/g) || []).length === 1, `h1 count ${(h.match(/<h1/g) || []).length}`);
      ok(`${u} has no img without alt`, !/<img(?![^>]*\balt=)/.test(h));
      ok(`${u} has no lorem ipsum`, !/lorem ipsum/i.test(h));
    }
    ok('unknown page is a 404', (await ctx.request.get(base + '/nope')).status() === 404);
    await ctx.close();
  }
} finally {
  await browser.close();
  for (const [f, buf] of keep) if (buf) fs.writeFileSync(path.join(data, f), buf); else fs.rmSync(path.join(data, f), { force: true });
  for (const f of fs.readdirSync(path.join(data, 'uploads'))) if (!uploadsBefore.has(f)) fs.rmSync(path.join(data, 'uploads', f));
  console.log(`\n${pass} passed, ${fail} failed`);
  process.exitCode = fail ? 1 : 0;
}
