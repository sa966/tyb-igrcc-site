import { redirect } from 'next/navigation';
import { connection } from 'next/server';
import Image from 'next/image';
import { isAdmin } from '@/lib/auth';
import LoginForm from '@/cms/LoginForm';

export default async function LoginPage() {
  await connection();
  if (await isAdmin()) redirect('/cms');
  return (
    <main className="c-login" id="main">
      <section className="c-login-card" aria-labelledby="li-h">
        <div className="c-login-brand">
          <Image src="/crest.png" alt="" width={44} height={44} priority />
          <div>
            <b>TYB IGRCC</b>
            <span>Admin</span>
          </div>
        </div>
        <h1 id="li-h">Sign in</h1>
        <p>Update the club’s website pages, photos and tee requests.</p>
        <LoginForm />
        <p className="c-muted small">Access is by invitation from a club administrator.</p>
      </section>
      <aside className="c-login-side" aria-hidden="true">
        <svg viewBox="0 0 600 600" fill="none">
          {Array.from({ length: 16 }, (_, i) => (
            <ellipse key={i} cx="300" cy="300" rx={40 + i * 17} ry={(40 + i * 17) * 0.82} stroke="#C9962B" strokeOpacity={0.5 - i * 0.025} />
          ))}
        </svg>
        <p>Come and Recreate.</p>
      </aside>
    </main>
  );
}
