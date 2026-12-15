import Link from "next/link";
import type { ReactNode } from "react";

const LINKS = [
  { href: "/privacy", label: "Privacy Policy" },
  { href: "/terms", label: "Terms of Use" },
  { href: "/club-rules", label: "Club Rules" },
  { href: "/delete-account", label: "Delete your account" },
];

/** Shared frame for the public legal pages and the deletion request page. */
export function LegalShell({
  title,
  updatedAt,
  current,
  children,
}: {
  title: string;
  updatedAt?: string | null;
  current: string;
  children: ReactNode;
}) {
  const updated = updatedAt ? new Date(updatedAt) : null;
  return (
    <div className="min-h-screen bg-background">
      <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 sm:py-14">
        <Link href="/" className="text-sm font-medium text-primary/70 transition hover:text-foreground">
          ← TYB International Golf &amp; Country Club
        </Link>
        <header className="mb-8 mt-6">
          <h1 className="text-3xl font-semibold text-foreground sm:text-4xl">{title}</h1>
          {updated && !Number.isNaN(updated.getTime()) ? (
            <p className="mt-2 text-sm text-muted-foreground">
              Last updated {updated.toLocaleDateString("en-GB", { year: "numeric", month: "long", day: "numeric" })}
            </p>
          ) : null}
        </header>
        <main className="rounded-lg border border-border bg-card p-5 sm:p-8">{children}</main>
        <nav aria-label="Legal pages" className="mt-8 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm">
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              aria-current={link.href === current ? "page" : undefined}
              className={link.href === current ? "font-semibold text-foreground" : "text-primary/70 transition hover:text-foreground"}
            >
              {link.label}
            </Link>
          ))}
        </nav>
      </div>
    </div>
  );
}
