'use client';
import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';
import { CheckField, TextField } from './Field';
import DropMoment from './DropMoment';
import { StorePill } from './Popups';
import { dayNum, dayShort, prettyDate, type Slot } from './BookingPanel';
import { Check } from './ui';
import type { Content } from '@/lib/schema';

type B = Content['book'];
type Step = 0 | 1 | 2 | 3 | 4;
const waOk = (v: string) => /^[0-9+() \-]{7,25}$/.test(v.trim());
const emailOk = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim());

function ics(date: string, time: string, ref: string) {
  const d = date.replace(/-/g, '');
  const t = time.replace(':', '') + '00';
  const endM = (Number(time.slice(0, 2)) * 60 + Number(time.slice(3)) + 270) % 1440;
  const end = `${String(Math.floor(endM / 60)).padStart(2, '0')}${String(endM % 60).padStart(2, '0')}00`;
  return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//TYB IGRCC//Tee time request//EN', 'BEGIN:VEVENT', `UID:${ref}@tyb-igrcc`, `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').slice(0, 15)}Z`, `DTSTART;TZID=Africa/Lagos:${d}T${t}`, `DTEND;TZID=Africa/Lagos:${d}T${end}`, 'SUMMARY:Golf at TYB (request, awaiting confirmation)', 'LOCATION:Mambilla Barracks\\, Abuja', `DESCRIPTION:Reference ${ref}. The starter confirms by WhatsApp.`, 'END:VEVENT', 'END:VCALENDAR'].join('\r\n');
}

export default function BookFlow({ book, days, initial, appStoreUrl, playStoreUrl, photo, summaryPhoto }: { book: B; days: string[]; initial: { date?: string; time?: string; players?: number }; appStoreUrl: string; playStoreUrl: string; photo: React.ReactNode; summaryPhoto?: React.ReactNode }) {
  const [step, setStep] = useState<Step>(1);
  const [date, setDate] = useState(initial.date && days.includes(initial.date) ? initial.date : days[0]);
  const [players, setPlayers] = useState(Math.min(book.maxPlayers, Math.max(1, initial.players ?? 2)));
  const [time, setTime] = useState(initial.time ?? '');
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [sample, setSample] = useState(book.sampleLabel);
  const [kind, setKind] = useState<'member' | 'visitor'>('member');
  const [f, setF] = useState({ name: '', memberNumber: '', whatsapp: '', email: '', handicap: '' });
  const [guests, setGuests] = useState(0);
  const [rules, setRules] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [ref, setRef] = useState('');
  const [nearest, setNearest] = useState<string[]>([]);
  const card = useRef<HTMLDivElement>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });

  useEffect(() => {
    let live = true;
    setSlots(null);
    fetch(`/api/availability?date=${date}`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((j: { slots: Slot[]; sample: boolean }) => {
        if (!live) return;
        setSlots(j.slots);
        setSample(j.sample);
        setTime((t) => (j.slots.some((s) => s.time === t && s.state === 'open') ? t : ''));
      })
      .catch(() => live && setSlots([]));
    return () => {
      live = false;
    };
  }, [date, step === 0]);

  const go = (s: Step) => {
    setStep(s);
    setError('');
    window.setTimeout(() => card.current?.scrollIntoView({ block: 'nearest', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }), 30);
  };

  function validateYou() {
    const e: Record<string, string> = {};
    if (f.name.trim().length < 2) e.name = 'Enter your full name.';
    if (!waOk(f.whatsapp)) e.whatsapp = 'Enter a number we can reach on WhatsApp.';
    if (f.email && !emailOk(f.email)) e.email = 'That email looks incomplete.';
    return e;
  }

  async function send() {
    if (!rules) {
      setErrors({ rules: 'Please confirm you have read the club rules.' });
      return;
    }
    setBusy(true);
    setError('');
    try {
      const r = await fetch('/api/tee-requests', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ date, time, players, kind, name: f.name, memberNumber: kind === 'member' ? f.memberNumber : '', whatsapp: f.whatsapp, email: f.email, handicap: f.handicap, guests, rules: true }),
      });
      const j = (await r.json().catch(() => ({}))) as { ref?: string; error?: string; nearest?: string[]; fields?: Record<string, string> };
      if (r.status === 409) {
        setNearest(j.nearest ?? []);
        go(0);
        return;
      }
      if (!r.ok) {
        setError(j.error || 'Something went wrong. Please try again.');
        if (j.fields) {
          setErrors(Object.fromEntries(Object.keys(j.fields).map((k) => [k, 'Check this field.'])));
          go(2);
        }
        return;
      }
      setRef(j.ref ?? '');
      go(4);
    } catch {
      setError('We could not reach the club. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }

  const heading: [string, string] = step === 4 ? [book.sentA, book.sentB] : step === 0 ? [book.wentA, book.wentB] : [book.headingA, book.headingB];
  const times = slots ?? [];
  const calHref = useMemo(() => (ref ? `data:text/calendar;charset=utf-8,${encodeURIComponent(ics(date, time, ref))}` : ''), [ref, date, time]);
  const stepList: [number, string][] = [[1, 'Time'], [2, 'You'], [3, 'Confirm']];

  return (
    <div className="book">
      <div className="book-left">
        <Link href="/" className="mono back">
          ← {book.back}
        </Link>
        <h1 className="book-h" aria-live="polite">
          {heading[0]}
          <br />
          {heading[1]}
        </h1>
        {step >= 1 && step <= 3 && (
          <ol className="stepper-bar" aria-label="Progress">
            {stepList.map(([n, label]) => (
              <li key={n} aria-current={step === n ? 'step' : undefined} className={step === n ? 'cur' : step > n ? 'done' : ''}>
                <span className="dot">{step > n ? <Check size={14} /> : n}</span>
                {label}
              </li>
            ))}
          </ol>
        )}
        <div className="sum">
          <div className="sum-photo">{summaryPhoto ?? photo}</div>
          <div className="sum-text">
            <span className="mono">{step === 4 ? 'Your request' : 'Your round'}</span>
            <strong>{prettyDate(date)}</strong>
            <p className={step === 0 ? 'bad' : ''}>{step === 0 ? `${time} · no longer available` : time ? `${time}  ·  ${players} ${players === 1 ? 'player' : 'players'}` : 'Choose a time'}</p>
            <p className="small">Eighteen holes · Mambilla Barracks</p>
          </div>
        </div>
        <div className="app-note">
          <p>{sample ? book.previewAppNote : book.appNote}</p>
          <div className="store-row">
            <StorePill top="Download on the" name="App Store" href={appStoreUrl} />
            <StorePill top="Get it on" name="Google Play" href={playStoreUrl} />
          </div>
        </div>
      </div>

      <div className="book-card" ref={card}>
        <div key={step} className="book-step">
          {step === 1 && (
            <>
              <div className="row-between">
                <h2 className="h3">{book.chooseTime}</h2>
                {sample && <span className="tag-sample">{book.sampleBadgeLabel}</span>}
              </div>
              <div className="days big" role="group" aria-label="Day" style={{ marginTop: 22 }}>
                {days.map((d) => (
                  <button key={d} type="button" className="day" aria-pressed={d === date} aria-label={prettyDate(d)} onClick={() => setDate(d)}>
                    <small>{dayShort(d)}</small>
                    <b>{dayNum(d)}</b>
                  </button>
                ))}
              </div>
              <div className="row-between" style={{ margin: '30px 0 8px' }}>
                <div>
                  <span id="pl" className="lbl" style={{ fontSize: 16 }}>
                    Players
                  </span>
                  <span className="small" style={{ marginLeft: 12 }}>
                    {book.playersHelp}
                  </span>
                </div>
                <div className="stepper" role="group" aria-labelledby="pl">
                  <button type="button" aria-label="One fewer player" disabled={players <= 1} onClick={() => setPlayers(players - 1)}>
                    −
                  </button>
                  <output aria-live="polite">{players}</output>
                  <button type="button" aria-label="One more player" disabled={players >= book.maxPlayers} onClick={() => setPlayers(players + 1)}>
                    +
                  </button>
                </div>
              </div>
              <p className="lbl" style={{ fontSize: 16, margin: '26px 0 12px' }} id="at">
                Available times
              </p>
              <div className="times big" role="group" aria-labelledby="at" aria-busy={!slots}>
                {!slots && Array.from({ length: 12 }, (_, i) => <span key={i} className="time skeleton" aria-hidden="true" />)}
                {times.map((s) => (
                  <button key={s.time} type="button" className="time" disabled={s.state === 'taken'} aria-pressed={s.time === time} onClick={() => setTime(s.time)}>
                    {s.time}
                    {s.state === 'taken' && <span className="sr-only"> taken</span>}
                  </button>
                ))}
              </div>
              <ul className="legend" aria-hidden="true">
                <li><i className="o" />Open</li>
                <li><i className="t" />Taken</li>
                <li><i className="s" />Your choice</li>
              </ul>
              <button type="button" className="btn btn-fill btn-lg btn-block" disabled={!time} onClick={() => go(2)}>
                Continue
              </button>
              {sample && <p className="fine">{book.sampleNote}</p>}
            </>
          )}

          {step === 2 && (
            <>
              <h2 className="h3">{book.whoHeading}</h2>
              <div className="seg" role="group" aria-label="You are" style={{ margin: '22px 0 24px' }}>
                <button type="button" aria-pressed={kind === 'member'} onClick={() => setKind('member')}>
                  Member
                </button>
                <button type="button" aria-pressed={kind === 'visitor'} onClick={() => setKind('visitor')}>
                  Visitor
                </button>
              </div>
              <div className="form-grid">
                <TextField label="Full name" name="name" autoComplete="name" value={f.name} onChange={set('name')} error={errors.name} />
                {kind === 'member' ? (
                  <TextField label="Member number" name="memberNumber" placeholder="TYB-0000" value={f.memberNumber} onChange={set('memberNumber')} />
                ) : (
                  <TextField label="Introduced by (member)" name="memberNumber" placeholder="Optional" value={f.memberNumber} onChange={set('memberNumber')} />
                )}
                <TextField label="WhatsApp number" name="whatsapp" type="tel" inputMode="tel" autoComplete="tel" placeholder="0803 000 0000" value={f.whatsapp} onChange={set('whatsapp')} error={errors.whatsapp} />
                <TextField label="Email" name="email" type="email" inputMode="email" autoComplete="email" placeholder="name@example.com" value={f.email} onChange={set('email')} error={errors.email} help="Optional" />
                <TextField label="Handicap index" name="handicap" inputMode="decimal" placeholder="Optional" value={f.handicap} onChange={set('handicap')} help="Optional for members." />
                <div className="field">
                  <label htmlFor="guests">Guests</label>
                  <select id="guests" value={guests} onChange={(e) => setGuests(Number(e.target.value))}>
                    {Array.from({ length: Math.min(players, 4) }, (_, i) => (
                      <option key={i} value={i}>
                        {i === 0 ? 'No guests' : `${i} ${i === 1 ? 'guest' : 'guests'}`}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="btn-pair">
                <button type="button" className="btn btn-ghost btn-lg" onClick={() => go(1)}>
                  Back
                </button>
                <button type="button" className="btn btn-fill btn-lg" onClick={() => { const e = validateYou(); setErrors(e); if (!Object.keys(e).length) go(3); }}>
                  Review request
                </button>
              </div>
            </>
          )}

          {step === 3 && (
            <>
              <h2 className="h3">{book.confirmHeading}</h2>
              <dl className="review">
                {[
                  ['Date', prettyDate(date), 1],
                  ['Time', time, 1],
                  ['Players', `${players}${guests ? `, including ${guests} ${guests === 1 ? 'guest' : 'guests'}` : ''}`, 1],
                  ['Name', `${f.name}, ${kind}`, 2],
                  ['WhatsApp', f.whatsapp, 2],
                  ['Email', f.email || 'Not given', 2],
                ].map(([k, v, s]) => (
                  <div key={k as string}>
                    <dt className="mono">{k}</dt>
                    <dd>{v}</dd>
                    <button type="button" className="edit" onClick={() => go(s as Step)}>
                      Edit<span className="sr-only"> {k}</span>
                    </button>
                  </div>
                ))}
              </dl>
              <CheckField checked={rules} onChange={(v) => { setRules(v); setErrors({}); }} error={errors.rules}>
                {book.rulesLabel}
              </CheckField>
              <p className="small" style={{ margin: '12px 0 22px' }}>
                {book.afterNote}
              </p>
              {error && (
                <p className="form-err" role="alert">
                  {error}
                </p>
              )}
              <div className="btn-pair">
                <button type="button" className="btn btn-ghost btn-lg" onClick={() => go(2)}>
                  Back
                </button>
                <button type="button" className="btn btn-fill btn-lg" onClick={send} disabled={busy}>
                  {busy ? 'Sending…' : 'Send request'}
                </button>
              </div>
            </>
          )}

          {step === 4 && (
            <div className="sent" role="status">
              <DropMoment trigger="manual" play={1} variant="check" eyebrow={book.sentEyebrow} big={<span className="refbig">{ref}</span>} line={book.sentLine} />
              <h2 className="h3" style={{ marginTop: 26 }}>
                {book.sentHeading}
              </h2>
              <p>{book.sentText}</p>
              <span className="ref">{ref}</span>
              <div className="btn-pair" style={{ marginTop: 22 }}>
                <a className="btn btn-ghost btn-lg" href={calHref} download={`tyb-golf-${date}.ics`}>
                  Add to calendar
                </a>
                <Link className="btn btn-fill btn-lg" href="/">
                  {book.back}
                </Link>
              </div>
            </div>
          )}

          {step === 0 && (
            <>
              <div className="notice" role="alert">
                <b>
                  {time} on {prettyDate(date).split(' ')[0]} was just taken.
                </b>
                <p>{book.takenText}</p>
              </div>
              <h2 className="h3" style={{ fontSize: 18, marginTop: 28 }}>{book.nearestHeading}</h2>
              <div className="times big" style={{ marginTop: 14 }}>
                {nearest.length ? (
                  nearest.map((t) => (
                    <button key={t} type="button" className="time" onClick={() => { setTime(t); go(3); }}>
                      {t}
                    </button>
                  ))
                ) : (
                  <p className="small" style={{ gridColumn: '1 / -1' }}>{book.noOtherTimes}</p>
                )}
              </div>
              <h2 className="h3" style={{ fontSize: 18, marginTop: 28 }}>{book.anotherDay}</h2>
              <div className="days big" style={{ marginTop: 14 }}>
                {days.filter((d) => d !== date).slice(0, 5).map((d) => (
                  <button key={d} type="button" className="day" aria-label={prettyDate(d)} onClick={() => { setDate(d); setTime(''); go(1); }}>
                    <small>{dayShort(d)}</small>
                    <b>{dayNum(d)}</b>
                  </button>
                ))}
              </div>
              <p className="small" style={{ margin: '24px 0 20px' }}>{book.waitingNote}</p>
              <button type="button" className="btn btn-fill btn-lg btn-block" onClick={() => { setTime(''); go(1); }}>
                {book.chooseAnother}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
