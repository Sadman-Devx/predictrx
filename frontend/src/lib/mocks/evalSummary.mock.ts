import type { PublicEvalSummary } from "../evalSummary";

/**
 * DEVELOPMENT MOCK ONLY (task #1). These numbers are invented to test the layout. They are not a result of anything.
 * Loaded only by `getPublicEvalSummary` when `import.meta.env.DEV` and `VITE_MOCK_EVAL_SUMMARY=1`. The page shows a
 * "MOCK DATA" label whenever `mock` is true. Never quote these numbers anywhere.
 */
export const MOCK_EVAL_SUMMARY: PublicEvalSummary = {
  mock: true,
  test: null,
  dev: {
    n_cases: 20,
    finished_at: null,
    recall: { k: 10, n: 20, value: 0.5, ci95: [0.299, 0.701] },
    precision: null,
    precision_measurable: false,
    severity_agreement: { k: 8, n: 10, value: 0.8, ci95: [0.49, 0.943] },
    major_not_called_major: { k: 1, n: 5, value: 0.2, ci95: [0.036, 0.624] },
    guardrail_pass: { k: 20, n: 20, value: 1, ci95: [0.839, 1] },
    caveats: ["MOCK caveat text for layout only."],
  },
};
