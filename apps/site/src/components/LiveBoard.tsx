'use client';
import { useEffect, useState } from 'react';
import type { LiveBoard as Board } from '@/lib/tournaments';

type Copy = { cardLabel: string; liveLabel: string; finalLabel: string; thruLabel: string; emptyText: string; openLabel: string };

/** The home page's scoreboard card: the real tournament, refreshed every ten seconds while the tab is open. */
export default function LiveBoard({ initial, copy, href }: { initial: Board; copy: Copy; href: string }) {
  const [board, setBoard] = useState(initial);
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      if (document.hidden) return;
      try {
        const r = await fetch('/api/live/scoreboard', { cache: 'no-store' });
        if (r.ok && !stop) setBoard((await r.json()) as Board);
      } catch {}
    };
    const t = window.setInterval(tick, 10000);
    return () => {
      stop = true;
      window.clearInterval(t);
    };
  }, []);
  const t = board.tournament;
  const external = /^https?:\/\//.test(href);
  return (
    <div className="board" aria-live="polite">
      <div className="board-head">
        <span className="mono">{copy.cardLabel}</span>
        {t && (
          <span className="mono">
            {t.live ? (
              <>
                <i className="live-dot" aria-hidden="true" /> {copy.liveLabel}
              </>
            ) : (
              copy.finalLabel
            )}
          </span>
        )}
      </div>
      {t && board.top.length > 0 ? (
        <>
          <ol>
            {board.top.map((r) => (
              <li key={`${r.pos}-${r.name}`}>
                <span className="pos">{r.pos}</span>
                <b>{r.name}</b>
                <span className="score">
                  {r.toPar} · {r.thru === 'F' ? 'F' : `${copy.thruLabel} ${r.thru}`}
                </span>
              </li>
            ))}
          </ol>
          <p className="small">
            {t.name}.{' '}
            <a href={href} className="link" {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
              {copy.openLabel}
            </a>
          </p>
        </>
      ) : (
        <p className="small" style={{ margin: '12px 0 0' }}>
          {t ? `${t.name}. ` : ''}
          {copy.emptyText}{' '}
          <a href={href} className="link" {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
            {copy.openLabel}
          </a>
        </p>
      )}
    </div>
  );
}
