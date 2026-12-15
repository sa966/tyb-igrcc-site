'use client';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';

/** Re-reads the page's server data every few seconds while the tab is visible. */
export default function AutoRefresh({ every = 15000 }: { every?: number }) {
  const router = useRouter();
  useEffect(() => {
    const t = window.setInterval(() => {
      if (!document.hidden) router.refresh();
    }, every);
    return () => window.clearInterval(t);
  }, [router, every]);
  return null;
}
