'use client';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

export default function LoginForm() {
  const router = useRouter();
  const [pw, setPw] = useState('');
  const [show, setShow] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      const r = await fetch('/api/cms/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: pw }) });
      const j = (await r.json().catch(() => ({}))) as { error?: string };
      if (!r.ok) {
        setErr(j.error || 'Sign in failed.');
        return;
      }
      router.push('/cms');
      router.refresh();
    } catch {
      setErr("Can't connect to the server.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} noValidate>
      <div className={`c-field ${err ? 'bad' : ''}`}>
        <label htmlFor="pw">Password</label>
        <div className="c-pw">
          <input id="pw" className="c-input" type={show ? 'text' : 'password'} autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} aria-invalid={!!err} aria-describedby={err ? 'pw-e' : undefined} autoFocus />
          <button type="button" onClick={() => setShow(!show)} aria-pressed={show}>
            {show ? 'Hide' : 'Show'}
          </button>
        </div>
        {err && (
          <p id="pw-e" className="c-err" role="alert">
            {err}
          </p>
        )}
      </div>
      <button type="submit" className="c-btn primary lg block" disabled={busy || !pw}>
        {busy ? 'Signing in…' : 'Sign in'}
      </button>
    </form>
  );
}
