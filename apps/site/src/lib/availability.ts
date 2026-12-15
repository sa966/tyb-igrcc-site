import type { Content, TeeRequest } from './schema';

export type Slot = { time: string; state: 'open' | 'taken' };

const pad = (n: number) => String(n).padStart(2, '0');
export function toMinutes(hhmm: string) {
  const [h, m] = hhmm.split(':').map(Number);
  return h * 60 + m;
}
export const fromMinutes = (m: number) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;

export function allTimes(book: Content['book']): string[] {
  const out: string[] = [];
  for (let m = toMinutes(book.firstTee); m <= toMinutes(book.lastTee); m += book.intervalMinutes) out.push(fromMinutes(m));
  return out;
}

/** Days offered, as ISO dates, starting at `today` (YYYY-MM-DD, Nigeria time). */
export function daysFrom(today: string, count: number): string[] {
  const [y, m, d] = today.split('-').map(Number);
  return Array.from({ length: count }, (_, i) => {
    const dt = new Date(Date.UTC(y, m - 1, d + i));
    return `${dt.getUTCFullYear()}-${pad(dt.getUTCMonth() + 1)}-${pad(dt.getUTCDate())}`;
  });
}

/** Today in Abuja (Africa/Lagos, UTC+1) as YYYY-MM-DD and HH:MM. */
export function lagosNow(now = new Date()) {
  const shifted = new Date(now.getTime() + 60 * 60 * 1000);
  const date = `${shifted.getUTCFullYear()}-${pad(shifted.getUTCMonth() + 1)}-${pad(shifted.getUTCDate())}`;
  return { date, time: `${pad(shifted.getUTCHours())}:${pad(shifted.getUTCMinutes())}` };
}

/** A time is taken if blocked in the CMS (every day "HH:MM" or one day "YYYY-MM-DD HH:MM") or already requested and not declined. */
export function slotsFor(book: Content['book'], date: string, requests: Pick<TeeRequest, 'date' | 'time' | 'status'>[], now = lagosNow()): Slot[] {
  return allTimes(book).map((time) => {
    const blocked = book.blocked.includes(time) || book.blocked.includes(`${date} ${time}`);
    const requested = requests.some((r) => r.date === date && r.time === time && r.status !== 'declined');
    const past = date < now.date || (date === now.date && time <= now.time);
    return { time, state: blocked || requested || past ? 'taken' : 'open' };
  });
}

export function nearestOpen(slots: Slot[], time: string, n = 3): string[] {
  const t = toMinutes(time);
  return slots
    .filter((s) => s.state === 'open')
    .sort((a, b) => Math.abs(toMinutes(a.time) - t) - Math.abs(toMinutes(b.time) - t))
    .slice(0, n)
    .map((s) => s.time)
    .sort();
}

export function summary(book: Content['book'], requests: Pick<TeeRequest, 'date' | 'time' | 'status'>[], now = lagosNow()) {
  const days = daysFrom(now.date, book.daysAhead);
  const today = slotsFor(book, now.date, requests, now);
  const open = today.filter((s) => s.state === 'open');
  let next: { date: string; time: string } | null = null;
  for (const d of days) {
    const o = slotsFor(book, d, requests, now).find((s) => s.state === 'open');
    if (o) {
      next = { date: d, time: o.time };
      break;
    }
  }
  return { date: now.date, openToday: open.length, totalToday: today.length, next };
}
