import type { MetadataRoute } from 'next';

export const dynamic = 'force-dynamic';

export default function robots(): MetadataRoute.Robots {
  const origin = (process.env.SITE_URL || 'http://localhost:3100').replace(/\/$/, '');
  return { rules: [{ userAgent: '*', allow: '/', disallow: ['/cms', '/api/'] }], sitemap: `${origin}/sitemap.xml` };
}
