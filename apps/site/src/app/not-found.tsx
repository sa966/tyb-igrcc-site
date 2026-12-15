import Link from 'next/link';
import { getContent } from '@/lib/store';

export const metadata = { title: 'Page not found', robots: { index: false, follow: false } };

export default async function NotFound() {
  const c = await getContent();
  return (
    <main id="main">
      <section className="page-head">
        <div className="wrap" style={{ gridTemplateColumns: 'minmax(0, 1fr)' }}>
          <div>
            <p className="eyebrow">404</p>
            <h1>
              Off the <em className="gold">fairway.</em>
            </h1>
            <p className="lede">That page is not on this course. It may have moved, or the link may be mistyped.</p>
            <div className="head-actions">
              <Link href="/" className="btn btn-fill btn-lg">
                Back to {c.brand.siteTitle}
              </Link>
              <Link href={c.cta.href} className="link">
                {c.cta.label}
              </Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
