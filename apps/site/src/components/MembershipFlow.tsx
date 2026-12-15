'use client';
import { useEffect, useRef, useState } from 'react';
import { CheckField, TextField } from './Field';
import DropMoment from './DropMoment';
import type { Content } from '@/lib/schema';
import type { Plan } from '@/lib/plans.shared';

type M = Content['membership'];
const waOk = (v: string) => /^[0-9+() \-]{7,25}$/.test(v.trim());
const emailOk = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim());

/** The club's plans (read from the admin) and the application form. Choosing a plan fills the form; the form posts to /api/applications, which hands it to the admin's membership requests. */
export default function MembershipFlow({ m, plans }: { m: M; plans: Plan[] | null }) {
  const list = plans ?? [];
  const [plan, setPlan] = useState(list[0]?.id ?? '');
  const [f, setF] = useState({ firstName: '', lastName: '', dateOfBirth: '', gender: '', phone: '', email: '', handicap: '', proposer: '', proposerNumber: '', seconder: '', golf: '' });
  const [photo, setPhoto] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<string | null>(null);
  const [formError, setFormError] = useState('');
  const form = useRef<HTMLFormElement>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const chosen = list.find((p) => p.id === plan) ?? list[0];
  const previewOnly = list.some((p) => p.previewOnly);

  useEffect(() => {
    if (sent) document.getElementById('apply')?.scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }, [sent]);

  function validate() {
    const e: Record<string, string> = {};
    if (!f.firstName.trim()) e.firstName = 'Enter your first name.';
    if (!f.lastName.trim()) e.lastName = 'Enter your surname.';
    const dob = new Date(f.dateOfBirth);
    if (!f.dateOfBirth || Number.isNaN(dob.getTime()) || dob > new Date() || dob.getFullYear() < 1900) e.dateOfBirth = 'Enter your date of birth.';
    if (f.gender !== 'male' && f.gender !== 'female') e.gender = 'Choose one.';
    if (f.phone.trim() && !waOk(f.phone)) e.phone = 'Enter a number we can reach on WhatsApp.';
    if (!emailOk(f.email)) e.email = 'Enter an email address, like name@example.com.';
    if (photo && (!photo.type.startsWith('image/') || photo.size > 5 * 1024 * 1024)) e.photo = 'Choose a photo (JPG, PNG or WebP) of 5 MB or less.';
    if (!consent) e.consent = 'Please agree so we can look at your application.';
    return e;
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    setFormError('');
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length || !chosen || chosen.previewOnly) {
      form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
      return;
    }
    setBusy(true);
    try {
      const body = new FormData();
      body.set('planId', chosen.id);
      for (const [k, v] of Object.entries(f)) body.set(k, v);
      body.set('consent', 'true');
      if (photo) body.set('photo', photo);
      const r = await fetch('/api/applications', { method: 'POST', body });
      const j = (await r.json().catch(() => ({}))) as { ref?: string; error?: string; fields?: Record<string, string> };
      if (!r.ok) {
        if (j.fields) setErrors(Object.fromEntries(Object.keys(j.fields).map((k) => [k, k === 'email' ? 'Enter an email address, like name@example.com.' : k === 'phone' ? 'Enter a number we can reach on WhatsApp.' : 'Check this field.'])));
        setFormError(j.error || 'Something went wrong. Please try again.');
        return;
      }
      setSent(j.ref ?? 'sent');
    } catch {
      setFormError('We could not reach the club. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="section" id="plans" aria-labelledby="plans-h">
        <div className="wrap">
          <p className="eyebrow">{m.plansEyebrow}</p>
          <h2 id="plans-h" className="h2">
            {m.plansHeading}
          </h2>
          {list.length === 0 ? <p className="empty">{m.plansEmpty}</p> : previewOnly && <p className="empty" role="status">{m.previewPlansNote}</p>}
          <ul className="plans">
            {list.map((p) => (
              <li key={p.id}>
                <div className="plan" data-sel={p.id === plan}>
                  <span className="sel">{p.id === plan ? 'Your plan' : ''}</span>
                  <h3>{p.name}</h3>
                  {p.description && <span className="aud">{p.description}</span>}
                  {p.benefits.length > 0 && (
                    <ul>
                      {p.benefits.map((pt) => (
                        <li key={pt}>{pt}</li>
                      ))}
                    </ul>
                  )}
                  <button type="button" className="btn plan-pick" aria-pressed={p.id === plan} onClick={() => { setPlan(p.id); document.getElementById('apply')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }}>
                    {p.id === plan ? 'Selected' : 'Apply'}<span className="sr-only"> for the {p.name} plan</span>
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <p className="small" style={{ marginTop: 22 }}>
            {m.plansNote}
          </p>
        </div>
      </section>

      <section className="section" id="apply" aria-labelledby="apply-heading">
        <div className="wrap">
          <div className="apply" tabIndex={-1}>
            <div>
              <p className="eyebrow">{m.formEyebrow}</p>
              <h2 id="apply-heading">
                {m.formHeadingA}
                <br />
                {m.formHeadingB}
              </h2>
              {chosen ? (
                <div className="chosen">
                  <span className="mono">Your plan</span>
                  <strong>{chosen.name}</strong>
                  <span>{chosen.description}</span>
                  <button type="button" onClick={() => document.getElementById('plans')?.scrollIntoView({ behavior: 'smooth' })}>
                    Change plan
                  </button>
                  {previewOnly && <p className="small" role="status">{m.previewFormNote}</p>}
                </div>
              ) : (
                <p className="small" role="status">{`${m.plansEmpty} You can complete your details, but the application cannot be submitted until a plan is available.`}</p>
              )}
              <ol className="flow-steps">
                {m.formSteps.map((s, i) => (
                  <li key={s}>
                    <span className="n">{i + 1}</span>
                    {s}
                    {i < 2 && <span className="state">{i === 0 ? 'Now' : 'Next'}</span>}
                  </li>
                ))}
              </ol>
              <p className="small" style={{ marginTop: 18 }}>
                {m.formNote}
              </p>
            </div>

            {sent ? (
              <div className="sent" role="status">
                <DropMoment trigger="manual" play={1} variant="check" eyebrow={m.dropLabel} big={m.successTitle} line={m.dropLine} />
                <h3 style={{ marginTop: 28 }}>{m.successTitle}</h3>
                <p>{m.successText}</p>
                {sent !== 'sent' && <span className="ref">{sent.slice(0, 8).toUpperCase()}</span>}
              </div>
            ) : (
              <form ref={form} onSubmit={submit} noValidate aria-label="Membership application">
                <div className="form-grid">
                  <TextField label="First name" name="firstName" autoComplete="given-name" value={f.firstName} onChange={set('firstName')} error={errors.firstName} />
                  <TextField label="Surname" name="lastName" autoComplete="family-name" value={f.lastName} onChange={set('lastName')} error={errors.lastName} />
                  <TextField label="Date of birth" name="dateOfBirth" type="date" autoComplete="bday" value={f.dateOfBirth} onChange={set('dateOfBirth')} error={errors.dateOfBirth} />
                  <div className={`field ${errors.gender ? 'has-error' : ''}`}>
                    <label htmlFor="gender">Gender</label>
                    <select id="gender" name="gender" value={f.gender} onChange={set('gender')} aria-invalid={!!errors.gender}>
                      <option value="">Choose</option>
                      <option value="male">Male</option>
                      <option value="female">Female</option>
                    </select>
                    {errors.gender && <p className="field-err" role="alert">{errors.gender}</p>}
                  </div>
                  <TextField label="WhatsApp number" name="phone" type="tel" inputMode="tel" autoComplete="tel" placeholder="0803 000 0000" value={f.phone} onChange={set('phone')} error={errors.phone} />
                  <TextField label="Email" name="email" type="email" inputMode="email" autoComplete="email" placeholder="name@example.com" value={f.email} onChange={set('email')} error={errors.email} />
                  <TextField label="Handicap (if you have one)" name="handicap" inputMode="decimal" value={f.handicap} onChange={set('handicap')} />
                  <div className={`field ${errors.photo ? 'has-error' : ''}`}>
                    <label htmlFor="photo">Photo (optional)</label>
                    <input id="photo" name="photo" type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} aria-invalid={!!errors.photo} style={{ paddingTop: 14 }} />
                    {errors.photo && <p className="field-err" role="alert">{errors.photo}</p>}
                  </div>
                  <p className="form-sub">Who is introducing you</p>
                  <TextField label="Proposer’s name" name="proposer" placeholder="A member of the club" value={f.proposer} onChange={set('proposer')} />
                  <TextField label="Proposer’s member number" name="proposerNumber" placeholder="TYB-0000" value={f.proposerNumber} onChange={set('proposerNumber')} />
                  <TextField className="full" label="Seconder’s name" name="seconder" placeholder="Optional, we can help you find one" value={f.seconder} onChange={set('seconder')} />
                  <TextField className="full" as="textarea" label="Tell us about your golf" name="golf" placeholder="How long you have played, your handicap if you have one." value={f.golf} onChange={set('golf')} />
                </div>
                <CheckField checked={consent} onChange={setConsent} error={errors.consent}>
                  {m.consent}
                </CheckField>
                <button type="submit" className="btn btn-fill btn-lg btn-block" style={{ marginTop: 22 }} disabled={busy || !chosen || chosen.previewOnly}>
                  {busy ? 'Sending…' : m.submit}
                </button>
                {formError && (
                  <p className="form-err" role="alert">
                    {formError}
                  </p>
                )}
                <p className="fine">{m.fine}</p>
              </form>
            )}
          </div>
          <p style={{ marginTop: 32 }}>{m.talk}</p>
        </div>
      </section>
    </>
  );
}
