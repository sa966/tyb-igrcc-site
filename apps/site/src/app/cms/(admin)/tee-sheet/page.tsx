import { connection } from 'next/server';
import { getContent, getSubmissions } from '@/lib/store';
import { daysFrom, lagosNow, slotsFor } from '@/lib/availability';
import TeeStatus from '@/cms/TeeStatus';
import { Badge } from '@/cms/ui';

export default async function TeeSheet() {
  await connection();
  const [c, s] = await Promise.all([getContent(), getSubmissions()]);
  const rows = [...s.tee].sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));
  const now = lagosNow();
  const today = slotsFor(c.book, now.date, s.tee, now);
  return (
    <>
      <div className="c-head">
        <div>
          <h1 className="c-h1">Tee sheet</h1>
          <p className="c-lead">Requests from the booking form. Confirm or decline each one; declined times open up again on the site. Times can be blocked under Pages › Book a tee time › Blocked times.</p>
        </div>
        <a className="c-btn ghost" href="/api/cms/export/tee-requests">Export CSV</a>
      </div>
      <div className="c-two wide-left">
        <div className="c-card flush">
          <table className="c-table">
            <caption className="sr-only">Tee time requests</caption>
            <thead><tr><th scope="col">When</th><th scope="col">Who</th><th scope="col">Players</th><th scope="col">Reference</th><th scope="col">Status</th></tr></thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id}>
                  <td><b>{t.date}</b><small className="c-mono">{t.time}</small></td>
                  <td>{t.name} {t.sample && <Badge kind="sample">Sample</Badge>}<small>{t.kind === 'member' ? `Member ${t.memberNumber || ''}` : 'Visitor'} · {t.whatsapp}</small></td>
                  <td>{t.players}{t.guests ? ` (${t.guests} guest${t.guests > 1 ? 's' : ''})` : ''}</td>
                  <td className="c-mono">{t.ref}</td>
                  <td><TeeStatus id={t.id} status={t.status} /></td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={5} className="c-muted">No requests yet.</td></tr>}
            </tbody>
          </table>
        </div>
        <aside className="c-card">
          <h2 className="c-h2" style={{ fontSize: 18 }}>Today, {now.date}</h2>
          <ul className="c-slots">
            {today.map((t) => (
              <li key={t.time} data-s={t.state}><span className="c-mono">{t.time}</span><span>{t.state === 'open' ? 'Open' : 'Taken'}</span></li>
            ))}
          </ul>
          <p className="c-muted small">The window is {daysFrom(now.date, c.book.daysAhead).length} days. {c.book.sampleLabel ? 'Public availability is labelled as sample.' : ''}</p>
        </aside>
      </div>
    </>
  );
}
