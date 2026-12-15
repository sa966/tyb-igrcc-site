'use client';
import { useEffect, useRef, useState } from 'react';

/** Fades its children up as they scroll into view. Content stays visible without JavaScript or with reduced motion. */
export default function Reveal({ children, delay = 0, as: Tag = 'div', className = '', style }: { children: React.ReactNode; delay?: number; as?: React.ElementType; className?: string; style?: React.CSSProperties }) {
  const ref = useRef<HTMLElement | null>(null);
  const [on, setOn] = useState(false);
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof IntersectionObserver === 'undefined' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setOn(true);
      return;
    }
    // Anything already on screen shows at once; only content below the fold waits for scroll.
    const r = el.getBoundingClientRect();
    if (r.top < window.innerHeight * 0.92) {
      setOn(true);
      return;
    }
    setArmed(true);
    const io = new IntersectionObserver(
      (es) => {
        if (es.some((e) => e.isIntersecting)) {
          setOn(true);
          io.disconnect();
        }
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.05 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <Tag ref={ref} className={`${armed ? 'reveal' : ''} ${on ? 'in' : ''} ${className}`} style={{ ...style, ['--d' as string]: `${delay}ms` }}>
      {children}
    </Tag>
  );
}
