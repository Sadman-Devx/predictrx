# Load test (k6)

Roadmap #6. Reads only: it never creates or changes data.

## Run

```powershell
# public endpoints only
k6 run loadtest/k6-smoke.js

# with a signed-in doctor (verified email), recorded to a file
k6 run -e BASE_URL=http://localhost:8000 -e K6_EMAIL=doctor@example.test -e K6_PASSWORD=<password> `
       -e VUS=20 -e DURATION=60s --summary-export=loadtest/results/summary.json loadtest/k6-smoke.js
```

What it calls: `GET /api/health/`, `GET /api/eval/summary/`, and, when `K6_EMAIL` / `K6_PASSWORD` are set,
`GET /api/drugs/search/?q=` and `GET /api/patients/`.

## Reading the numbers

- Write down VUs, duration, the target (`BASE_URL`), the date, and the git commit next to every number you report.
- `throttled_429` counts requests the API refused because of its rate limits (one k6 machine is one IP). They are
  expected above those limits and are not counted as failed requests. A run with many 429s measures the throttle,
  not the server's capacity.
- Results are written to `loadtest/results/` (git-ignored).
