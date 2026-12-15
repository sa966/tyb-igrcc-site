'use client';
import { Fields } from './FieldEditor';
import { Loading, SaveBar } from './ui';
import { useDoc } from './useDoc';

export function NavigationAdmin() {
  const { draft } = useDoc();
  if (!draft) return <Loading />;
  return (
    <>
      <div className="c-head">
        <div>
          <h1 className="c-h1">Navigation and footer</h1>
          <p className="c-lead">The links in the header and the details in the footer.</p>
        </div>
        <SaveBar />
      </div>
      <div className="c-two">
        <div className="c-card"><h2 className="c-h2">Main navigation</h2><Fields path={['nav']} label="Links" /><Fields path={['cta']} label="Header button" /></div>
        <div className="c-card"><h2 className="c-h2">Footer and contact</h2><Fields path={['footer']} /></div>
      </div>
    </>
  );
}

export function BrandAdmin() {
  const { draft } = useDoc();
  if (!draft) return <Loading />;
  return (
    <>
      <div className="c-head">
        <div>
          <h1 className="c-h1">Brand and SEO</h1>
          <p className="c-lead">How the site appears in search and when shared, the app store links, and the two popups.</p>
        </div>
        <SaveBar />
      </div>
      <div className="c-two">
        <div className="c-stack">
          <div className="c-card"><h2 className="c-h2">Search and sharing</h2><Fields path={['brand']} only={['siteTitle', 'description', 'shareImage']} /><p className="c-muted small">Each page also has its own title and description under Pages › Search and sharing. The share image is 1200 × 630 in links and chats.</p></div>
          <div className="c-card"><h2 className="c-h2">App store links</h2><Fields path={['brand']} only={['appStoreUrl', 'playStoreUrl']} /><p className="c-muted small">Use # until the app is listed. The buttons then do nothing but close the popup.</p></div>
          <div className="c-card">
            <h2 className="c-h2">Brand</h2>
            <ul className="c-swatches" aria-label="Colours">
              {[['Bone', '#EDE8DC'], ['Fairway', '#123524'], ['Gold', '#C9962B'], ['Gold ink', '#7E5A0E'], ['Mist', '#A9B8AD'], ['Clay', '#B4471F']].map(([n, c]) => (
                <li key={c}><span style={{ background: c }} /><b>{n}</b><small>{c}</small></li>
              ))}
            </ul>
            <p className="c-muted small">Fonts: General Sans, Geist Mono. Colours and fonts are set in the stylesheet.</p>
          </div>
        </div>
        <div className="c-card"><h2 className="c-h2">Popups</h2><p className="c-muted small">On the first visit of a session the app popup opens, then the club-news sign-up.</p><Fields path={['brand', 'popup']} /></div>
      </div>
    </>
  );
}
