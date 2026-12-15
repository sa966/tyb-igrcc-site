import type { Metadata, Viewport } from 'next';
import localFont from 'next/font/local';
import { GeistMono } from 'geist/font/mono';
import { getContent } from '@/lib/store';
import { resolveMedia } from '@/lib/media';
import './globals.css';

const generalSans = localFont({
  src: [
    { path: '../fonts/GeneralSans-Light.woff2', weight: '300', style: 'normal' },
    { path: '../fonts/GeneralSans-Regular.woff2', weight: '400', style: 'normal' },
    { path: '../fonts/GeneralSans-Italic.woff2', weight: '400', style: 'italic' },
    { path: '../fonts/GeneralSans-Medium.woff2', weight: '500', style: 'normal' },
    { path: '../fonts/GeneralSans-Semibold.woff2', weight: '600', style: 'normal' },
  ],
  variable: '--font-sans',
  display: 'swap',
  fallback: ['system-ui', 'Helvetica Neue', 'Arial', 'sans-serif'],
});

export async function generateMetadata(): Promise<Metadata> {
  const c = await getContent();
  const origin = process.env.SITE_URL || 'http://localhost:3100';
  const share = resolveMedia(c.media, c.brand.shareImage);
  return {
    metadataBase: new URL(origin),
    title: { default: c.home.seo.title, template: `%s` },
    description: c.brand.description,
    applicationName: c.brand.siteTitle,
    openGraph: {
      type: 'website',
      siteName: c.brand.siteTitle,
      title: c.home.seo.title,
      description: c.brand.description,
      locale: 'en_NG',
      images: share ? [{ url: share.src, alt: share.alt }] : undefined,
    },
    twitter: { card: 'summary_large_image', title: c.home.seo.title, description: c.brand.description, images: share ? [share.src] : undefined },
    icons: { icon: '/crest.png', apple: '/crest.png' },
  };
}

export const viewport: Viewport = { themeColor: '#EDE8DC', width: 'device-width', initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${generalSans.variable} ${GeistMono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
