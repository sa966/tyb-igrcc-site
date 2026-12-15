"""Self-contained HTML spectator page for the "Follow my round" share link.

No build step, no external assets — this is the only HTML-rendering surface
in this API, so it stays a single inline template rather than pulling in a
templating engine for one page. It fetches the public
`GET /api/v1/rounds/{round_id}/follow/` endpoint on load and polls it while
the round is in progress.
"""

import json


def render_follow_page(round_id: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Follow along · TYB</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; min-height: 100vh; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #F4EFE6; color: #1B2A22;
  }}
  header {{
    background: linear-gradient(135deg, #2E8B57, #1B5E3A, #0D3B20);
    color: #fff; padding: 28px 20px 44px;
  }}
  header .eyebrow {{ opacity: 0.75; font-size: 12px; text-transform: uppercase; letter-spacing: 1.2px; font-weight: 700; }}
  header h1 {{ margin: 4px 0 0; font-size: 22px; }}
  header .meta {{ margin-top: 6px; font-size: 13px; opacity: 0.85; }}
  main {{ max-width: 640px; margin: -24px auto 0; padding: 0 16px 40px; }}
  .card {{
    background: #fff; border-radius: 20px; padding: 16px; margin-bottom: 16px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08);
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.6px; color: #6B7A70; padding: 6px 8px; }}
  th.num, td.num {{ text-align: right; }}
  td {{ padding: 10px 8px; border-top: 1px solid #EFE8DA; }}
  td.pos {{ font-weight: 800; width: 32px; }}
  td.name {{ font-weight: 700; }}
  .to-par-under {{ color: #B3261E; font-weight: 700; }}
  .to-par-even {{ color: #1B2A22; font-weight: 700; }}
  .to-par-over {{ color: #1B5E3A; font-weight: 700; }}
  .holes {{ display: flex; gap: 6px; overflow-x: auto; padding-top: 8px; }}
  .hole {{
    flex: 0 0 auto; width: 36px; height: 36px; border-radius: 10px; background: #F4EFE6;
    display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 13px;
  }}
  .empty, .error {{ text-align: center; color: #6B7A70; padding: 24px 8px; font-size: 14px; }}
  .live-dot {{
    display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: #E8524B; margin-right: 6px;
    animation: pulse 1.4s ease-in-out infinite;
  }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} }}
</style>
</head>
<body>
  <header>
    <div class="eyebrow"><span class="live-dot"></span>Live · TYB</div>
    <h1 id="round-name">Loading round…</h1>
    <div class="meta" id="round-meta"></div>
  </header>
  <main>
    <div class="card">
      <table>
        <thead>
          <tr><th>Pos</th><th>Player</th><th class="num">Today</th><th class="num">Thru</th><th class="num" id="total-head">Total</th></tr>
        </thead>
        <tbody id="leaderboard"></tbody>
      </table>
      <div id="empty-state" class="empty" style="display:none;">No scores posted yet — check back once the round is under way.</div>
    </div>
    <div class="card" id="leader-card" style="display:none;">
      <div style="font-weight:700; margin-bottom:4px;" id="leader-label"></div>
      <div class="holes" id="leader-holes"></div>
    </div>
    <div id="error-state" class="error" style="display:none;">We couldn't find that round, or it's no longer available.</div>
  </main>
  <script>
    const roundId = {json.dumps(str(round_id)).replace("<", "\\u003c")};
    const toParLabel = (n) => n == null ? "—" : n === 0 ? "E" : n > 0 ? "+" + n : String(n);
    // Names and labels are user-entered: escape before building row HTML.
    const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}})[c]);
    const toParClass = (n) => n == null ? "" : n < 0 ? "to-par-under" : n === 0 ? "to-par-even" : "to-par-over";

    async function load() {{
      let data;
      try {{
        const res = await fetch(`/api/v1/rounds/${{roundId}}/follow/`);
        if (!res.ok) throw new Error("not ok");
        const body = await res.json();
        data = body && body.data ? body.data : body;
        if (!data || !data.id) throw new Error("no data");
      }} catch (e) {{
        document.getElementById("error-state").style.display = "block";
        return;
      }}

      document.getElementById("round-name").textContent = data.name || "Round";
      const dateStr = data.start_date ? new Date(data.start_date).toLocaleDateString(undefined, {{ day: "2-digit", month: "short", year: "numeric" }}) : "";
      document.getElementById("round-meta").textContent = [dateStr, data.is_complete ? "Complete" : "In progress"].filter(Boolean).join(" · ");

      const participants = data.participants || [];
      const stableford = data.scoring_format === "stableford";
      document.getElementById("total-head").textContent = stableford ? "Pts" : "Total";
      const tbody = document.getElementById("leaderboard");
      tbody.innerHTML = "";
      document.getElementById("empty-state").style.display = participants.length ? "none" : "block";

      participants.forEach((p) => {{
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td class="pos">${{esc(p.position_display ?? p.position ?? "—")}}</td>
          <td class="name">${{esc(p.name ?? "Player")}}</td>
          <td class="num ${{esc(toParClass(p.today_to_par))}}">${{esc(toParLabel(p.today_to_par))}}</td>
          <td class="num">${{esc(p.thru_display ?? p.thru ?? "—")}}</td>
          ${{stableford
            ? `<td class="num">${{esc(p.stableford_total ?? 0)}}</td>`
            : `<td class="num ${{esc(toParClass(p.score_to_par))}}">${{esc(toParLabel(p.score_to_par))}}</td>`}}
        `;
        tbody.appendChild(tr);
      }});

      const leader = participants[0];
      const holes = (data.scorecard && data.scorecard.holes) || [];
      if (leader && holes.length) {{
        document.getElementById("leader-card").style.display = "block";
        document.getElementById("leader-label").textContent = `${{leader.name}} · hole by hole`;
        const scoresByHole = {{}};
        (leader.scores || []).forEach((s) => {{ scoresByHole[s.hole_number] = s.strokes; }});
        document.getElementById("leader-holes").innerHTML = holes
          .map((h) => `<div class="hole">${{esc(scoresByHole[h.hole_number] ?? "–")}}</div>`)
          .join("");
      }}
    }}

    load();
    setInterval(load, 8000);
  </script>
</body>
</html>"""
