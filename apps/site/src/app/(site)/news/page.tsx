import type { Metadata } from 'next';
import Link from 'next/link';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { listPosts, postDate } from '@/lib/news';
import PageHead from '@/components/PageHead';
import RemoteImage from '@/components/RemoteImage';
import Reveal from '@/components/Reveal';
import { Arrow } from '@/components/ui';

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  return { title: c.newsPage.seo.title, description: c.newsPage.seo.description, alternates: { canonical: '/news' } };
}

export default async function NewsIndex() {
  await connection();
  const c = await getContent();
  const n = c.newsPage;
  const { posts, ok } = await listPosts();
  return (
    <main id="main">
      <PageHead eyebrow={n.eyebrow} title={[n.headingA, n.headingB]} intro={n.intro} solo art={null} />
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="wrap">
          {posts.some((p) => p.previewOnly) && <p className="small" role="status" style={{ marginBottom: 24 }}>{n.previewNotice}</p>}
          {posts.length === 0 && <p className="empty">{ok ? n.empty : 'The news could not be loaded just now. Please try again in a moment.'}</p>}
          <ul className="news-grid">
            {posts.map((p, i) => (
              <Reveal as="li" key={p.id} delay={(i % 3) * 70} className={i === 0 ? 'news-card first' : 'news-card'}>
                <Link href={`/news/${p.id}`} className="news-link">
                  <div className="news-cover">
                    <RemoteImage src={p.thumb || p.image} />
                  </div>
                  <p className="mono news-meta">{[p.category, postDate(p)].filter(Boolean).join(' · ')}</p>
                  <h2>{p.title}</h2>
                  <p>{p.summary}</p>
                  <span className="link">
                    {n.readMore}
                    <Arrow />
                  </span>
                </Link>
              </Reveal>
            ))}
          </ul>
        </div>
      </section>
    </main>
  );
}
