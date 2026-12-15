import { json, requireAdmin, sameOrigin } from '@/lib/api';
import { logActivity, mutateSubs } from '@/lib/store';

/** Set the status of a tee-time request: new, confirmed or declined. */
export async function PATCH(req: Request) {
  if (!sameOrigin(req)) return json({ error: 'Cross-origin request refused' }, 403);
  const denied = await requireAdmin();
  if (denied) return denied;
  const { id, status } = (await req.json().catch(() => ({}))) as { id?: string; status?: string };
  if (!id || !['new', 'confirmed', 'declined'].includes(status ?? '')) return json({ error: 'id and status needed' }, 400);
  const ok = await mutateSubs((s) => {
    const r = s.tee.find((x) => x.id === id);
    if (!r) return false;
    r.status = status as 'new' | 'confirmed' | 'declined';
    return true;
  });
  if (!ok) return json({ error: 'Not found' }, 404);
  await logActivity(`Tee request ${id} set to ${status}`);
  return json({ ok: true });
}
