import type { Metadata } from 'next';
import './cms.css';

export const metadata: Metadata = { title: 'TYB IGRCC CMS', robots: { index: false, follow: false } };

export default function CmsLayout({ children }: { children: React.ReactNode }) {
  return <div className="cms-root">{children}</div>;
}
