'use client';
import Image from 'next/image';
import { useEffect, useState } from 'react';
import Reveal from './Reveal';

export type TributePerson = {
  key: string;
  /** Short label for the roster button. */
  label: string;
  /** Full title shown under the name. */
  role: string;
  name: string;
  /** Resolved photo, or null when the client has not supplied one yet. */
  src: string | null;
  alt: string;
};

type Props = {
  heading: string;
  people: TributePerson[];
  /** Seconds each person stays on screen. */
  hold?: number;
};

/**
 * The club's Life Patron and management. Their portraits crossfade, and the
 * caption and roster buttons follow the same person. Pauses on hover or focus,
 * holds still for reduced motion, and shows the first portrait without JavaScript.
 */
export default function Tribute({ heading, people, hold = 6 }: Props) {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const [still, setStill] = useState(false);

  useEffect(() => {
    setStill(window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }, []);

  useEffect(() => {
    if (people.length < 2 || paused || still) return;
    const timer = setTimeout(() => setActive((i) => (i + 1) % people.length), hold * 1000);
    return () => {
      clearTimeout(timer);
    };
  }, [people.length, paused, still, active, hold]);

  if (people.length === 0) return null;
  const person = people[active];

  const choose = (i: number) => {
    setActive(i);
  };

  return (
    <>
      <Reveal className="tribute-portrait">
        <span className="tribute-ring" aria-hidden="true" />
        <div className="tribute-slides" aria-hidden="true">
          {people.map((p, i) => (
            <div key={p.key} className={`tribute-slide${i === active ? ' is-on' : ''}`}>
              {p.src ? (
                <Image
                  src={p.src}
                  alt=""
                  fill
                  sizes="(max-width: 760px) 78vw, 380px"
                  quality={80}
                  style={{ objectFit: 'cover', objectPosition: 'center 20%' }}
                />
              ) : (
                <span className="tribute-slide-empty">
                  <em>{p.label}</em>
                  <small>Photo to follow</small>
                </span>
              )}
            </div>
          ))}
        </div>
      </Reveal>

      <Reveal delay={100}>
        <div
          className="tribute-copy"
          onMouseEnter={() => setPaused(true)}
          onMouseLeave={() => setPaused(false)}
          onFocusCapture={() => setPaused(true)}
          onBlurCapture={() => setPaused(false)}
        >
          <h2 className="tribute-heading">{heading}</h2>

          <div className="tribute-meta">
            <div key={person.key} className="tribute-meta-in">
              <h3>{person.name}</h3>
              <p className="tribute-role">{person.role}</p>
            </div>
          </div>

          {people.length > 1 && (
            <>
              <button className="tribute-next" type="button" onClick={() => choose((active + 1) % people.length)} aria-label={`Show next profile after ${person.name}`}>
                Next profile
                <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true"><path d="M1 8h13M9 2.5 14.5 8 9 13.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
              </button>
              <div className="tribute-dots" role="group" aria-label="Choose a profile">
                {people.map((p, i) => (
                  <button
                    key={p.key}
                    type="button"
                    aria-pressed={i === active}
                    className={`tribute-dot${i === active ? ' active' : ''}`}
                    onClick={() => choose(i)}
                  >
                    <span className="tribute-dot-label">{p.label}</span>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      </Reveal>
    </>
  );
}
