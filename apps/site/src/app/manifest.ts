import type { MetadataRoute } from 'next';
import { getContent } from '@/lib/store';

export const dynamic = 'force-dynamic';

export default async function manifest(): Promise<MetadataRoute.Manifest> {
  const c = await getContent();
  return {
    name: c.brand.siteTitle,
    short_name: c.brand.siteTitle,
    description: c.brand.description,
    start_url: '/',
    display: 'standalone',
    background_color: '#EDE8DC',
    theme_color: '#EDE8DC',
    icons: [{ src: '/crest.png', sizes: 'any', type: 'image/png' }],
  };
}
