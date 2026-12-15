import { requireAdmin } from '@/lib/api';
import { getSubmissions } from '@/lib/store';
import { toCsv } from '@/lib/csv';
import { json } from '@/lib/api';

export async function GET(_req: Request, ctx: { params: Promise<{ kind: string }> }) {
  const denied = await requireAdmin();
  if (denied) return denied;
  const { kind } = await ctx.params;
  const s = await getSubmissions();
  let rows: (string | number | boolean | null)[][];
  if (kind === 'tee-requests') {
    rows = [['Reference', 'Received', 'Status', 'Date', 'Time', 'Players', 'Guests', 'Type', 'Name', 'Member number', 'WhatsApp', 'Email', 'Handicap', 'Sample'], ...s.tee.map((r) => [r.ref, r.at, r.status, r.date, r.time, r.players, r.guests, r.kind, r.name, r.memberNumber, r.whatsapp, r.email, r.handicap, !!r.sample])];
  } else if (kind === 'subscribers') {
    rows = [['Email', 'Subscribed', 'Interests', 'Sample'], ...s.subscribers.map((r) => [r.email, r.at, r.interests.join('; '), !!r.sample])];
  } else {
    return json({ error: 'Unknown export' }, 404);
  }
  return new Response(toCsv(rows), {
    headers: { 'Content-Type': 'text/csv; charset=utf-8', 'Content-Disposition': `attachment; filename="tyb-${kind}.csv"`, 'Cache-Control': 'no-store' },
  });
}
