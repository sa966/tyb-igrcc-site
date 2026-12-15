'use client';

import Image from 'next/image';
import { useEffect, useRef, useState } from 'react';

type Photo = { id: string; src: string; alt: string };
type Props = { eyebrow: string; heading: string; intro: string; photos: Photo[] };
const PHOTOS_PER_SLIDE = 4;

export default function EventGallery({ eyebrow, heading, intro, photos }: Props) {
  const sectionRef = useRef<HTMLElement | null>(null);
  const [page, setPage] = useState(0);
  const [visible, setVisible] = useState(false);
  const [hover, setHover] = useState(false);
  const [focused, setFocused] = useState(false);
  const [canHover, setCanHover] = useState(false);
  const [reduced, setReduced] = useState(false);
  const pageCount = Math.ceil(photos.length / PHOTOS_PER_SLIDE);
  const playing = visible && !focused && !(canHover && hover) && !reduced && pageCount > 1;

  useEffect(() => {
    setReduced(window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    setCanHover(window.matchMedia('(hover: hover) and (pointer: fine)').matches);
    const section = sectionRef.current;
    if (!section || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.1 });
    observer.observe(section);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => setPage((current) => (current + 1) % pageCount), 6500);
    return () => window.clearTimeout(timer);
  }, [page, pageCount, playing]);

  if (!photos.length) return null;

  const goTo = (nextPage: number) => setPage(((nextPage % pageCount) + pageCount) % pageCount);
  const visiblePhotos = photos.slice(page * PHOTOS_PER_SLIDE, (page + 1) * PHOTOS_PER_SLIDE);

  return (
    <section
      ref={sectionRef}
      className="event-gallery"
      aria-labelledby="event-gallery-title"
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      onFocus={() => setFocused(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false);
      }}
    >
      <div className="wrap">
        <header className="event-gallery-head">
          <div>
            {eyebrow && <p className="eyebrow">{eyebrow}</p>}
            <h2 id="event-gallery-title" className="h2">{heading}</h2>
            {intro && <p className="lede event-gallery-intro">{intro}</p>}
          </div>
          <div className="event-gallery-controls">
            <span className="event-gallery-count" aria-live={playing ? 'off' : 'polite'}>
              {String(page + 1).padStart(2, '0')} <span>/</span> {String(pageCount).padStart(2, '0')}
            </span>
            <button type="button" className="event-gallery-arrow" onClick={() => goTo(page - 1)} aria-label="Previous event photos" disabled={pageCount < 2}>
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true"><path d="M19 12H5m0 0 7 7m-7-7 7-7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </button>
            <button type="button" className="event-gallery-arrow" onClick={() => goTo(page + 1)} aria-label="Next event photos" disabled={pageCount < 2}>
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true"><path d="M5 12h14m0 0-7-7m7 7-7 7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </button>
          </div>
        </header>
        <div className="event-gallery-grid" role="group" aria-roledescription="carousel" aria-label="TYB event photographs" aria-live={playing ? 'off' : 'polite'}>
          {visiblePhotos.map((photo, index) => (
            <figure className="event-gallery-photo" key={photo.id}>
              <Image src={photo.src} alt={photo.alt} fill sizes="(max-width: 700px) 44vw, (max-width: 1000px) 45vw, 22vw" quality={78} />
              <span className="event-gallery-photo-no" aria-hidden="true">{String(page * PHOTOS_PER_SLIDE + index + 1).padStart(2, '0')}</span>
            </figure>
          ))}
        </div>
        <div className="event-gallery-dots" role="group" aria-label="Choose event photos">
          {Array.from({ length: pageCount }, (_, index) => (
            <button
              key={index}
              type="button"
              className={`event-gallery-dot${index === page ? ' active' : ''}`}
              aria-label={`Show event photos ${index * PHOTOS_PER_SLIDE + 1} to ${Math.min((index + 1) * PHOTOS_PER_SLIDE, photos.length)}`}
              aria-current={index === page ? 'true' : undefined}
              onClick={() => goTo(index)}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
