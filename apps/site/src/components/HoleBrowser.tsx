'use client';
import { useState } from 'react';
import HolePlan from './HolePlan';
import type { Content } from '@/lib/schema';

type Hole = Content['course']['holes'][number];

/** Pick a hole to see its yardage-book plan and numbers. Numbers the club has not supplied say so. */
export default function HoleBrowser({ holes, label, planNote, placeholder }: { holes: Hole[]; label: string; planNote: string; placeholder: string }) {
  const [no, setNo] = useState(4);
  const h = holes.find((x) => x.no === no) ?? holes[0];
  const stat = (v: number | null, unit = '') => (v === null ? <b className="tbc">To confirm</b> : <b>{v}{unit}</b>);
  return (
    <div>
      <p className="eyebrow" id="hbh">
        {label}
      </p>
      <div className="holes-nav" role="group" aria-labelledby="hbh">
        {holes.map((x) => (
          <button key={x.no} type="button" className="hn" aria-pressed={x.no === no} aria-label={`Hole ${x.no}`} onClick={() => setNo(x.no)}>
            {x.no}
          </button>
        ))}
      </div>
      <div className="hole-card" aria-live="polite">
        <div className="plan-frame">
          <HolePlan kind={h.plan} no={h.no} flip={h.no % 2 === 0} title={`Illustrative plan of hole ${h.no}`} />
        </div>
        <div>
          <p className="eyebrow">Hole</p>
          <p className="hole-no" aria-label={`Hole ${h.no}`}>
            {String(h.no).padStart(2, '0')}
          </p>
          <div className="hole-stats">
            <div>
              <span className="eyebrow" style={{ margin: 0 }}>Par</span>
              {stat(h.par)}
            </div>
            <div>
              <span className="eyebrow" style={{ margin: 0 }}>Men</span>
              {stat(h.metersMen, ' m')}
            </div>
            <div>
              <span className="eyebrow" style={{ margin: 0 }}>Ladies</span>
              {stat(h.metersWomen, ' m')}
            </div>
            <div>
              <span className="eyebrow" style={{ margin: 0 }}>Index</span>
              {stat(h.index)}
            </div>
          </div>
          <p className="hole-note">{h.note || placeholder}</p>
          <p className="small">{planNote}</p>
        </div>
      </div>
    </div>
  );
}
