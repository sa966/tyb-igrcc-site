import { connection } from 'next/server';
import SiteNav from '@/components/SiteNav';
import Footer from '@/components/Footer';
import Popups from '@/components/Popups';
import { getContent } from '@/lib/store';
import { resolveMedia } from '@/lib/media';

export default async function SiteLayout({ children }: { children: React.ReactNode }) {
  await connection();
  const c = await getContent();
  const crest = resolveMedia(c.media, 'crest');
  const pop = c.brand.popup;
  const ios = resolveMedia(c.media, 'app-ios-home');
  const android = resolveMedia(c.media, 'app-android-book');
  return (
    <>
      <a href="#main" className="skip">
        Skip to content
      </a>
      <div id="site-root">
        <SiteNav brand={c.brand.siteTitle} crest={crest?.src ?? '/crest.png'} crestAlt={c.footer.crestAlt} items={c.nav.filter((n) => n.show)} cta={c.cta} />
        {children}
        <Footer />
      </div>
      <Popups
        enabled={pop.enabled}
        delayMs={pop.delayMs}
        appStoreUrl={c.brand.appStoreUrl}
        playStoreUrl={c.brand.playStoreUrl}
        copy={pop}
        phones={{ ios: ios && { src: ios.src, alt: ios.alt }, android: android && { src: android.src, alt: android.alt } }}
      />
    </>
  );
}
