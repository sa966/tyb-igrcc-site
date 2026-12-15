'use client';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

export type Slot = { time: string; state: 'open' | 'taken' };
const WD = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];
export const weekday = (iso: string, long = false) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { weekday: long ? 'long' : 'short', timeZone: 'UTC' });
export const dayShort = (iso: string) => WD[new Date(`${iso}T12:00:00Z`).getUTCDay()];
export const dayNum = (iso: string) => String(Number(iso.slice(8, 10)));
export const prettyDate = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
const formatAbujaTime = (date: Date) =>
  new Intl.DateTimeFormat('en-US', { timeZone: 'Africa/Lagos', hour: 'numeric', minute: '2-digit', hour12: true }).format(date);
const formatAbujaDate = (date: Date) =>
  new Intl.DateTimeFormat('en-GB', { timeZone: 'Africa/Lagos', weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }).format(date);

/** Mini booking panel on the home hero. It hands the choice to the full booking page. */
export default function BookingPanel({ heading, days, sample, maxPlayers, className = '' }: { heading: string; days: string[]; sample: boolean; maxPlayers: number; className?: string }) {
  const router = useRouter();
  const [localTime, setLocalTime] = useState<{ text: string; date: string; iso: string } | null>(null);
  const [day, setDay] = useState(days[0] ?? '');
  const [players, setPlayers] = useState(2);
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [time, setTime] = useState('');
  const [err, setErr] = useState(false);
  const touched = useRef(false);

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setLocalTime({ text: formatAbujaTime(now), date: formatAbujaDate(now), iso: now.toISOString() });
    };
    updateTime();
    const timer = window.setInterval(updateTime, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!day) return;
    let live = true;
    setSlots(null);
    setErr(false);
    fetch(`/api/availability?date=${day}`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((j: { slots: Slot[] }) => {
        if (!live) return;
        // Nothing left today and the visitor has not chosen a day: move on to the next day with a time.
        if (!touched.current && !j.slots.some((s) => s.state === 'open') && days.indexOf(day) < days.length - 1) {
          setDay(days[days.indexOf(day) + 1]);
          return;
        }
        setSlots(j.slots);
        const first = j.slots.find((s) => s.state === 'open');
        setTime((t) => (j.slots.some((s) => s.time === t && s.state === 'open') ? t : first?.time ?? ''));
      })
      .catch(() => live && setErr(true));
    return () => {
      live = false;
    };
  }, [day, days]);

  const shown = useMemo(() => {
    if (!slots) return [];
    const i = Math.max(0, slots.findIndex((s) => s.state === 'open') - 1);
    return slots.slice(i, i + 6);
  }, [slots]);

  const go = () => router.push(`/book?date=${day}&time=${time}&players=${players}`);

  return (
    <div className={`panel ${className}`}>
      <div className="panel-local-time">
        <span>Abuja time now</span>
        <time dateTime={localTime?.iso} aria-live="off">{localTime?.text ?? '--:--'}</time>
        <time className="panel-local-date" dateTime={localTime?.iso}>{localTime?.date ?? '---'}</time>
      </div>
      <div className="panel-head">
        <h2>{heading}</h2>
        {sample && <span className="tag-sample">Sample</span>}
      </div>
      <div className="days" role="group" aria-label="Day">
        {days.slice(0, 5).map((d) => (
          <button key={d} type="button" className="day" aria-pressed={d === day} onClick={() => { touched.current = true; setDay(d); }} aria-label={`${prettyDate(d)}`}>
            <small>{dayShort(d)}</small>
            <b>{dayNum(d)}</b>
          </button>
        ))}
      </div>
      <div className="row-between" style={{ margin: '18px 0 0' }}>
        <span id="pp-label" style={{ color: 'var(--ink)' }}>
          Players
        </span>
        <div className="stepper" role="group" aria-labelledby="pp-label">
          <button type="button" aria-label="One fewer player" disabled={players <= 1} onClick={() => setPlayers(players - 1)}>
            −
          </button>
          <output aria-live="polite">{players}</output>
          <button type="button" aria-label="One more player" disabled={players >= maxPlayers} onClick={() => setPlayers(players + 1)}>
            +
          </button>
        </div>
      </div>
      <div className="times" role="group" aria-label="Times" aria-busy={!slots && !err}>
        {err && <p className="small" style={{ gridColumn: '1 / -1' }}>Times could not be loaded.</p>}
        {!slots && !err && Array.from({ length: 6 }, (_, i) => <span key={i} className="time skeleton" aria-hidden="true" />)}
        {shown.map((s) => (
          <button key={s.time} type="button" className="time" aria-pressed={s.time === time} disabled={s.state === 'taken'} onClick={() => setTime(s.time)}>
            {s.time}
          </button>
        ))}
      </div>
      <button type="button" className="btn btn-fill" onClick={go} disabled={!time}>
        Request tee time
      </button>
    </div>
  );
}
