'use client';
import Link from 'next/link';
import Image from 'next/image';
import { usePathname, useRouter } from 'next/navigation';
import { useState } from 'react';
import { DocProvider } from './useDoc';
import { Toast } from './ui';

const NAV: [string, [string, string][]][] = [
  ['Overview', [['Dashboard', '/cms']]],
  ['Content', [['Pages', '/cms/pages'], ['Media library', '/cms/media']]],
  ['Club', [['Tee sheet', '/cms/tee-sheet'], ['Subscribers', '/cms/subscribers'], ['Managed in the admin', '/cms/managed']]],
  ['Site', [['Navigation and footer', '/cms/navigation'], ['Brand and SEO', '/cms/brand'], ['Users and roles', '/cms/users']]],
];
const flat = NAV.flatMap(([, i]) => i);

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const here = flat.filter(([, h]) => (h === '/cms' ? path === '/cms' : path === h || path.startsWith(h + '/'))).sort((a, b) => b[1].length - a[1].length)[0];

  async function signOut() {
    await fetch('/api/cms/logout', { method: 'POST' });
    router.push('/cms/login');
    router.refresh();
  }

  return (
    <DocProvider>
      <div className={`cms ${open ? 'nav-open' : ''}`}>
        <a href="#cms-main" className="skip">Skip to content</a>
        <aside className="c-side" aria-label="CMS">
          <Link href="/cms" className="c-brand">
            <Image src="/crest.png" alt="" width={30} height={30} />
            <span>
              TYB IGRCC<small>Admin</small>
            </span>
          </Link>
          <nav>
            {NAV.map(([group, items]) => (
              <div key={group} className="c-group-nav">
                <p>{group}</p>
                {items.map(([label, href]) => (
                  <Link key={href} href={href} aria-current={here?.[1] === href ? 'page' : undefined} onClick={() => setOpen(false)}>
                    {label}
                  </Link>
                ))}
              </div>
            ))}
          </nav>
          <div className="c-user">
            <b>Administrator</b>
            <button type="button" onClick={signOut}>Sign out</button>
          </div>
        </aside>
        <div className="c-body">
          <div className="c-top">
            <button type="button" className="c-menu" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>
              <span /><span /><span />
            </button>
            <p className="c-crumb">
              {here && here[1] !== '/cms' ? <><span>CMS</span> / <b>{here[0]}</b></> : <b>Dashboard</b>}
            </p>
            <div className="c-top-actions">
              <a className="c-btn ghost sm" href="/" target="_blank" rel="noopener noreferrer">View site</a>
            </div>
          </div>
          <main id="cms-main" className="c-main">{children}</main>
        </div>
        <Toast />
      </div>
    </DocProvider>
  );
}
