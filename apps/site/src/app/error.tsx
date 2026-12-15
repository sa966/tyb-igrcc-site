'use client';
import Link from 'next/link';

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main id="main">
      <section className="page-head">
        <div className="wrap" style={{ gridTemplateColumns: 'minmax(0, 1fr)' }}>
          <div>
            <p className="eyebrow">Something went wrong</p>
            <h1>
              A <em className="gold">mis-hit.</em>
            </h1>
            <p className="lede">The page could not load. Try again, and if it keeps happening, tell the club office.</p>
            <div className="head-actions">
              <button type="button" className="btn btn-fill btn-lg" onClick={() => reset()}>
                Try again
              </button>
              <Link href="/" className="link">
                Back to the home page
              </Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
