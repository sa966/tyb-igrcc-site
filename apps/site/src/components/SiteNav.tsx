'use client';
import Link from 'next/link';
import Image from 'next/image';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';

type Item = { label: string; href: string };

export default function SiteNav({ brand, crest, crestAlt, items, cta }: { brand: string; crest: string; crestAlt: string; items: Item[]; cta: Item }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [past, setPast] = useState(false);
  // Over the home photograph the glass bar is light on dark; once the page scrolls past it, it turns dark on light.
  useEffect(() => {
    const f = () => {
      const r = document.getElementById('round')?.getBoundingClientRect();
      const overRound = !!r && r.top < 60 && r.bottom > 60;
      setPast(window.scrollY > window.innerHeight * 0.55 && !overRound);
    };
    f();
    window.addEventListener('scroll', f, { passive: true });
    return () => window.removeEventListener('scroll', f);
  }, []);
  // Close the menu whenever the page changes.
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('keydown', k);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', k);
      document.body.style.overflow = '';
    };
  }, [open]);
  const cur = (h: string) => (h === '/' ? pathname === '/' : pathname === h || pathname.startsWith(h + '/'));
  return (
    <header className={`header ${open ? 'menu-open' : ''} ${pathname === '/' && !past ? 'on-photo' : ''}`}>
      <div className="wrap header-in">
        <Link href="/" className="brand" aria-label={`${brand}, home`}>
          <Image src={crest} alt={crestAlt} width={40} height={40} priority />
          <span>{brand}</span>
        </Link>
        <nav className="nav" aria-label="Main">
          {items.map((i) => (
            <Link key={i.href} href={i.href} className="nl" aria-current={cur(i.href) ? 'page' : undefined}>
              {i.label}
            </Link>
          ))}
          <Link href={cta.href} className="btn btn-fill">
            {cta.label}
          </Link>
        </nav>
        <button type="button" className="menu-btn" aria-expanded={open} aria-controls="sheet-nav" aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>
          <span />
          <span />
        </button>
      </div>
      <div id="sheet-nav" className="sheet-nav" aria-hidden={!open} {...(open ? {} : { inert: true })}>
        {items.map((i) => (
          <Link key={i.href} href={i.href} className="sl" aria-current={cur(i.href) ? 'page' : undefined} onClick={() => setOpen(false)}>
            {i.label}
          </Link>
        ))}
        <Link href={cta.href} className="btn btn-bone btn-lg" onClick={() => setOpen(false)}>
          {cta.label}
        </Link>
      </div>
    </header>
  );
}
