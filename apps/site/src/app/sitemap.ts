import type { MetadataRoute } from 'next';
import { getContent } from '@/lib/store';
import { listPosts } from '@/lib/news';

export const dynamic = 'force-dynamic';

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const c = await getContent();
  const origin = (process.env.SITE_URL || 'http://localhost:3100').replace(/\/$/, '');
  // The home page, the booking page, and every page the editor leaves in the navigation.
  const paths = new Set<string>(['/', '/book']);
  for (const n of c.nav) if (n.show && n.href.startsWith('/') && !n.href.startsWith('//')) paths.add(n.href.split('#')[0].split('?')[0] || '/');
  // /scoreboard moves visitors to the scoreboard site when one is set, so it is not a page of this site.
  if (process.env.SCOREBOARD_URL) paths.delete('/scoreboard');
  const pages = [...paths].map((p) => ({ url: origin + p, changeFrequency: 'weekly' as const, priority: p === '/' ? 1 : 0.7 }));
  // The published posts come from the admin's data; if it is unreachable the sitemap simply has no posts.
  const posts = (await listPosts(50)).posts.map((n) => ({ url: `${origin}/news/${n.id}`, lastModified: n.publishedAt ? new Date(n.publishedAt) : undefined, changeFrequency: 'monthly' as const, priority: 0.5 }));
  return [...pages, ...posts];
}
