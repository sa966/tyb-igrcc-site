import Link from 'next/link';
import { connection } from 'next/server';
import { getSubmissions } from '@/lib/store';

const ago = (iso: string) => {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (m < 2) return 'just now';
  if (m < 60) return `${m} minutes ago`;
  if (m < 60 * 24) return `${Math.round(m / 60)} hours ago`;
  return `${Math.round(m / 1440)} days ago`;
};

export default async function Dashboard() {
  await connection();
  const s = await getSubmissions();
  const newTee = s.tee.filter((t) => t.status === 'new');
  const sample = (a: { sample?: boolean }[]) => a.filter((x) => x.sample).length;
  const tiles: [string, number, string, string][] = [
    ['Tee requests', s.tee.length, `${newTee.length} waiting for you`, '/cms/tee-sheet'],
    ['Newsletter subscribers', s.subscribers.length, `${sample(s.subscribers)} are sample data`, '/cms/subscribers'],
  ];
  const attention: [string, string, string][] = [];
  if (newTee.length) attention.push([`${newTee.length} tee ${newTee.length === 1 ? 'request is' : 'requests are'} waiting`, 'Open the tee sheet', '/cms/tee-sheet']);
  return (
    <>
      <h1 className="c-h1">Welcome back.</h1>
      <p className="c-lead">Here is what needs you today. Club news, tournaments and scores, and membership plans and applications are managed in the admin, and the website shows them live.</p>
      <ul className="c-tiles-stat">
        {tiles.map(([t, n, sub, href]) => (
          <li key={t}>
            <Link href={href} className="c-stat">
              <span className="c-lbl">{t}</span>
              <b>{n}</b>
              <small>{sub}</small>
            </Link>
          </li>
        ))}
        <li>
          <Link href="/cms/managed" className="c-stat">
            <span className="c-lbl">Managed in the admin</span>
            <b>→</b>
            <small>News, scores, plans, applications</small>
          </Link>
        </li>
      </ul>
      <div className="c-two">
        <section className="c-card" aria-labelledby="att">
          <h2 id="att" className="c-h2">Needs your attention</h2>
          {attention.length === 0 && <p className="c-muted">Nothing is waiting.</p>}
          <ul className="c-rows">
            {attention.map(([a, b, href]) => (
              <li key={a}>
                <div>
                  <b>{a}</b>
                </div>
                <Link href={href} className="c-link">{b}</Link>
              </li>
            ))}
          </ul>
        </section>
        <section className="c-card" aria-labelledby="rec">
          <h2 id="rec" className="c-h2">Recent edits</h2>
          {s.activity.length === 0 && <p className="c-muted">Edits you make will be listed here.</p>}
          <ul className="c-rows">
            {[...s.activity].reverse().slice(0, 6).map((a, i) => (
              <li key={i}>
                <div>
                  <b>{a.what}</b>
                  <small>{ago(a.at)}</small>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <div className="c-quick">
        {[['Edit the homepage', '/cms/pages/home'], ['Open the tee sheet', '/cms/tee-sheet'], ['Media library', '/cms/media']].map(([l, h]) => (
          <Link key={h} href={h} className="c-btn ghost">{l}</Link>
        ))}
      </div>
    </>
  );
}
