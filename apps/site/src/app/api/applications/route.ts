import { connection } from 'next/server';
import { joinInput } from '@/lib/schema';
import { json, sameOrigin } from '@/lib/api';
import { TOO_MANY, clientIp, rateLimited } from '@/lib/limit';

const MAX_PHOTO = 5 * 1024 * 1024;

/** The membership form. The application is not stored here: it goes to the club's membership requests in the admin. */
export async function POST(req: Request) {
  await connection();
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  const ip = clientIp(req);
  if (rateLimited(`applications:${ip}`, 5, 3_600_000)) return json(TOO_MANY, 429);
  const base = (process.env.API_BASE_URL || '').replace(/\/$/, '');
  if (!base) return json({ error: 'Applications are paused. Please call the club.' }, 503);

  const form = await req.formData().catch(() => null);
  if (!form) return json({ error: 'Send the form' }, 400);
  const text = (k: string) => (typeof form.get(k) === 'string' ? (form.get(k) as string) : undefined);
  const parsed = joinInput.safeParse({
    planId: text('planId'), title: text('title'), firstName: text('firstName'), middleName: text('middleName'), lastName: text('lastName'),
    dateOfBirth: text('dateOfBirth'), gender: text('gender'), handicap: text('handicap'), email: text('email'), phone: text('phone'),
    proposer: text('proposer'), proposerNumber: text('proposerNumber'), seconder: text('seconder'), golf: text('golf'), consent: text('consent') === 'true',
  });
  if (!parsed.success) {
    return json({ error: 'Check the form', fields: Object.fromEntries(parsed.error.issues.map((i) => [String(i.path[0]), i.message])) }, 422);
  }
  const photo = form.get('photo');
  if (photo instanceof File && photo.size > 0 && (!photo.type.startsWith('image/') || photo.type === 'image/svg+xml' || photo.size > MAX_PHOTO)) {
    return json({ error: 'The photo must be a JPG, PNG or WebP of 5 MB or less', fields: { photo: 'invalid' } }, 422);
  }

  const d = parsed.data;
  // The backend has no proposer or seconder fields: keep what the applicant wrote as one note for the committee.
  const note = [d.proposer && `Proposer: ${d.proposer}${d.proposerNumber ? ` (${d.proposerNumber})` : ''}`, d.seconder && `Seconder: ${d.seconder}`, d.golf].filter(Boolean).join('\n').slice(0, 500);
  const changes: Record<string, unknown> = {
    first_name: d.firstName,
    last_name: d.lastName,
    date_of_birth: d.dateOfBirth,
    gender: d.gender,
    membership_plan_id: d.planId,
  };
  if (d.title) changes.title = d.title;
  if (d.middleName) changes.middle_name = d.middleName;
  if (d.handicap && Number.isFinite(Number(d.handicap))) changes.handicap = Number(d.handicap);
  if (note) changes.note = note;

  const out = new FormData();
  out.set('changes', JSON.stringify(changes));
  out.set('email', d.email);
  if (d.phone) out.set('phone', d.phone);
  if (photo instanceof File && photo.size > 0) out.set('photo', photo, photo.name || 'photo');

  try {
    const r = await fetch(`${base}/memberships/public/join/`, {
      method: 'POST',
      body: out,
      // The backend limits per address too, so it must see the visitor's, not ours.
      headers: { 'x-forwarded-for': ip, accept: 'application/json' },
      signal: AbortSignal.timeout(15000),
    });
    const j = (await r.json().catch(() => ({}))) as { message?: string; detail?: unknown; data?: { id?: string } };
    if (r.status === 429) return json(TOO_MANY, 429);
    if (!r.ok) return json({ error: typeof j.message === 'string' && j.message ? j.message : 'We could not send your application. Please check the form and try again.' }, r.status >= 500 ? 502 : 422);
    return json({ ok: true, ref: j.data?.id ?? 'sent' }, 201);
  } catch {
    return json({ error: 'We could not reach the club just now. Please try again in a moment.' }, 502);
  }
}
