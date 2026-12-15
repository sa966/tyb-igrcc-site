import Link from 'next/link';

export function Arrow({ size = 16 }: { size?: number }) {
  return (
    <svg className="arrow" width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M1 8h13M9 2.5 14.5 8 9 13.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Check({ size = 16, stroke = 2.4 }: { size?: number; stroke?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="m2 8.6 3.6 3.6L14 3.6" stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

type L = { label: string; href: string };
const isExternal = (h: string) => /^https?:\/\//.test(h);

export function SmartLink({ href, className, children, ...rest }: { href: string; className?: string; children: React.ReactNode } & Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, 'href'>) {
  if (isExternal(href)) return <a href={href} className={className} target="_blank" rel="noopener noreferrer" {...rest}>{children}</a>;
  if (href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return <a href={href} className={className} {...rest}>{children}</a>;
  return <Link href={href} className={className} {...rest}>{children}</Link>;
}

export function LinkArrow({ to, tone }: { to: L; tone?: 'deep' }) {
  return (
    <SmartLink href={to.href} className={`link ${tone === 'deep' ? 'on-deep' : ''}`}>
      {to.label}
      <Arrow />
    </SmartLink>
  );
}

export function Btn({ to, kind = 'fill', large }: { to: L; kind?: 'fill' | 'ghost' | 'gold' | 'bone'; large?: boolean }) {
  return (
    <SmartLink href={to.href} className={`btn btn-${kind} ${large ? 'btn-lg' : ''}`}>
      {to.label}
    </SmartLink>
  );
}

/** Heading text with one italic gold word, used only in the hero, caddies and finale. */
export function Em({ children }: { children: React.ReactNode }) {
  return <em className="gold">{children}</em>;
}

/** Splits `text` around `word` and italicises the word. */
export function WithEm({ text, word }: { text: string; word: string }) {
  const i = word ? text.indexOf(word) : -1;
  if (i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <Em>{text.slice(i, i + word.length)}</Em>
      {text.slice(i + word.length)}
    </>
  );
}
