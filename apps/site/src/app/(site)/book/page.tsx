import type { Metadata } from 'next';
import { connection } from 'next/server';
import { getContent, getSubmissions } from '@/lib/store';
import { daysFrom, lagosNow, summary } from '@/lib/availability';
import BookFlow from '@/components/BookFlow';
import Photo from '@/components/Photo';

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  return { title: c.book.seo.title, description: c.book.seo.description, alternates: { canonical: '/book' } };
}

export default async function BookPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  await connection();
  const [c, sp, subs] = await Promise.all([getContent(), searchParams, getSubmissions()]);
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const days = daysFrom(lagosNow().date, c.book.daysAhead);
  const firstOpen = summary(c.book, subs.tee).next?.date ?? days[0];
  const players = Number(one(sp.players));
  return (
    <main id="main" className="book-main">
      <BookFlow
        book={c.book}
        days={days}
        initial={{ date: one(sp.date) ?? firstOpen, time: one(sp.time), players: Number.isFinite(players) && players > 0 ? players : undefined }}
        appStoreUrl={c.brand.appStoreUrl}
        playStoreUrl={c.brand.playStoreUrl}
        photo={<Photo id={c.book.photo} shape="circle" sizes="180px" />}
      />
    </main>
  );
}
