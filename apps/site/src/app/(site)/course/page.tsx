import type { Metadata } from 'next';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import PageHead from '@/components/PageHead';
import HoleBrowser from '@/components/HoleBrowser';
import Reveal from '@/components/Reveal';

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  return { title: c.course.seo.title, description: c.course.seo.description, alternates: { canonical: '/course' } };
}

export default async function CoursePage() {
  await connection();
  const c = await getContent();
  const k = c.course;
  const front = k.holes.slice(0, 9);
  const back = k.holes.slice(9);
  const cell = (v: number | null) => (v === null ? <td className="tbc">–</td> : <td>{v}</td>);
  const sum = (rows: typeof k.holes, key: 'par' | 'metersMen' | 'metersWomen') => (rows.every((h) => h[key] !== null) ? rows.reduce((t, h) => t + (h[key] as number), 0) : '–');
  const table = (rows: typeof k.holes) => (
    <table>
      <caption className="sr-only">Scorecard, holes {rows[0].no} to {rows[rows.length - 1].no}</caption>
      <thead>
        <tr>
          <th scope="col">Hole</th>
          <th scope="col">Par</th>
          <th scope="col">Men (m)</th>
          <th scope="col">Ladies (m)</th>
          <th scope="col">Index</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((h) => (
          <tr key={h.no}>
            <th scope="row" style={{ padding: '14px 0', borderTop: '1px solid color-mix(in srgb, var(--ink) 12%, transparent)', fontFamily: 'var(--sans)', fontSize: 17, letterSpacing: 0, textTransform: 'none', color: 'var(--ink)', fontWeight: 500 }}>
              {h.no}
            </th>
            {cell(h.par)}
            {cell(h.metersMen)}
            {cell(h.metersWomen)}
            {cell(h.index)}
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" style={{ padding: '14px 0', borderTop: '1px solid var(--ink)', fontFamily: 'var(--sans)', fontSize: 17, letterSpacing: 0, textTransform: 'none', color: 'var(--ink)', fontWeight: 500 }}>
            {rows[0].no === 1 ? 'Out' : 'In'}
          </th>
          <td style={{ borderTop: '1px solid var(--ink)' }}>{sum(rows, 'par')}</td>
          <td style={{ borderTop: '1px solid var(--ink)' }}>{sum(rows, 'metersMen')}</td>
          <td style={{ borderTop: '1px solid var(--ink)' }}>{sum(rows, 'metersWomen')}</td>
          <td style={{ borderTop: '1px solid var(--ink)' }} />
        </tr>
      </tfoot>
    </table>
  );
  return (
    <main id="main">
      <PageHead eyebrow={k.eyebrow} title={[k.headingA, k.headingB]} intro={k.intro} photo={k.photo} />
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap rule-section">
          <Reveal>
            <HoleBrowser holes={k.holes} label={k.holeByHole} planNote={k.planNote} placeholder={k.holeNotePlaceholder} />
          </Reveal>
        </div>
      </section>
      <section className="section alt" aria-labelledby="sc-h">
        <div className="wrap">
          <Reveal>
            <p className="eyebrow">{k.scorecardEyebrow}</p>
            <h2 id="sc-h" className="h2">
              {k.scorecardHeading}
            </h2>
          </Reveal>
          <Reveal className="scorecard">
            {table(front)}
            {table(back)}
          </Reveal>
          <p className="small" style={{ marginTop: 18 }}>
            {k.scorecardNote}
          </p>
        </div>
      </section>
    </main>
  );
}
