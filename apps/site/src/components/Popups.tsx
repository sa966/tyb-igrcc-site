'use client';
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import Image from 'next/image';
import { usePathname } from 'next/navigation';
import Dialog, { CloseButton } from './Dialog';
import NewsletterForm from './NewsletterForm';
import { Check } from './ui';
import { KEYS, afterApp, afterNewsDismiss, afterSubscribed, initialStage, resetPopups, type Env, type Stage } from '@/lib/popup-logic';

export type PopupProps = {
  enabled: boolean;
  delayMs: number;
  appStoreUrl: string;
  playStoreUrl: string;
  copy: {
    appEyebrow: string; appTitle: string; appText: string; appNotNow: string;
    newsEyebrow: string; newsTitle: string; newsText: string; newsInterests: string[]; newsInterestsLegend: string; newsButton: string; newsFine: string;
    newsSuccessTitle: string; newsSuccessText: string;
  };
  phones: { ios: { src: string; alt: string } | null; android: { src: string; alt: string } | null };
};

const APPLE = 'M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701';

/** The store mark: the Apple logo, or the four-colour Google Play triangle. */
function StoreMark({ name }: { name: string }) {
  if (/google/i.test(name)) {
    return (
      <svg className="store-mark" viewBox="0 0 24 24" aria-hidden="true" strokeWidth="1.1" strokeLinejoin="round">
        <path d="M3.6 2.2 12.6 12 3.6 21.8Z" fill="#00A0FF" stroke="#00A0FF" />
        <path d="M3.6 2.2 14.3 8.3 12.6 12Z" fill="#32D669" stroke="#32D669" />
        <path d="M3.6 21.8 14.3 15.7 12.6 12Z" fill="#FF3A44" stroke="#FF3A44" />
        <path d="M14.3 8.3 20.8 12 14.3 15.7 12.6 12Z" fill="#FFC800" stroke="#FFC800" />
      </svg>
    );
  }
  return (
    <svg className="store-mark" viewBox="0 0 24 24" aria-hidden="true">
      <path d={APPLE} fill="currentColor" />
    </svg>
  );
}

export function StorePill({ top, name, href, onClick, dark, children }: { top: string; name: string; href: string; onClick?: (e: React.MouseEvent) => void; dark?: boolean; children?: React.ReactNode }) {
  const real = href && href !== '#';
  return (
    <a href={real ? href : '#'} target={real ? '_blank' : undefined} rel={real ? 'noopener noreferrer' : undefined} className={`store-pill ${dark ? 'on-dark' : ''}`} onClick={onClick} aria-label={`${top} ${name}`}>
      <StoreMark name={name} />
      <span className="store-text">
        <span className="mono">{top}</span>
        <b>{name}</b>
      </span>
      {children}
    </a>
  );
}

export default function Popups(props: PopupProps) {
  const pathname = usePathname();
  const [stage, setStage] = useState<Stage>('none');
  const [email, setEmail] = useState('');
  const [chosen, setChosen] = useState<string[]>([]);
  const appId = useId();
  const newsId = useId();
  const okId = useId();
  const pathRef = useRef(pathname);
  pathRef.current = pathname;

  const env = useCallback((): Env => ({ enabled: props.enabled, pathname: pathRef.current, session: sessionStorage, local: localStorage, now: Date.now() }), [props.enabled]);

  // First load of a session: after the delay, the app popup.
  useEffect(() => {
    if (!props.enabled) return;
    if (window.self !== window.top) return; // the CMS preview frame never shows popups
    try {
      if (new URLSearchParams(window.location.search).get('popup') === 'reset') resetPopups({ session: sessionStorage, local: localStorage });
    } catch {}
    let t = 0;
    try {
      const first = initialStage(env());
      if (first === 'none') return;
      t = window.setTimeout(() => setStage(initialStage(env())), props.delayMs);
    } catch {}
    return () => window.clearTimeout(t);
  }, [props.enabled, props.delayMs, env]);

  // Other parts of the site (the footer) can open the sign-up.
  useEffect(() => {
    const open = () => setStage('news');
    window.addEventListener('tyb:open-news', open);
    return () => window.removeEventListener('tyb:open-news', open);
  }, []);

  const closeApp = (e?: React.MouseEvent, openStore?: string) => {
    if (e && (!openStore || openStore === '#')) e.preventDefault();
    try {
      setStage(afterApp(env()));
    } catch {
      setStage('none');
    }
  };
  const closeNews = () => {
    try {
      setStage(afterNewsDismiss(env()));
    } catch {
      setStage('none');
    }
  };

  const c = props.copy;
  return (
    <>
      <Dialog open={stage === 'app'} onClose={() => closeApp()} labelledBy={appId} describedBy={`${appId}-t`} className="dlg-app">
        <CloseButton onClick={() => closeApp()} />
        <div className="dlg-band">
          <span className="dlg-ring" aria-hidden="true" />
          {props.phones.ios && (
            <div className="mini-phone a">
              <Image src={props.phones.ios.src} alt={props.phones.ios.alt} width={136} height={296} sizes="140px" />
            </div>
          )}
          {props.phones.android && (
            <div className="mini-phone b">
              <Image src={props.phones.android.src} alt={props.phones.android.alt} width={136} height={305} sizes="140px" />
            </div>
          )}
        </div>
        <div className="dlg-body">
          <p className="eyebrow">{c.appEyebrow}</p>
          <h2 id={appId} className="dlg-title">
            {c.appTitle}
          </h2>
          <p id={`${appId}-t`} className="dlg-text">
            {c.appText}
          </p>
          <div className="store-row">
            <StorePill top="Download on the" name="App Store" href={props.appStoreUrl} onClick={(e) => closeApp(e, props.appStoreUrl)} />
            <StorePill top="Get it on" name="Google Play" href={props.playStoreUrl} onClick={(e) => closeApp(e, props.playStoreUrl)} />
          </div>
          <button type="button" className="notnow" onClick={() => closeApp()}>
            {c.appNotNow}
          </button>
        </div>
      </Dialog>

      <Dialog open={stage === 'news'} onClose={closeNews} labelledBy={newsId} className="dlg-news">
        <CloseButton onClick={closeNews} />
        <div className="dlg-body">
          <NewsletterForm
            headingId={newsId}
            copy={{ eyebrow: c.newsEyebrow, title: c.newsTitle, text: c.newsText, interests: c.newsInterests, legend: c.newsInterestsLegend, button: c.newsButton, fine: c.newsFine }}
            onDone={(e, i) => {
              setEmail(e);
              setChosen(i);
              try {
                setStage(afterSubscribed(env()));
              } catch {
                setStage('success');
              }
            }}
          />
        </div>
      </Dialog>

      <Dialog open={stage === 'success'} onClose={() => setStage('none')} labelledBy={okId} className="dlg-news dlg-ok">
        <CloseButton onClick={() => setStage('none')} />
        <div className="dlg-body center">
          <div className="ok-badge" aria-hidden="true">
            <span />
            <i>
              <Check size={26} stroke={2.2} />
            </i>
          </div>
          <h2 id={okId} className="dlg-title">
            {c.newsSuccessTitle}
          </h2>
          <p className="dlg-text" role="status">
            {c.newsSuccessText} <span className="muted">({email})</span>
          </p>
          {chosen.length > 0 && (
            <div className="chips center" aria-label="Your topics">
              {chosen.map((n) => (
                <span key={n} className="chip on">
                  {n}
                </span>
              ))}
            </div>
          )}
          <button type="button" className="btn btn-ghost btn-lg btn-block" onClick={() => setStage('none')} data-autofocus>
            Done
          </button>
        </div>
      </Dialog>
    </>
  );
}

export { KEYS };
