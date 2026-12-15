import http from "k6/http";
import { check, sleep } from "k6";
import { Trend, Rate } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "https://staging.tybgolfclub.aiq.ng/api/v1";

const pingDuration = new Trend("endpoint_ping_duration", true);
const loginDuration = new Trend("endpoint_login_duration", true);
const rankedDuration = new Trend("endpoint_ranked_duration", true);
const searchDuration = new Trend("endpoint_search_duration", true);

const pingFailure = new Rate("endpoint_ping_failure_rate");
const loginFailure = new Rate("endpoint_login_failure_rate");
const rankedFailure = new Rate("endpoint_ranked_failure_rate");
const searchFailure = new Rate("endpoint_search_failure_rate");

export const options = {
  summaryTrendStats: ["avg", "min", "med", "max", "p(90)", "p(95)", "p(99)"],
  scenarios: {
    readiness_profile: {
      executor: "ramping-vus",
      startVUs: 0,
      stages: [
        { duration: "45s", target: 10 },
        { duration: "90s", target: 25 },
        { duration: "90s", target: 40 },
        { duration: "45s", target: 0 },
      ],
      gracefulRampDown: "30s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.10"],
    http_req_duration: ["p(95)<3000", "p(99)<6000"],
    endpoint_ping_failure_rate: ["rate<0.01"],
    endpoint_ranked_failure_rate: ["rate<0.05"],
    endpoint_search_failure_rate: ["rate<0.05"],
    endpoint_login_failure_rate: ["rate<0.05"],
  },
};

http.setResponseCallback(
  http.expectedStatuses({
    min: 200,
    max: 299,
  }, 401)
);

function pct(metric, p) {
  if (!metric || !metric.values) return "n/a";
  const key = `p(${p})`;
  const val = metric.values[key];
  return typeof val === "number" ? `${val.toFixed(2)} ms` : "n/a";
}

function avg(metric) {
  if (!metric || !metric.values || typeof metric.values.avg !== "number") {
    return "n/a";
  }
  return `${metric.values.avg.toFixed(2)} ms`;
}

function rate(metric) {
  if (!metric || !metric.values || typeof metric.values.rate !== "number") {
    return "n/a";
  }
  return `${(metric.values.rate * 100).toFixed(2)}%`;
}

function count(metric) {
  if (!metric || !metric.values || typeof metric.values.count !== "number") {
    return "n/a";
  }
  return `${metric.values.count}`;
}

function endpointRow(name, durationMetric, failureMetric) {
  return `
    <tr>
      <td>${name}</td>
      <td>${count(durationMetric)}</td>
      <td>${avg(durationMetric)}</td>
      <td>${pct(durationMetric, 90)}</td>
      <td>${pct(durationMetric, 95)}</td>
      <td>${pct(durationMetric, 99)}</td>
      <td>${rate(failureMetric)}</td>
    </tr>
  `;
}

export function handleSummary(data) {
  const startedAt = data.state?.testRunDurationMs ? new Date(Date.now() - data.state.testRunDurationMs) : new Date();
  const generatedAt = new Date();

  const html = `
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>GolfApp Staging Load Test Report</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 24px; color: #111; }
    h1,h2 { margin-bottom: 8px; }
    .meta { color: #444; margin-bottom: 18px; }
    table { border-collapse: collapse; width: 100%; margin: 12px 0 24px; }
    th, td { border: 1px solid #ddd; padding: 8px; text-align: left; font-size: 14px; }
    th { background: #f5f5f5; }
    .ok { color: #0a7f2e; font-weight: 700; }
    .warn { color: #b26a00; font-weight: 700; }
    .bad { color: #b00020; font-weight: 700; }
    code { background: #f3f3f3; padding: 2px 4px; }
  </style>
</head>
<body>
  <h1>GolfApp Staging Load Test Report</h1>
  <div class="meta">
    <div><strong>Base URL:</strong> <code>${BASE_URL}</code></div>
    <div><strong>Generated:</strong> ${generatedAt.toISOString()}</div>
    <div><strong>Scenario:</strong> ramping-vus (0→10→25→40→0 over 4 minutes 30 seconds)</div>
  </div>

  <h2>Overall Metrics</h2>
  <table>
    <tr><th>Metric</th><th>Value</th></tr>
    <tr><td>Total Requests</td><td>${count(data.metrics.http_reqs)}</td></tr>
    <tr><td>HTTP Failure Rate</td><td>${rate(data.metrics.http_req_failed)}</td></tr>
    <tr><td>Avg Response Time</td><td>${avg(data.metrics.http_req_duration)}</td></tr>
    <tr><td>P90 Response Time</td><td>${pct(data.metrics.http_req_duration, 90)}</td></tr>
    <tr><td>P95 Response Time</td><td>${pct(data.metrics.http_req_duration, 95)}</td></tr>
    <tr><td>P99 Response Time</td><td>${pct(data.metrics.http_req_duration, 99)}</td></tr>
    <tr><td>Request Rate</td><td>${data.metrics.http_reqs?.values?.rate ? data.metrics.http_reqs.values.rate.toFixed(2) + " req/s" : "n/a"}</td></tr>
  </table>

  <h2>Per-Endpoint Metrics</h2>
  <table>
    <tr>
      <th>Endpoint</th><th>Requests</th><th>Avg</th><th>P90</th><th>P95</th><th>P99</th><th>Failure Rate</th>
    </tr>
    ${endpointRow("GET /ping/", data.metrics.endpoint_ping_duration, data.metrics.endpoint_ping_failure_rate)}
    ${endpointRow("POST /auth/login/ (invalid creds)", data.metrics.endpoint_login_duration, data.metrics.endpoint_login_failure_rate)}
    ${endpointRow("GET /memberships/golfers/ranked/", data.metrics.endpoint_ranked_duration, data.metrics.endpoint_ranked_failure_rate)}
    ${endpointRow("GET /memberships/search/?query=a", data.metrics.endpoint_search_duration, data.metrics.endpoint_search_failure_rate)}
  </table>

  <h2>Checks</h2>
  <table>
    <tr><th>Check</th><th>Pass Rate</th></tr>
    <tr><td>All checks</td><td>${rate(data.metrics.checks)}</td></tr>
  </table>

  <h2>Interpretation Guide</h2>
  <ul>
    <li><strong>Good:</strong> low failure rate (&lt;1%) and stable P95/P99 without sharp tail growth.</li>
    <li><strong>Warning:</strong> elevated P95/P99 (multi-second) or intermittent endpoint failures.</li>
    <li><strong>Critical:</strong> sustained high failure rate or severe latency under moderate concurrency.</li>
  </ul>
</body>
</html>
`;

  return {
    "LOAD_TEST_REPORT_STAGING.html": html,
    "LOAD_TEST_SUMMARY_STAGING.json": JSON.stringify(data, null, 2),
  };
}

export default function () {
  const ping = http.get(`${BASE_URL}/ping/`, { tags: { endpoint: "ping" } });
  pingDuration.add(ping.timings.duration);
  const pingOk = check(ping, { "ping status is 200": (r) => r.status === 200 });
  pingFailure.add(!pingOk);

  const loginPayload = JSON.stringify({
    email: "loadtest@example.com",
    password: "invalid",
  });
  const login = http.post(`${BASE_URL}/auth/login/`, loginPayload, {
    headers: { "Content-Type": "application/json" },
    tags: { endpoint: "login" },
  });
  loginDuration.add(login.timings.duration);
  const loginOk = check(login, {
    "login invalid credentials returns 401": (r) => r.status === 401,
  });
  loginFailure.add(!loginOk);

  const ranked = http.get(`${BASE_URL}/memberships/golfers/ranked/`, {
    tags: { endpoint: "ranked" },
  });
  rankedDuration.add(ranked.timings.duration);
  const rankedOk = check(ranked, { "ranked status is 200": (r) => r.status === 200 });
  rankedFailure.add(!rankedOk);

  const search = http.get(`${BASE_URL}/memberships/search/?query=a`, {
    tags: { endpoint: "search" },
  });
  searchDuration.add(search.timings.duration);
  const searchOk = check(search, { "search status is 200": (r) => r.status === 200 });
  searchFailure.add(!searchOk);

  sleep(1);
}
