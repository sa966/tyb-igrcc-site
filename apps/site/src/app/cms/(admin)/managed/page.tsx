import { connection } from 'next/server';

const admin = () => (process.env.ADMIN_URL || '').replace(/\/$/, '');

/** What the website shows but the admin owns: one place to edit it, so the two can never disagree. */
export default async function Managed() {
  await connection();
  const base = admin();
  const items: [string, string, string, string][] = [
    ['Club news', 'Posts, photos, pinning and publishing. The website’s news page and the home page read the published posts live.', '/club-news', 'Open club news'],
    ['Tournaments and scores', 'Tournaments, entries and live scoring. The website shows the real leaderboard and sends “Tournaments” to the public scoreboard.', '/tournaments', 'Open tournaments'],
    ['Membership plans and applications', 'Plans and fees are the ones the website lists. Applications from the website land in Memberships, Requests.', '/memberships', 'Open memberships'],
    ['The CMS password', 'Reset it and copy the new one in Settings, Website CMS.', '/settings', 'Open settings'],
  ];
  return (
    <>
      <h1 className="c-h1">Managed in the admin</h1>
      <p className="c-lead">These live in the club’s admin, not here. The website reads them from there, so there is one copy and nothing to keep in step.</p>
      <ul className="c-rows c-card">
        {items.map(([t, d, path, cta]) => (
          <li key={t}>
            <div>
              <b>{t}</b>
              <small>{d}</small>
            </div>
            {base ? (
              <a className="c-btn primary sm" href={base + path} target="_blank" rel="noopener noreferrer">
                {cta}
              </a>
            ) : (
              <span className="c-muted small">Set ADMIN_URL on the server to link here</span>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
