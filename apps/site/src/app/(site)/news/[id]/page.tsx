import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { connection } from 'next/server';
import { getContent } from '@/lib/store';
import { getPost, listPosts, parseBody, postDate } from '@/lib/news';
import RemoteImage from '@/components/RemoteImage';
import { Arrow } from '@/components/ui';

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  await connection();
  const { id } = await params;
  const c = await getContent();
  const p = await getPost(id);
  if (!p) return { title: 'Not found' };
  return {
    title: `${p.title} · ${c.brand.siteTitle}`,
    description: p.summary,
    alternates: { canonical: `/news/${p.id}` },
    openGraph: { type: 'article', title: p.title, description: p.summary, publishedTime: p.publishedAt || undefined, images: p.image ? [{ url: p.image, alt: p.title }] : undefined },
  };
}

export default async function Article({ params }: Props) {
  await connection();
  const { id } = await params;
  const c = await getContent();
  const p = await getPost(id);
  if (!p) notFound();
  const blocks = parseBody(p.body || p.summary);
  const more = (await listPosts(4)).posts.filter((x) => x.id !== p.id).slice(0, 2);
  const ld = { '@context': 'https://schema.org', '@type': 'NewsArticle', headline: p.title, datePublished: p.publishedAt || undefined, description: p.summary, publisher: { '@type': 'Organization', name: c.footer.clubName } };
  return (
    <main id="main" className="article">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld).replace(/</g, '\\u003c') }} />
      <div className="wrap">
        <Link href="/news" className="mono back">
          ← {c.newsPage.back}
        </Link>
        {p.previewOnly && <p className="small" role="status" style={{ marginTop: 24 }}>{c.newsPage.previewArticleNotice}</p>}
        <p className="mono news-meta" style={{ marginTop: 32 }}>
          {[p.category, postDate(p)].filter(Boolean).join(' · ')}
        </p>
        <h1>{p.title}</h1>
        {p.summary && <p className="lede">{p.summary}</p>}
        {p.image && (
          <div className="article-cover">
            <RemoteImage src={p.image} alt={p.title} priority />
          </div>
        )}
        <div className="prose">
          {blocks.map((b, i) => (b.type === 'h' ? <h2 key={i}>{b.text}</h2> : b.type === 'quote' ? <blockquote key={i}>{b.text}</blockquote> : <p key={i}>{b.text}</p>))}
        </div>
        {more.length > 0 && (
          <aside className="more" aria-label="More club news">
            <p className="eyebrow">{c.newsPage.eyebrow}</p>
            <ul>
              {more.map((m) => (
                <li key={m.id}>
                  <Link href={`/news/${m.id}`} className="link">
                    {m.title}
                    <Arrow />
                  </Link>
                </li>
              ))}
            </ul>
          </aside>
        )}
      </div>
    </main>
  );
}
