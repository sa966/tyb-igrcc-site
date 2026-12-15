import { connection } from 'next/server';
import { getSubmissions } from '@/lib/store';
import { Badge } from '@/cms/ui';

export default async function Subscribers() {
  await connection();
  const s = await getSubmissions();
  const rows = [...s.subscribers].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <>
      <div className="c-head">
        <div>
          <h1 className="c-h1">Subscribers</h1>
          <p className="c-lead">People who signed up for club news from the popup or the footer.</p>
        </div>
        <a className="c-btn ghost" href="/api/cms/export/subscribers">Export CSV</a>
      </div>
      <div className="c-card flush">
        <table className="c-table">
          <caption className="sr-only">Newsletter subscribers</caption>
          <thead><tr><th scope="col">Email</th><th scope="col">Interests</th><th scope="col">Subscribed</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td><b>{r.email}</b> {r.sample && <Badge kind="sample">Sample</Badge>}</td>
                <td>{r.interests.length ? r.interests.join(', ') : <span className="c-muted">None chosen</span>}</td>
                <td>{new Date(r.at).toLocaleDateString('en-GB', { dateStyle: 'medium', timeZone: 'Africa/Lagos' })}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={3} className="c-muted">No subscribers yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
