'use client';
import { useEffect, useId, useRef, useState } from 'react';
import { useReducedMotion } from './hooks';

export type BallDropProps = {
  /** SVG user space, e.g. [1440, 900]. The svg fills its parent. */
  viewBox: [number, number];
  /** Path the ball follows, from its resting spot to the middle of the cup. */
  path: string;
  /** Cup centre and width. */
  cup: { x: number; y: number; w: number };
  ballSize: number;
  /** Change this number to (re)play the drop. 0 keeps the ball at rest. */
  play: number;
  onLanded?: () => void;
  onCupClick?: () => void;
  label?: string;
  showPath?: boolean;
  /** Draw a flag pole above the cup. */
  flag?: { height: number };
  duration?: number;
  /** Colour for the cup rim, path and ripple. */
  accent?: string;
  /** Extra svg drawn after landing, in the same user space. */
  afterLanding?: React.ReactNode;
};

const easeInOut = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
const easeOutCubic = (t: number) => 1 - Math.pow(1 - t, 3);

/** A golf ball that follows a dotted line and drops into the cup. Reduced motion: the ball is simply already in. */
export default function BallDrop({ viewBox, path, cup, ballSize, play, onLanded, onCupClick, label, showPath = true, flag, duration = 1700, accent = '#C9962B', afterLanding }: BallDropProps) {
  const uid = useId().replace(/:/g, '');
  const reduce = useReducedMotion();
  const pathRef = useRef<SVGPathElement>(null);
  const ballRef = useRef<SVGGElement>(null);
  const [landed, setLanded] = useState(false);
  const [burst, setBurst] = useState(0);
  const cb = useRef(onLanded);
  cb.current = onLanded;

  // Put the ball at the start of the path (or in the cup when motion is reduced).
  useEffect(() => {
    const p = pathRef.current;
    const b = ballRef.current;
    if (!p || !b) return;
    const s = p.getPointAtLength(0);
    b.setAttribute('transform', `translate(${s.x} ${s.y})`);
    b.style.opacity = '1';
  }, [path]);

  useEffect(() => {
    if (!play) return;
    const p = pathRef.current;
    const b = ballRef.current;
    if (!p || !b) return;
    setLanded(false);
    if (reduce) {
      b.style.opacity = '0';
      setLanded(true);
      setBurst((n) => n + 1);
      cb.current?.();
      return;
    }
    const len = p.getTotalLength();
    const t0 = performance.now();
    const rollEnd = 0.8;
    let raf = 0;
    b.style.opacity = '1';
    const tick = (now: number) => {
      const t = Math.min(1, (now - t0) / duration);
      if (t < rollEnd) {
        const k = easeInOut(t / rollEnd);
        const pt = p.getPointAtLength(k * len);
        // The ball shrinks a little at the top of its flight to read as height.
        const lift = Math.sin(Math.min(1, k) * Math.PI);
        const sc = 1 + lift * 0.18;
        b.setAttribute('transform', `translate(${pt.x} ${pt.y}) scale(${sc})`);
        raf = requestAnimationFrame(tick);
        return;
      }
      const k = easeOutCubic((t - rollEnd) / (1 - rollEnd));
      const end = p.getPointAtLength(len);
      b.setAttribute('transform', `translate(${end.x} ${end.y + k * ballSize * 0.9}) scale(${1 - k * 0.35})`);
      if (t < 1) {
        raf = requestAnimationFrame(tick);
        return;
      }
      b.style.opacity = '0';
      setLanded(true);
      setBurst((n) => n + 1);
      cb.current?.();
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [play, reduce, duration, ballSize]);

  const { x, y, w } = cup;
  const h = w * 0.28;
  const r = ballSize / 2;
  const clipY = y + h * 0.12; // the ball is cut off below the front lip of the cup
  const poleX = x + w * 0.36;

  return (
    <svg className="bd-svg" viewBox={`0 0 ${viewBox[0]} ${viewBox[1]}`} preserveAspectRatio="xMidYMid meet" aria-hidden={onCupClick ? undefined : true} role={onCupClick ? 'group' : undefined}>
      <defs>
        <clipPath id={`clip${uid}`}>
          <rect x={0} y={-2000} width={viewBox[0]} height={2000 + clipY} />
        </clipPath>
        <radialGradient id={`ball${uid}`} cx="36%" cy="32%" r="75%">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.65" stopColor="#F6F2E9" />
          <stop offset="1" stopColor="#CFC8B6" />
        </radialGradient>
      </defs>
      {showPath && <path ref={pathRef} d={path} fill="none" stroke={accent} strokeOpacity={0.85} strokeWidth={1.6} strokeLinecap="round" strokeDasharray="2 9" />}
      {!showPath && <path ref={pathRef} d={path} fill="none" stroke="none" />}
      {flag && (
        <g className={`flag-dip ${landed ? 'go' : ''}`} key={`f${burst}`}>
          <rect x={poleX - 1} y={y - flag.height} width={2} height={flag.height} fill="currentColor" />
          <path d={`M${poleX + 1} ${y - flag.height} l${flag.height * 0.3} ${flag.height * 0.09} l-${flag.height * 0.3} ${flag.height * 0.1} z`} fill="#B4471F" />
        </g>
      )}
      <g className="bd-cup" onClick={onCupClick} style={{ cursor: onCupClick ? 'pointer' : undefined, pointerEvents: onCupClick ? 'auto' : 'none' }} role={onCupClick ? 'button' : undefined} tabIndex={onCupClick ? 0 : undefined} aria-label={onCupClick ? label : undefined} onKeyDown={onCupClick ? (e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), onCupClick()) : undefined}>
        {onCupClick && <ellipse cx={x} cy={y} rx={w * 0.7} ry={w * 0.5} fill="transparent" />}
        <ellipse cx={x} cy={y} rx={w / 2} ry={h / 2} fill="none" stroke={accent} strokeWidth={1.5} />
        <ellipse cx={x} cy={y + h * 0.03} rx={w * 0.36} ry={h * 0.34} fill="#050E09" />
      </g>
      <ellipse className={`bd-ripple ${landed ? 'go' : ''}`} key={`r${burst}`} cx={x} cy={y} rx={w * 0.5} ry={h * 0.5} fill="none" stroke={accent} strokeWidth={1.5} />
      <g clipPath={`url(#clip${uid})`}>
        <g ref={ballRef} style={{ opacity: 1 }}>
          <ellipse cx={r * 0.25} cy={r * 0.95} rx={r * 0.9} ry={r * 0.3} fill="#000" opacity={0.22} />
          <circle r={r} fill={`url(#ball${uid})`} />
          {[
            [-0.35, -0.3], [0.05, -0.45], [0.4, -0.25], [-0.5, 0.05], [-0.1, 0.0], [0.3, 0.1], [0.55, 0.2], [-0.3, 0.4], [0.1, 0.45], [0.38, 0.45],
          ].map(([dx, dy], i) => (
            <circle key={i} cx={dx * r} cy={dy * r} r={Math.max(0.8, r * 0.07)} fill="#1A1D1A" opacity={0.14} />
          ))}
        </g>
      </g>
      {landed && afterLanding}
    </svg>
  );
}
