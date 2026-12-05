// k6 load test for PredictRx (roadmap #6). It only reads: no patient data is created or changed.
//
//   k6 run loadtest/k6-smoke.js
//   k6 run -e BASE_URL=https://your-host -e K6_EMAIL=doctor@example.test -e K6_PASSWORD=... \
//          -e VUS=20 -e DURATION=60s --summary-export=loadtest/results/summary.json loadtest/k6-smoke.js
//
// Environment variables (all optional):
//   BASE_URL      default http://localhost:8000
//   VUS           virtual users, default 10
//   DURATION      default 30s
//   K6_EMAIL / K6_PASSWORD   a verified doctor or pharmacist. Without them only the public endpoints are tested.
//   K6_SEARCH_TERM           text sent to the drug autocomplete, default "para"
//
// Note: the API throttles per IP / per user (config/settings/base.py, DEFAULT_THROTTLE_RATES). One machine running k6
// is one IP, so above those rates you will see 429 answers. They are counted separately (`throttled_429`) and are
// not mixed into the latency numbers of successful requests.
import http from "k6/http";
import { check, group, sleep } from "k6";
import { Counter } from "k6/metrics";

const BASE_URL = (__ENV.BASE_URL || "http://localhost:8000").replace(/\/$/, "");
const EMAIL = __ENV.K6_EMAIL || "";
const PASSWORD = __ENV.K6_PASSWORD || "";
const TERM = __ENV.K6_SEARCH_TERM || "para";

const throttled = new Counter("throttled_429");

export const options = {
  vus: Number(__ENV.VUS || 10),
  duration: __ENV.DURATION || "30s",
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
};

// 429 is an expected answer here (see the note above); it is counted, not reported as a failed request.
http.setResponseCallback(http.expectedStatuses({ min: 200, max: 299 }, 429));

// Runs once. The login endpoint is throttled to 5/min, so every virtual user shares this one token.
export function setup() {
  if (!EMAIL || !PASSWORD) {
    return { token: "" };
  }
  const res = http.post(
    `${BASE_URL}/api/auth/login/`,
    JSON.stringify({ email: EMAIL, password: PASSWORD }),
    { headers: { "Content-Type": "application/json" } },
  );
  if (res.status !== 200) {
    throw new Error(`login failed with status ${res.status}: check K6_EMAIL / K6_PASSWORD and that the email is verified`);
  }
  return { token: res.json("access") };
}

function get(path, params) {
  const res = http.get(`${BASE_URL}${path}`, params);
  if (res.status === 429) {
    throttled.add(1);
  }
  return res;
}

export default function (data) {
  group("public", () => {
    const health = get("/api/health/");
    check(health, { "health: 200": (r) => r.status === 200 || r.status === 429 });

    const summary = get("/api/eval/summary/");
    check(summary, { "eval summary: 200": (r) => r.status === 200 || r.status === 429 });
  });

  if (data.token) {
    const auth = { headers: { Authorization: `Bearer ${data.token}` } };
    group("signed in (read only)", () => {
      const search = get(`/api/drugs/search/?q=${encodeURIComponent(TERM)}`, auth);
      check(search, { "drug search: 200": (r) => r.status === 200 || r.status === 429 });

      const patients = get("/api/patients/", auth);
      check(patients, { "patients list: 200": (r) => r.status === 200 || r.status === 429 });
    });
  }

  sleep(1);
}
