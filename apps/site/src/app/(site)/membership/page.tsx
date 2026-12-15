import type { Metadata } from 'next';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { getPlans } from '@/lib/plans';
import PageHead from '@/components/PageHead';
import MembershipFlow from '@/components/MembershipFlow';
import DropMoment from '@/components/DropMoment';
import Reveal from '@/components/Reveal';
import { Btn, Check, LinkArrow } from '@/components/ui';

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  return { title: c.membership.seo.title, description: c.membership.seo.description, alternates: { canonical: '/membership' } };
}

export default async function MembershipPage() {
  await connection();
  const c = await getContent();
  const m = c.membership;
  const plans = await getPlans();
  return (
    <main id="main">
      <PageHead eyebrow={m.eyebrow} title={[m.headingA, m.headingB]} intro={m.intro} photo={m.photo}>
        <div className="head-actions">
          <Btn to={m.primary} large />
          <LinkArrow to={m.secondary} />
        </div>
      </PageHead>

      <section className="section" style={{ paddingTop: 0 }} aria-labelledby="how-h">
        <div className="wrap rule-section">
          <p className="eyebrow" id="how-h">
            {m.howEyebrow}
          </p>
          <ol className="how-grid">
            {m.steps.map((s, i) => (
              <Reveal as="li" key={s.n} delay={i * 70}>
                <span className="num">{s.n}</span>
                <h3>{s.title}</h3>
                <p>{s.line}</p>
              </Reveal>
            ))}
          </ol>
        </div>
      </section>

      <section className="section deep" aria-labelledby="incl-h">
        <div className="wrap incl-grid">
          <div>
            <p className="eyebrow">{m.includesEyebrow}</p>
            <h2 id="incl-h" className="h2">
              {m.includesHeading}
            </h2>
            <div style={{ marginTop: 40 }}>
              <DropMoment tone="deep" variant="stars" eyebrow={m.dropEyebrow} big={m.dropBig} line={m.dropLine} />
            </div>
          </div>
          <ul className="incl-list">
            {m.includes.map((t, i) => (
              <Reveal as="li" key={t} delay={i * 60}>
                <Check size={16} />
                <span>{t}</span>
              </Reveal>
            ))}
          </ul>
        </div>
      </section>

      <MembershipFlow m={m} plans={plans} />
    </main>
  );
}
