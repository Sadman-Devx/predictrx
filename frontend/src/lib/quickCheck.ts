import { api } from "./api";
import type { Severity } from "./types";

/**
 * Pharmacy quick check (task #3). Reuses the EXISTING endpoint (no new backend work):
 *
 *   GET /api/interactions/check/?drug_ids=1,2,3  -> { interactions: [Interaction], checked_pairs }
 *
 * Names are turned into ids by the same resolver and drug lookup the rest of the app uses (see pages/QuickCheck.tsx).
 *
 * Safety (rule.md / 00-project.mdc):
 *  - `management` (free advice text in the raw interaction table) is NOT read here and never shown: this raw lookup
 *    has not been through the analysis pipeline's wording checks, and the app never gives start/stop/dose instructions.
 *  - A row that carries no source is shown with severity "unknown": a severity needs evidence.
 */
export interface QuickPair {
  id: number;
  drug_a: string;
  drug_b: string;
  severity: Severity;
  mechanism: string;
  source: string;
  source_ref: string;
  /** True when the row has no source at all, so its severity was replaced by "unknown". */
  no_source: boolean;
}

export interface QuickCheckResult {
  pairs: QuickPair[];
  /** null when the server did not say. */
  checked_pairs: number | null;
}

const SEVERITIES: readonly string[] = ["major", "moderate", "minor", "unknown"];
const RANK: Record<Severity, number> = { major: 0, moderate: 1, minor: 2, unknown: 3 };

function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function str(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function drugName(value: unknown): string {
  return isObject(value) ? str(value.generic_name) : "";
}

export function parseQuickCheck(body: unknown): QuickCheckResult {
  const raw = isObject(body) && Array.isArray(body.interactions) ? body.interactions : [];
  const pairs: QuickPair[] = [];

  for (const item of raw) {
    if (!isObject(item)) continue;
    const a = drugName(item.drug_a);
    const b = drugName(item.drug_b);
    if (!a || !b) continue;

    const source = str(item.source);
    const sourceRef = str(item.source_ref);
    const noSource = source === "" && sourceRef === "";
    const sev = str(item.severity).toLowerCase();
    const known = SEVERITIES.includes(sev) ? (sev as Severity) : "unknown";

    pairs.push({
      id: typeof item.id === "number" ? item.id : pairs.length + 1,
      drug_a: a,
      drug_b: b,
      severity: noSource ? "unknown" : known,
      mechanism: str(item.mechanism),
      source,
      source_ref: sourceRef,
      no_source: noSource,
    });
  }

  pairs.sort((x, y) => RANK[x.severity] - RANK[y.severity] || x.drug_a.localeCompare(y.drug_a));
  const checked = isObject(body) && typeof body.checked_pairs === "number" ? body.checked_pairs : null;
  return { pairs, checked_pairs: checked };
}

export async function checkInteractions(drugIds: number[], signal?: AbortSignal): Promise<QuickCheckResult> {
  const ids = [...new Set(drugIds)].filter((n) => Number.isInteger(n) && n > 0);
  return parseQuickCheck(await api<unknown>(`/interactions/check/?drug_ids=${ids.join(",")}`, { signal }));
}
