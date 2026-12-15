import http from "k6/http";
import { check } from "k6";
import { Counter, Rate, Trend } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "https://staging.tybgolfclub.aiq.ng/api/v1";
const EMAIL = __ENV.LOGIN_EMAIL || "peter.adeshina@aiq.ng";
const PASSWORD = __ENV.LOGIN_PASSWORD || "password";
const VUS = Number(__ENV.LOADTEST_VUS || 200);
const ITERATIONS = Number(__ENV.LOADTEST_ITERATIONS || 10000);

const hvDuration = new Trend("hv_req_duration", true);
const hvFail = new Rate("hv_req_fail_rate");
const hvCount = new Counter("hv_req_count");

const ENDPOINT_DEFS = [
  { key: "ping", label: "GET /ping/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/ping/`, params: { timeout: "30s" } }) },
  { key: "tee_times_list", label: "GET /tee_times/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/tee_times/?page=1&page_size=20`, params: ctx.baseParams }) },
  { key: "tee_bookings", label: "GET /tee_times/bookings/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/tee_times/bookings/?page=1&page_size=20`, params: ctx.baseParams }) },
  { key: "tee_book_write_path", label: "POST /tee_times/{id}/book/ (safe-invalid)", build: (ctx) => ({ method: "POST", url: `${BASE_URL}/tee_times/${ctx.invalidUuid}/book/`, params: { ...ctx.baseParams, body: JSON.stringify({ players_count: 1 }) } }) },
  { key: "rounds_list", label: "GET /rounds/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/rounds/?page=1&page_size=20`, params: ctx.baseParams }) },
  { key: "round_scores", label: "GET /rounds/{id}/scores/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/rounds/${ctx.roundId || ctx.invalidUuid}/scores/`, params: ctx.baseParams }) },
  { key: "round_scorecard", label: "GET /rounds/{id}/scorecard/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/rounds/${ctx.roundId || ctx.invalidUuid}/scorecard/`, params: ctx.baseParams }) },
  { key: "tournaments_list", label: "GET /tournaments/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/tournaments/?page=1&page_size=20`, params: ctx.baseParams }) },
  { key: "tournament_leaderboard", label: "GET /tournaments/{id}/leaderboard/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/tournaments/${ctx.tournamentId || ctx.invalidUuid}/leaderboard/`, params: ctx.baseParams }) },
  { key: "tournament_rounds", label: "GET /tournaments/{id}/rounds/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/tournaments/${ctx.tournamentId || ctx.invalidUuid}/rounds/`, params: ctx.baseParams }) },
  { key: "tournament_teams", label: "GET /tournaments/{id}/teams/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/tournaments/${ctx.tournamentId || ctx.invalidUuid}/teams/`, params: ctx.baseParams }) },
  { key: "scorecards_list", label: "GET /scorecards/", build: (ctx) => ({ method: "GET", url: `${BASE_URL}/scorecards/?page=1&page_size=20`, params: ctx.baseParams }) },
];

const endpointMetrics = {};
for (const e of ENDPOINT_DEFS) {
  endpointMetrics[e.key] = {
    duration: new Trend(`ep_${e.key}_duration`, true),
    failRate: new Rate(`ep_${e.key}_fail_rate`),
    count: new Counter(`ep_${e.key}_count`),
  };
}

export const options = {
  scenarios: {
    high_volume_10k: {
      executor: "shared-iterations",
      vus: VUS,
      iterations: ITERATIONS,
      maxDuration: "20m",
    },
  },
  summaryTrendStats: ["avg", "min", "med", "max", "p(90)", "p(95)", "p(99)"],
  thresholds: {
    hv_req_fail_rate: ["rate<0.25"],
    hv_req_duration: ["p(95)<5000", "p(99)<15000"],
  },
};

function expectedStatus(status) {
  return status === 200 || status === 201 || status === 401 || status === 404;
}

function authHeaders(token) {
  return {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
}

function requestWithMetrics(def, req, endpointMetric) {
  let res;
  if (req.method === "GET") {
    res = http.get(req.url, req.params);
  } else if (req.method === "POST") {
    res = http.post(req.url, req.params.body || "{}", req.params);
  } else {
    res = http.request(req.method, req.url, req.params.body || "", req.params);
  }

  const ok = expectedStatus(res.status);
  hvCount.add(1);
  hvDuration.add(res.timings.duration);
  hvFail.add(!ok);

  endpointMetric.count.add(1);
  endpointMetric.duration.add(res.timings.duration);
  endpointMetric.failRate.add(!ok);

  check(res, { [`${def.label} expected status`]: () => ok });
}

export function setup() {
  const loginPayload = JSON.stringify({ email: EMAIL, password: PASSWORD });
  const loginRes = http.post(`${BASE_URL}/auth/login/`, loginPayload, {
    headers: { "Content-Type": "application/json" },
    timeout: "30s",
    tags: { endpoint: "auth_login_setup" },
  });
  if (loginRes.status !== 200) {
    throw new Error(`Setup login failed with status ${loginRes.status}`);
  }

  const body = loginRes.json();
  const token = body?.data?.access_token || body?.data?.accessToken;
  if (!token) {
    throw new Error("Setup login did not return access token");
  }

  const baseParams = { headers: authHeaders(token), timeout: "60s" };
  let tournamentId = null;
  let roundId = null;
  let teeTimeId = null;

  const tRes = http.get(`${BASE_URL}/tournaments/?page=1&page_size=1`, baseParams);
  if (tRes.status === 200) {
    const rows = tRes.json()?.data;
    if (Array.isArray(rows) && rows.length > 0) tournamentId = rows[0]?.id || null;
  }

  const rRes = http.get(`${BASE_URL}/rounds/?page=1&page_size=1`, baseParams);
  if (rRes.status === 200) {
    const rows = rRes.json()?.data;
    if (Array.isArray(rows) && rows.length > 0) roundId = rows[0]?.id || null;
  }

  const ttRes = http.get(`${BASE_URL}/tee_times/?page=1&page_size=1`, baseParams);
  if (ttRes.status === 200) {
    const rows = ttRes.json()?.data;
    if (Array.isArray(rows) && rows.length > 0) teeTimeId = rows[0]?.id || null;
  }

  return {
    token,
    tournamentId,
    roundId,
    teeTimeId,
    invalidUuid: "00000000-0000-0000-0000-000000000000",
  };
}

export default function (ctx) {
  const baseParams = { headers: authHeaders(ctx.token), timeout: "60s" };
  const context = { ...ctx, baseParams };
  const idx = Math.floor(Math.random() * ENDPOINT_DEFS.length);
  const def = ENDPOINT_DEFS[idx];
  const req = def.build(context);
  requestWithMetrics(def, req, endpointMetrics[def.key]);
}

function fmtMs(v) {
  if (typeof v !== "number" || Number.isNaN(v)) return "n/a";
  return `${v.toFixed(2)} ms`;
}

function fmtPct(v) {
  if (typeof v !== "number" || Number.isNaN(v)) return "n/a";
  return `${(v * 100).toFixed(2)}%`;
}

function fmtNum(v) {
  if (typeof v !== "number" || Number.isNaN(v)) return "n/a";
  return `${v.toLocaleString()}`;
}

function get(metric) {
  return metric?.values || {};
}

function endpointRows(data) {
  const rows = [];
  let maxP95 = 0;
  for (const def of ENDPOINT_DEFS) {
    const d = get(data.metrics[`ep_${def.key}_duration`]);
    const f = get(data.metrics[`ep_${def.key}_fail_rate`]);
    const c = get(data.metrics[`ep_${def.key}_count`]);
    if (typeof d["p(95)"] === "number" && d["p(95)"] > maxP95) maxP95 = d["p(95)"];
    rows.push({ def, d, f, c });
  }

  return rows
    .sort((a, b) => (b.d["p(95)"] || 0) - (a.d["p(95)"] || 0))
    .map((r) => {
      const p95 = r.d["p(95)"] || 0;
      const barW = maxP95 > 0 ? Math.max(2, Math.round((p95 / maxP95) * 100)) : 2;
      const fail = r.f.rate || 0;
      const failClass = fail > 0.1 ? "bad" : fail > 0.03 ? "warn" : "ok";
      return `
      <tr>
        <td>${r.def.label}</td>
        <td>${fmtNum(r.c.count)}</td>
        <td>${fmtMs(r.d.avg)}</td>
        <td>${fmtMs(r.d["p(90)"])}</td>
        <td>
          ${fmtMs(r.d["p(95)"])}
          <div class="bar-wrap"><div class="bar" style="width:${barW}%"></div></div>
        </td>
        <td>${fmtMs(r.d["p(99)"])}</td>
        <td>${fmtMs(r.d.max)}</td>
        <td class="${failClass}">${fmtPct(r.f.rate)}</td>
      </tr>`;
    })
    .join("");
}

function endpointSummary(data) {
  return ENDPOINT_DEFS.map((def) => {
    const d = get(data.metrics[`ep_${def.key}_duration`]);
    const f = get(data.metrics[`ep_${def.key}_fail_rate`]);
    const c = get(data.metrics[`ep_${def.key}_count`]);
    return {
      key: def.key,
      name: def.label,
      count: c.count || 0,
      avgMs: d.avg || 0,
      p90Ms: d["p(90)"] || 0,
      p95Ms: d["p(95)"] || 0,
      p99Ms: d["p(99)"] || 0,
      maxMs: d.max || 0,
      failureRatePct: (f.rate || 0) * 100,
    };
  }).sort((a, b) => b.p95Ms - a.p95Ms);
}

function verdictFromMetrics(m) {
  const fail = m.hv_req_fail_rate?.values?.rate || 0;
  const p95 = m.hv_req_duration?.values?.["p(95)"] || 0;
  if (fail > 0.1 || p95 > 10000) return { label: "High Risk", cls: "bad" };
  if (fail > 0.03 || p95 > 5000) return { label: "Needs Optimization", cls: "warn" };
  return { label: "Acceptable", cls: "ok" };
}

export function handleSummary(data) {
  const m = data.metrics;
  const verdict = verdictFromMetrics(m);
  const started = new Date(Date.now() - (data.state?.testRunDurationMs || 0)).toISOString();
  const generated = new Date().toISOString();
  const endpointTableRows = endpointRows(data);
  const checksRate = m.checks?.values?.rate || 0;
  const total = m.hv_req_count?.values?.count || 0;
  const reqRate = m.hv_req_count?.values?.rate || 0;
  const failRate = m.hv_req_fail_rate?.values?.rate || 0;
  const failed = Math.round(total * failRate);
  const passed = total - failed;
  const durationSec = (data.state?.testRunDurationMs || 0) / 1000;
  const endpoints = endpointSummary(data);
  const worstEndpoint = endpoints[0] || null;
  const highFailEndpoints = endpoints.filter((e) => e.failureRatePct > 3);
  const slowEndpoints = endpoints.filter((e) => e.p95Ms > 5000);

  const html = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Staging Load Test Report - 10,000 Authenticated Requests</title>
  <style>
    :root{
      --bg:#0b1020; --panel:#141b2d; --muted:#9fb0d0; --text:#ecf2ff;
      --line:#263352; --ok:#19c37d; --warn:#f5a524; --bad:#ef4444; --accent:#60a5fa;
    }
    *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 Inter,system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif}
    .wrap{max-width:1280px;margin:0 auto;padding:28px}
    .hero{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:18px}
    h1{margin:0 0 6px;font-size:28px} .sub{color:var(--muted)}
    .badge{padding:8px 12px;border-radius:999px;font-weight:700;border:1px solid var(--line)}
    .badge.ok{color:var(--ok);border-color:color-mix(in srgb, var(--ok), #000 65%)}
    .badge.warn{color:var(--warn);border-color:color-mix(in srgb, var(--warn), #000 65%)}
    .badge.bad{color:var(--bad);border-color:color-mix(in srgb, var(--bad), #000 65%)}
    .grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:16px 0 20px}
    .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px}
    .k{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.07em}
    .v{font-size:24px;font-weight:800;margin-top:6px}
    .section{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px;margin:14px 0}
    .section h2{margin:0 0 10px;font-size:18px}
    table{width:100%;border-collapse:collapse}
    th,td{padding:10px;border-bottom:1px solid var(--line);vertical-align:top}
    th{text-align:left;color:#c8d6f5;font-size:12px;letter-spacing:.05em;text-transform:uppercase}
    td{color:#e7efff}
    .ok{color:var(--ok);font-weight:700}.warn{color:var(--warn);font-weight:700}.bad{color:var(--bad);font-weight:700}
    .bar-wrap{height:6px;background:#1f2944;border-radius:999px;margin-top:6px}
    .bar{height:6px;background:linear-gradient(90deg,var(--accent),#2dd4bf);border-radius:999px}
    ul{margin:8px 0 0 18px;color:#d7e4ff}
    code{background:#0f172a;border:1px solid #263352;padding:2px 6px;border-radius:6px}
    @media (max-width:980px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <div>
        <h1>Staging Performance & Resilience Report</h1>
        <div class="sub">10,000 authenticated requests across high-traffic GolfApp endpoints</div>
      </div>
      <div class="badge ${verdict.cls}">${verdict.label}</div>
    </div>

    <div class="grid">
      <div class="card"><div class="k">Total Requests</div><div class="v">${fmtNum(total)}</div></div>
      <div class="card"><div class="k">Throughput</div><div class="v">${reqRate.toFixed(2)} req/s</div></div>
      <div class="card"><div class="k">Failure Rate</div><div class="v">${fmtPct(m.hv_req_fail_rate?.values?.rate)}</div></div>
      <div class="card"><div class="k">Checks Passed</div><div class="v">${fmtPct(checksRate)}</div></div>
    </div>

    <div class="grid">
      <div class="card"><div class="k">Latency Avg</div><div class="v">${fmtMs(m.hv_req_duration?.values?.avg)}</div></div>
      <div class="card"><div class="k">Latency P90</div><div class="v">${fmtMs(m.hv_req_duration?.values?.["p(90)"])}</div></div>
      <div class="card"><div class="k">Latency P95</div><div class="v">${fmtMs(m.hv_req_duration?.values?.["p(95)"])}</div></div>
      <div class="card"><div class="k">Latency P99</div><div class="v">${fmtMs(m.hv_req_duration?.values?.["p(99)"])}</div></div>
    </div>

    <div class="section">
      <h2>Executive Summary</h2>
      <ul>
        <li><strong>Scope:</strong> authenticated high-traffic patterns including tee times, scoring, and tournament endpoints.</li>
        <li><strong>Test Shape:</strong> <code>${VUS}</code> virtual users, shared <code>${ITERATIONS}</code> iterations.</li>
        <li><strong>Observed:</strong> ${fmtNum(passed)} successful-status outcomes and ${fmtNum(failed)} non-expected-status outcomes.</li>
        <li><strong>Primary Signal:</strong> tail latency (P95/P99) is the key performance risk under rapid load.</li>
        <li><strong>Worst P95 Endpoint:</strong> ${worstEndpoint ? `${worstEndpoint.name} (${fmtMs(worstEndpoint.p95Ms)})` : "n/a"}.</li>
      </ul>
    </div>

    <div class="section">
      <h2>Endpoint Breakdown (Sorted by P95)</h2>
      <table>
        <thead>
          <tr>
            <th>Endpoint</th>
            <th>Requests</th>
            <th>Avg</th>
            <th>P90</th>
            <th>P95</th>
            <th>P99</th>
            <th>Max</th>
            <th>Fail Rate</th>
          </tr>
        </thead>
        <tbody>
          ${endpointTableRows}
        </tbody>
      </table>
    </div>

    <div class="section">
      <h2>Run Context</h2>
      <table>
        <tr><th>Field</th><th>Value</th></tr>
        <tr><td>Base URL</td><td><code>${BASE_URL}</code></td></tr>
        <tr><td>Started (approx)</td><td>${started}</td></tr>
        <tr><td>Generated</td><td>${generated}</td></tr>
        <tr><td>Scenario</td><td>shared-iterations (${ITERATIONS} requests, ${VUS} VUs)</td></tr>
        <tr><td>Execution Time</td><td>${durationSec.toFixed(2)} seconds</td></tr>
      </table>
    </div>

    <div class="section">
      <h2>Targeted Engineering Actions</h2>
      <ul>
        <li><strong>Database:</strong> inspect query plans and add/adjust indexes for tee-time, rounds, and tournament listing filters.</li>
        <li><strong>Caching:</strong> cache hot read endpoints with short TTL to absorb repeated list/detail reads.</li>
        <li><strong>API/Workers:</strong> tune worker count and max-requests limits for production, then re-run with stepped load profiles.</li>
        <li><strong>Observability:</strong> instrument per-endpoint DB time, app time, and external dependency time to isolate P95 spikes.</li>
        <li><strong>SLO Gate:</strong> enforce release threshold of P95 &lt; 2s for read endpoints and &lt; 3.5s for booking/scoring writes.</li>
      </ul>
    </div>
  </div>
</body>
</html>`;

  const stakeholderSummary = {
    generatedAt: generated,
    environment: "staging",
    baseUrl: BASE_URL,
    scenario: "shared-iterations",
    vus: VUS,
    iterations: ITERATIONS,
    durationSec,
    verdict: verdict.label,
    totals: {
      totalRequests: total,
      passedExpectedStatus: passed,
      failedExpectedStatus: failed,
      failureRatePct: (m.hv_req_fail_rate?.values?.rate || 0) * 100,
      throughputRps: reqRate,
      checksPassedPct: checksRate * 100,
    },
    latencyMs: {
      avg: m.hv_req_duration?.values?.avg || 0,
      p90: m.hv_req_duration?.values?.["p(90)"] || 0,
      p95: m.hv_req_duration?.values?.["p(95)"] || 0,
      p99: m.hv_req_duration?.values?.["p(99)"] || 0,
      max: m.hv_req_duration?.values?.max || 0,
    },
    highlights: {
      worstP95Endpoint: worstEndpoint,
      slowEndpointCountP95Over5s: slowEndpoints.length,
      highFailEndpointCountOver3pct: highFailEndpoints.length,
    },
    endpoints,
  };

  return {
    "reports/loadtests/LOAD_TEST_REPORT_STAGING_10K_AUTH.html": html,
    "reports/loadtests/LOAD_TEST_SUMMARY_STAGING_10K_AUTH.json": JSON.stringify(stakeholderSummary, null, 2),
  };
}
