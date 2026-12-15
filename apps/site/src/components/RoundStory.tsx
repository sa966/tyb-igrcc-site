'use client';
import { useEffect, useRef, useState } from 'react';
import HolePlan from './HolePlan';
import { LinkArrow } from './ui';
import type { holeKinds } from '@/lib/schema';

type Chapter = { no: number; title: string; line: string; kind: (typeof holeKinds)[number]; photo: string; par: number | null; men: number | null; ladies: number | null; index: number | null };
type Link = { label: string; href: string };

type Props = {
  eyebrow: string;
  heading: string;
  intro: string;
  courseLink: Link;
  outLabel: string;
  inLabel: string;
  chapters: Chapter[];
  /** Server-rendered photographs, keyed by media id. */
  photos: Record<string, React.ReactNode>;
  /** Seconds each hole shows before auto-advancing (from the CMS). */
  stepSeconds?: number;
};

const DEFAULT_STEP_MS = 5000;

/** One screen: previous and next buttons walk the round hole by hole, and it plays on by itself (speed set in the CMS, 5s by default), looping. */
export default function RoundStory({ eyebrow, heading, intro, courseLink, outLabel, inLabel, chapters, photos, stepSeconds }: Props) {
  const stepMs = Math.max(1000, Math.round((stepSeconds ?? 5) * 1000)) || DEFAULT_STEP_MS;
  const ref = useRef<HTMLElement | null>(null);
  const [idx, setIdx] = useState(0);
  const [visible, setVisible] = useState(false);
  const [hover, setHover] = useState(false);
  const [paused, setPaused] = useState(false);
  const [reduced, setReduced] = useState(false);
  const [canHover, setCanHover] = useState(false);
  const n = chapters.length;

  useEffect(() => {
    setReduced(window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    // Only a real mouse should pause on hover; on touch, onMouseEnter fires on
    // tap and never clears, which would wrongly freeze the auto-advance.
    setCanHover(window.matchMedia('(hover: hover) and (pointer: fine)').matches);
    const el = ref.current;
    if (!el || typeof IntersectionObserver === 'undefined') return;
    // The section is a full-viewport sticky scene; mark it visible whenever it
    // meaningfully fills the viewport (rootMargin band), not by a fixed ratio
    // that a tall element can't reach on short screens.
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { rootMargin: '-30% 0px -30% 0px', threshold: 0 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const playing = visible && !(canHover && hover) && !paused && !reduced;
  // A fresh wait after every change, whether it came from the timer or a button.
  useEffect(() => {
    if (!playing) return;
    const t = window.setTimeout(() => setIdx((i) => (i + 1) % n), stepMs);
    return () => window.clearTimeout(t);
  }, [playing, idx, n, stepMs]);

  const go = (i: number) => setIdx(((i % n) + n) % n);
  const ch = chapters[idx];
  const nine = ch.no <= 9 ? outLabel : inLabel;
  const ids = Object.keys(photos);

  return (
    <section ref={ref} className="round" id="round" aria-labelledby="round-h" onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <div className="round-stick">
        <div className="round-bg" aria-hidden="true">
          {ids.map((id) => (
            <div key={id} className={`round-photo ${ch.photo === id ? 'on' : ''}`}>
              {photos[id]}
            </div>
          ))}
          <span className="round-veil" />
        </div>

        <div className="wrap round-in">
          <header className="round-head">
            {eyebrow && <p className="mono round-eyebrow">{eyebrow}</p>}
            <h2 id="round-h" className="round-title">{heading}</h2>
            <p className="round-intro">{intro}</p>
            <p className="round-course-link"><LinkArrow to={courseLink} /></p>
          </header>

          <div className="round-stage" role="group" aria-roledescription="carousel" aria-label="The eighteen holes" aria-live={playing ? 'off' : 'polite'}>
            <div className="round-copy" key={ch.no}>
              <span className="round-no">{String(ch.no).padStart(2, '0')}</span>
              {ch.title && <h3>{ch.title}</h3>}
              {ch.line && <p>{ch.line}</p>}
              <dl className="round-stats">
                {[['Par', ch.par, ''], ['Men', ch.men, ' m'], ['Ladies', ch.ladies, ' m'], ['Index', ch.index, '']].map(([k, v, u]) => (
                  <div key={String(k)}>
                    <dt>{k}</dt>
                    <dd>{v === null ? '–' : `${v}${u}`}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div className="round-card" key={`c${ch.no}`} aria-hidden="true">
              <HolePlan kind={ch.kind} no={ch.no} flip={ch.no % 2 === 0} />
            </div>
          </div>

          <div className="round-rail">
            <div className="round-bar">
              <span className="mono round-nine">{nine} · Hole {ch.no} of {n}</span>
              <div className="round-ctrl">
                <button type="button" className="rc rc-nav" onClick={() => go(idx - 1)} aria-label="Previous hole">
                  <svg viewBox="0 0 20 20" width="16" height="16" fill="none" aria-hidden="true"><path d="M12 4 6 10l6 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  <span>Previous hole</span>
                </button>
                <button type="button" className="rc" onClick={() => setPaused((v) => !v)} aria-label={paused ? 'Play the tour' : 'Pause the tour'} aria-pressed={paused}>
                  {paused ? (
                    <svg viewBox="0 0 20 20" width="14" height="14" aria-hidden="true"><path d="M6 3.5v13l11-6.5Z" fill="currentColor" /></svg>
                  ) : (
                    <svg viewBox="0 0 20 20" width="14" height="14" aria-hidden="true"><path d="M5.5 3.5h3.5v13H5.5zM11 3.5h3.5v13H11z" fill="currentColor" /></svg>
                  )}
                </button>
                <button type="button" className="rc rc-nav" onClick={() => go(idx + 1)} aria-label="Next hole">
                  <svg viewBox="0 0 20 20" width="16" height="16" fill="none" aria-hidden="true"><path d="m8 4 6 6-6 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  <span>Next hole</span>
                </button>
              </div>
            </div>
            <div className="rail-track">
              <i className="rail-fill" style={{ width: `${(idx / (n - 1)) * 100}%` }} />
              {playing && <i key={idx} className="rail-timer" style={{ left: `${(idx / (n - 1)) * 100}%`, width: `${(1 / (n - 1)) * 100}%`, animationDuration: `${stepMs}ms` }} />}
              {chapters.map((c, i) => (
                <button type="button" key={c.no} className={`rail-tick ${i <= idx ? 'done' : ''} ${i === idx ? 'now' : ''}`} style={{ left: `${(i / (n - 1)) * 100}%` }} onClick={() => go(i)} aria-label={`Hole ${c.no}${c.title ? `, ${c.title}` : ''}`} aria-current={i === idx ? 'true' : undefined} />
              ))}
              <span className="rail-ball" style={{ left: `${(idx / (n - 1)) * 100}%` }} />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
