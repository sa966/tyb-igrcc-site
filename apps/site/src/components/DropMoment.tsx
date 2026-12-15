'use client';
import { useEffect, useState } from 'react';
import BallDrop from './BallDrop';
import { useInView } from './hooks';
import { Check } from './ui';

type Props = {
  /** 'view' plays once when scrolled into view; 'manual' plays whenever `play` changes. */
  trigger?: 'view' | 'manual';
  play?: number;
  variant?: 'plain' | 'check' | 'stars';
  eyebrow: string;
  big: React.ReactNode;
  line?: React.ReactNode;
  children?: React.ReactNode;
  tone?: 'light' | 'deep';
  className?: string;
  label?: string;
};

const W = 420;
const H = 340;
// Ball leaves from the upper left, climbs, and comes down into the cup.
const PATH = 'M 34 226 C 52 20, 168 6, 184 262';
const CUP = { x: 184, y: 272, w: 104 };

/** The small "ball drop" moment: a ball falls into the cup and the cup reveals something worth knowing. */
export default function DropMoment({ trigger = 'view', play = 0, variant = 'plain', eyebrow, big, line, children, tone = 'light', className = '', label = 'Replay' }: Props) {
  const [ref, seen] = useInView<HTMLDivElement>(0.4);
  const [n, setN] = useState(0);
  const [show, setShow] = useState(false);
  useEffect(() => {
    if (trigger === 'view' && seen) setN(1);
  }, [trigger, seen]);
  useEffect(() => {
    if (trigger === 'manual' && play > 0) {
      setShow(false);
      setN(play);
    }
  }, [trigger, play]);
  const deep = tone === 'deep';
  const accent = deep ? '#C9962B' : '#C9962B';
  return (
    <div ref={ref} className={`moment ${deep ? 'moment-deep' : ''} ${className}`} style={{ color: deep ? '#EDE8DC' : '#123524' }}>
      <div className="moment-art" style={{ aspectRatio: `${W} / ${H}` }}>
        <svg className="bd-svg" viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
          <circle cx={CUP.x} cy={CUP.y} r={150} fill="none" stroke={accent} strokeOpacity={0.35} />
          <circle cx={CUP.x} cy={CUP.y} r={112} fill="none" stroke={accent} strokeOpacity={0.15} />
        </svg>
        <BallDrop
          viewBox={[W, H]}
          path={PATH}
          cup={CUP}
          ballSize={28}
          play={n}
          flag={{ height: 150 }}
          accent={accent}
          onLanded={() => setShow(true)}
          onCupClick={n > 0 ? () => setN((v) => v + 1) : undefined}
          label={`${label}: ball drop`}
          afterLanding={variant === 'check' ? <CheckDisc /> : variant === 'stars' ? <Stars /> : null}
        />
      </div>
      <div className={`drop-info moment-card ${deep ? 'deepcard' : ''} ${show ? 'show' : ''}`} aria-hidden={n > 0 && !show ? true : undefined}>
        <span className="mono">{eyebrow}</span>
        <strong>{big}</strong>
        {line && <p>{line}</p>}
        {children}
      </div>
    </div>
  );
}

function CheckDisc() {
  return (
    <g>
      <circle cx={CUP.x + 62} cy={CUP.y - 118} r={26} fill="#123524">
        <animate attributeName="r" from="0" to="26" dur="0.4s" fill="freeze" />
      </circle>
      <path d={`M${CUP.x + 51} ${CUP.y - 117} l8 8 l14 -17`} fill="none" stroke="#EDE8DC" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" strokeDasharray="40" strokeDashoffset="40">
        <animate attributeName="stroke-dashoffset" from="40" to="0" dur="0.5s" begin="0.2s" fill="freeze" />
      </path>
    </g>
  );
}

function Stars() {
  const pts = Array.from({ length: 8 }, (_, i) => {
    const a = (i / 8) * Math.PI * 2 - Math.PI / 2;
    return { x: CUP.x + Math.cos(a) * 92, y: CUP.y - 24 + Math.sin(a) * 78, d: i * 0.04 };
  });
  return (
    <g fill="#C9962B">
      {pts.map((p, i) => (
        <path key={i} transform={`translate(${p.x} ${p.y})`} d="M0 -6 L1.8 -1.8 L6 0 L1.8 1.8 L0 6 L-1.8 1.8 L-6 0 L-1.8 -1.8 Z" opacity="0">
          <animate attributeName="opacity" values="0;1;0.8" dur="0.7s" begin={`${p.d}s`} fill="freeze" />
          <animateTransform attributeName="transform" type="translate" additive="replace" from={`${CUP.x} ${CUP.y}`} to={`${p.x} ${p.y}`} dur="0.6s" begin={`${p.d}s`} fill="freeze" />
        </path>
      ))}
    </g>
  );
}

export { Check };
