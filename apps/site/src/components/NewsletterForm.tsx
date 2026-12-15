'use client';
import { useId, useState } from 'react';
import { validEmail } from '@/lib/popup-logic';

type Copy = { eyebrow: string; title: string; text: string; interests: string[]; legend: string; button: string; fine: string };

/** Email + interest chips, validated here and again on the server. */
export default function NewsletterForm({ copy, onDone, headingId }: { copy: Copy; onDone: (email: string, interests: string[]) => void; headingId: string }) {
  const id = useId();
  const [email, setEmail] = useState('');
  const [picked, setPicked] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!validEmail(email)) {
      setError('That address looks incomplete. Check it and try again.');
      return;
    }
    setError('');
    setBusy(true);
    try {
      const r = await fetch('/api/subscribe', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: email.trim(), interests: picked }) });
      if (!r.ok) {
        const j = (await r.json().catch(() => ({}))) as { error?: string };
        setError(j.error || 'Something went wrong. Please try again.');
        return;
      }
      onDone(email.trim(), picked);
    } catch {
      setError('We could not reach the club. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <p className="eyebrow">{copy.eyebrow}</p>
      <h2 id={headingId} className="dlg-title">
        {copy.title}
      </h2>
      <p className="dlg-text">{copy.text}</p>
      <div className={`field ${error ? 'has-error' : ''}`}>
        <label htmlFor={`${id}-email`}>Email address</label>
        <input id={`${id}-email`} type="email" inputMode="email" autoComplete="email" placeholder="name@example.com" value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined} data-autofocus />
        {error && (
          <p id={`${id}-err`} className="field-err" role="alert">
            {error}
          </p>
        )}
      </div>
      <fieldset className="chips-set">
        <legend>{copy.legend}</legend>
        <div className="chips">
          {copy.interests.map((n) => {
            const on = picked.includes(n);
            return (
              <button key={n} type="button" className="chip" aria-pressed={on} onClick={() => setPicked(on ? picked.filter((x) => x !== n) : [...picked, n])}>
                {n}
              </button>
            );
          })}
        </div>
      </fieldset>
      <button type="submit" className="btn btn-fill btn-lg btn-block" disabled={busy}>
        {busy ? 'Sending…' : copy.button}
      </button>
      <p className="fine">{copy.fine}</p>
    </form>
  );
}
