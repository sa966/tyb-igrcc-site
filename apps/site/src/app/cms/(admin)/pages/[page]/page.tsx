import { notFound } from 'next/navigation';
import { PAGES } from '@/cms/pages';
import PageEditor from '@/cms/PageEditor';

export default async function EditPage({ params }: { params: Promise<{ page: string }> }) {
  const { page } = await params;
  const p = PAGES.find((x) => x.key === page);
  if (!p) notFound();
  return <PageEditor pageKey={p.key} title={p.title} path={p.path} omit={p.omit ?? []} />;
}
