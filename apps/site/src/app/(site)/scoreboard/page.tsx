import type { Metadata } from 'next';
import { permanentRedirect } from 'next/navigation';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { backendConfigured } from '@/lib/backend';
import { getBoard, isLive, listTournaments } from '@/lib/tournaments';
import AutoRefresh from '@/components/AutoRefresh';
import PageHead from '@/components/PageHead';

/** The public scoreboard is its own site (scoreboard.<zone>), run from the admin's live data. */
const scoreboardUrl = () => {
  const u = (process.env.SCOREBOARD_URL || '').trim();
  return /^https:\/\//.test(u) ? u : '';
};

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  return { title: `${c.nav.find((n) => n.href === '/scoreboard')?.label ?? 'Tournaments'} · ${c.brand.siteTitle}`, alternates: { canonical: '/scoreboard' } };
}

export default async function ScoreboardPage({ searchParams }: { searchParams: Promise<{ t?: string }> }) {
  await connection();
  const url = scoreboardUrl();
  if (url) permanentRedirect(url);
  // No scoreboard site configured: show the same live data here.
  const c = await getContent();
  const g = c.home.game;
  const localPreview = !backendConfigured();
  const { t } = await searchParams;
  const list = (await listTournaments()) ?? [];
  const pick = list.find((x) => x.id === t) ?? list[0];
  const board = pick ? await getBoard(pick.id) : null;
  const rows = board?.entries ?? [];
  return (
    <main id="main">
      <PageHead eyebrow={g.eyebrow} title={[g.heading, '']} intro={g.intro} solo art={null} />
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          {!pick || !board ? (
            <>
              <p className="empty">{localPreview ? g.previewText : g.emptyText}</p>
              {localPreview && (
                <p className="small" style={{ marginTop: 16, textAlign: 'center' }}>
                  <a className="link" href={g.previewLink.href} target="_blank" rel="noopener noreferrer">
                    {g.previewLink.label} ↗
                  </a>
                </p>
              )}
            </>
          ) : (
            <>
              <AutoRefresh />
              <div className="board">
                <div className="board-head">
                  <span className="mono">{board.name || pick.name}</span>
                  <span className="mono">{isLive(board.status || pick.status) ? g.liveLabel : g.finalLabel}</span>
                </div>
                {rows.length === 0 ? (
                  <p className="small" style={{ margin: '12px 0 0' }}>{g.emptyText}</p>
                ) : (
                  <ol>
                    {rows.map((r) => (
                      <li key={`${r.pos}-${r.name}`}>
                        <span className="pos">{r.pos}</span>
                        <b>{r.name}</b>
                        <span className="score">
                          {r.toPar}
                          {r.thru ? ` · ${r.thru === 'F' ? 'F' : `${g.thruLabel} ${r.thru}`}` : ''}
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
              {list.length > 1 && (
                <ul className="news-grid" style={{ marginTop: 32 }}>
                  {list.map((x) => (
                    <li key={x.id} className="news-card">
                      <a className="link" href={`/scoreboard?t=${encodeURIComponent(x.id)}`}>{x.name}</a>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      </section>
    </main>
  );
}
