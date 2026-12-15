import Link from 'next/link';
import Image from 'next/image';
import { getContent } from '@/lib/store';
import { resolveMedia } from '@/lib/media';
import FooterNews from './FooterNews';
import { SmartLink } from './ui';

export default async function Footer() {
  const c = await getContent();
  const f = c.footer;
  const crest = resolveMedia(c.media, 'crest');
  const nav = c.nav.filter((n) => n.show);
  return (
    <footer className="footer deep" id="contact">
      <div className="wrap">
        <FooterNews label={f.newsLabel} prompt={f.newsPrompt} button={f.newsButton} />
        <div className="foot-grid">
          <div>
            <p className="eyebrow">{f.findUsLabel}</p>
            <address>{f.address}</address>
          </div>
          <div>
            <p className="eyebrow">{f.followLabel}</p>
            <p>
              {f.instagramLabel ? `${f.instagramLabel} / ` : ''}{f.instagram}
              <br />{f.xLabel ? `${f.xLabel} / ` : ''}{f.x}
            </p>
          </div>
          <div>
            <p className="eyebrow">{f.onlineLabel}</p>
            <p>
              <SmartLink href={`https://${f.website.replace(/^https?:\/\//, '')}`} className="foot-link">
                {f.website}
              </SmartLink>
            </p>
          </div>
          <nav aria-label="Footer" className="foot-nav">
            {nav.map((n) => (
              <Link key={n.href} href={n.href}>
                {n.label}
              </Link>
            ))}
            <Link href={c.cta.href}>{c.cta.label}</Link>
          </nav>
        </div>
        <div className="foot-base">
          <div className="foot-crest">
            {crest && <Image src={crest.src} alt={f.crestAlt} width={44} height={44} />}
            <p>{f.legal}</p>
          </div>
          <p className="foot-club">{f.credit}</p>
        </div>
      </div>
    </footer>
  );
}
