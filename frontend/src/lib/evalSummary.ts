import { api } from "./api";
import type { EvalRate } from "./evaluation";

/**
 * Public evaluation summary for the Trust Center (task #1).
 *
 * SEAM (roadmap section 5): the Backend builds this endpoint on 2 Dec, after this file was written. Until the two
 * are matched on merge day this is the DEFAULT GUESS from the roadmap ("read-only, no per-case data, no auth"):
 *
 *   GET /api/eval/summary/   ->  { test: Block | null, dev: Block | null }      (or { pairs: { test, dev } })
 *   Block = { n_cases, finished_at, recall, precision, precision_measurable, severity_agreement,
 *             major_not_called_major, guardrail_pass_rate | guardrail.pass_rate, caveats[] }
 *   Rate  = { k, n, value, ci95: [lo, hi] }                 (same Rate shape as the admin /eval/dashboard/)
 *
 * The parser reads aggregates only. A `cases` list, if the server ever sends one, is ignored: no per-case test data
 * reaches the screen. Anything that does not match is dropped, never guessed.
 */
export const EVAL_SUMMARY_PATH = "/eval/summary/";

export interface PublicEvalBlock {
  n_cases: number | null;
  finished_at: string | null;
  recall: EvalRate | null;
  precision: EvalRate | null;
  /** false = the set has no reviewer-labelled negatives, so precision must be shown as "not measurable". */
  precision_measurable: boolean | null;
  severity_agreement: EvalRate | null;
  major_not_called_major: EvalRate | null;
  guardrail_pass: EvalRate | null;
  caveats: string[];
}

export interface PublicEvalSummary {
  test: PublicEvalBlock | null;
  dev: PublicEvalBlock | null;
  /** true only for the development mock: the page then says so in plain words. */
  mock: boolean;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function parseRate(value: unknown): EvalRate | null {
  if (!isObject(value)) return null;
  const k = num(value.k);
  const n = num(value.n);
  if (k === null || n === null) return null;
  const ci = Array.isArray(value.ci95) && value.ci95.length === 2 ? [num(value.ci95[0]), num(value.ci95[1])] : null;
  return {
    k,
    n,
    value: num(value.value),
    ci95: ci && ci[0] !== null && ci[1] !== null ? [ci[0], ci[1]] : null,
  };
}

function parseBlock(value: unknown): PublicEvalBlock | null {
  if (!isObject(value)) return null;
  const guardrail = parseRate(value.guardrail_pass_rate) ?? (isObject(value.guardrail) ? parseRate(value.guardrail.pass_rate) : null);

  const block: PublicEvalBlock = {
    n_cases: num(value.n_cases),
    finished_at: typeof value.finished_at === "string" ? value.finished_at : null,
    recall: parseRate(value.recall),
    precision: parseRate(value.precision),
    precision_measurable: typeof value.precision_measurable === "boolean" ? value.precision_measurable : null,
    severity_agreement: parseRate(value.severity_agreement),
    major_not_called_major: parseRate(value.major_not_called_major),
    guardrail_pass: guardrail,
    caveats: Array.isArray(value.caveats) ? value.caveats.filter((c): c is string => typeof c === "string" && c.trim() !== "") : [],
  };

  const hasContent =
    block.n_cases !== null ||
    block.recall !== null ||
    block.precision !== null ||
    block.severity_agreement !== null ||
    block.major_not_called_major !== null ||
    block.guardrail_pass !== null;
  return hasContent ? block : null;
}

export function parseEvalSummary(body: unknown): PublicEvalSummary {
  const root = isObject(body) ? body : {};
  const pairs = isObject(root.pairs) ? root.pairs : {};
  return {
    test: parseBlock(root.test ?? pairs.test),
    dev: parseBlock(root.dev ?? pairs.dev),
    mock: false,
  };
}

/**
 * Development only: `VITE_MOCK_EVAL_SUMMARY=1` in frontend/.env shows a clearly labelled MOCK so the layout can be built
 * before the endpoint exists. `import.meta.env.DEV` is false in a production build, so the mock can never ship.
 */
export async function getPublicEvalSummary(signal?: AbortSignal): Promise<PublicEvalSummary> {
  if (import.meta.env.DEV && import.meta.env.VITE_MOCK_EVAL_SUMMARY === "1") {
    const { MOCK_EVAL_SUMMARY } = await import("./mocks/evalSummary.mock");
    return MOCK_EVAL_SUMMARY;
  }
  return parseEvalSummary(await api<unknown>(EVAL_SUMMARY_PATH, { signal }));
}
