export default function Users() {
  return (
    <>
      <h1 className="c-h1">Users and roles</h1>
      <p className="c-lead">This version has one administrator. Role accounts come later.</p>
      <div className="c-card flush">
        <table className="c-table">
          <thead><tr><th scope="col">User</th><th scope="col">Role</th><th scope="col">Sign-in</th></tr></thead>
          <tbody>
            <tr><td><b>Administrator</b></td><td>Everything</td><td>The CMS password, set and reset in the admin (Settings, Website CMS)</td></tr>
          </tbody>
        </table>
      </div>
      <div className="c-card" style={{ marginTop: 24, maxWidth: 760 }}>
        <h2 className="c-h2" style={{ fontSize: 18 }}>Planned roles</h2>
        <ul className="c-rows">
          {[['Administrator', 'Everything'], ['Editor', 'Content and news'], ['Marshal', 'Scores only'], ['Starter', 'Tee sheet only']].map(([r, d]) => (
            <li key={r}><div><b>{r}</b><small>{d}</small></div></li>
          ))}
        </ul>
        <p className="c-muted small">To change the password, reset it in the admin and copy the new one from there. Until one has been set in the admin, the server&rsquo;s <code className="c-mono">CMS_PASSWORD</code> works. Sessions last eight hours.</p>
      </div>
    </>
  );
}
