import { connection } from 'next/server';
import { getContent, getSubmissions } from '@/lib/store';
import { json } from '@/lib/api';
import { daysFrom, lagosNow, slotsFor, summary } from '@/lib/availability';
import { backendGet } from '@/lib/backend';

type Slot = { time: string; state: 'open' | 'taken' };

/** GET /api/availability            -> summary for the hero (open today, next open time)
 *  GET /api/availability?date=YYYY-MM-DD -> every slot for that day
 *
 *  Reads the live tee-sheet from the backend; if that is unreachable it falls
 *  back to the site's own schedule so the page always answers. */
export async function GET(req: Request) {
  await connection();
  const c = await getContent();
  const now = lagosNow();
  const date = new URL(req.url).searchParams.get('date');
  const days = daysFrom(now.date, c.book.daysAhead);

  if (date) {
    if (!days.includes(date)) return json({ error: 'Date outside the booking window' }, 400);
    const live = await backendGet<{ date: string; slots: Slot[] }>(`/tee_times/public/availability/?date=${encodeURIComponent(date)}`, 15);
    if (live?.data?.slots) return json({ date, sample: false, slots: live.data.slots });
    const subs = await getSubmissions();
    return json({ date, sample: true, slots: slotsFor(c.book, date, subs.tee, now) });
  }

  const live = await backendGet<{ openToday: number; totalToday: number; next: { date: string; time: string } | null; days: string[] }>('/tee_times/public/availability/', 15);
  if (live?.data && typeof live.data.openToday === 'number') {
    const d = live.data;
    return json({ date: now.date, openToday: d.openToday, totalToday: d.totalToday, next: d.next, days: d.days?.length ? d.days : days, sample: false, status: c.home.hero.courseStatus });
  }
  const subs = await getSubmissions();
  return json({ ...summary(c.book, subs.tee, now), days, sample: true, status: c.home.hero.courseStatus });
}
