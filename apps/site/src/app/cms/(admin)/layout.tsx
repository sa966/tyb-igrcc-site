import { redirect } from 'next/navigation';
import { connection } from 'next/server';
import Shell from '@/cms/Shell';
import { isAdmin } from '@/lib/auth';

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  await connection();
  if (!(await isAdmin())) redirect('/cms/login');
  return <Shell>{children}</Shell>;
}
