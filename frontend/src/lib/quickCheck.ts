import { api } from "./api";
import type { DuplicateCertainty, DuplicateKind, EvidenceItem, Severity } from "./types";

const KINDS: ReadonlySet<string> = new Set(["same_entry", "different_brand", "different_strength"]);

/**
 * Pharmacy counter check — ONE call:
 *
 *   POST /api/counter/check/   { items: [{ drug_id, typed, strength }] }   (staff only, never family)
 *
 * The resolver / search now return `drug_id`, so the page no longer looks every generic up one by one.
 * The server groups by drug, reads the pairs, builds the evidence with the same guardrailed functions as an analysis
 * result, and reports duplicates and anything it could not check. A pair without a record is `no_record`, never "safe".
 *
 * Safety: no `management` / advice text is read or shown here, only severity + the evidence the server already
 * checked (no dosing language, no "safe" claim). Nothing typed is stored on the server except a numbers-only row.
 */
export interface CounterItem {
  /** The generic the person picked or the resolver found. null = nothing usable (the server lists it as not checked). */
  drug_id: number | null;
  typed: string;
  strength?: string;
}

export interface CounterDrug {
  id: number;
  generic_name: string;
}

export interface CounterPair {
  drug_a: CounterDrug;
  drug_b: CounterDrug;
  entered_names_a: string[];
  entered_names_b: string[];
  severity: Severity;
  /** The sources disagree about the severity. */
  severity_conflict: boolean;
  evidence: EvidenceItem[];
}

export interface CounterNoRecord {
  drug_a: CounterDrug;
  drug_b: CounterDrug;
}

export interface CounterDuplicate {
  drug_id: number;
  generic_name: string | null;
  count: number;
  entered_names: string[];
  /** Additive: absent on an older server. */
  kinds?: DuplicateKind[];
  certainty?: DuplicateCertainty;
}

export interface CounterNotChecked {
  index: number;
  typed: string;
  strength: string;
  reason: "no_drug_selected" | "unknown_drug";
}

export interface CounterResult {
  n_meds: number;
  n_pairs: number;
  n_pairs_checked: number;
  max_severity: Severity | null;
  pairs: CounterPair[];
  no_record: CounterNoRecord[];
  duplicates: CounterDuplicate[];
  not_checked: CounterNotChecked[];
}

const SEVERITIES: readonly string[] = ["major", "moderate", "minor", "unknown"];

function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function str(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function num(value: unknown, fallback = 0): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string" && v.trim() !== "").map((v) => v.trim()) : [];
}

function drug(value: unknown): CounterDrug | null {
  if (!isObject(value)) return null;
  const id = num(value.id, -1);
  const name = str(value.generic_name);
  return id > 0 && name ? { id, generic_name: name } : null;
}

function severity(value: unknown): Severity {
  const s = str(value).toLowerCase();
  return SEVERITIES.includes(s) ? (s as Severity) : "unknown";
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

export function parseCounterResult(body: unknown): CounterResult | null {
  if (!isObject(body)) return null;

  const pairs: CounterPair[] = [];
  for (const raw of list(body.pairs)) {
    if (!isObject(raw)) continue;
    const a = drug(raw.drug_a);
    const b = drug(raw.drug_b);
    if (!a || !b) continue;
    pairs.push({
      drug_a: a,
      drug_b: b,
      entered_names_a: strings(raw.entered_names_a),
      entered_names_b: strings(raw.entered_names_b),
      severity: severity(raw.severity),
      severity_conflict: raw.severity_conflict === true,
      evidence: list(raw.evidence).filter(isObject) as unknown as EvidenceItem[],
    });
  }

  const noRecord: CounterNoRecord[] = [];
  for (const raw of list(body.no_record)) {
    if (!isObject(raw)) continue;
    const a = drug(raw.drug_a);
    const b = drug(raw.drug_b);
    if (a && b) noRecord.push({ drug_a: a, drug_b: b });
  }

  const duplicates: CounterDuplicate[] = [];
  for (const raw of list(body.duplicates)) {
    if (!isObject(raw)) continue;
    const count = num(raw.count);
    if (count < 2) continue;
    const kinds = strings(raw.kinds).filter((k): k is DuplicateKind => KINDS.has(k));
    duplicates.push({
      drug_id: num(raw.drug_id),
      generic_name: str(raw.generic_name) || null,
      count,
      entered_names: strings(raw.entered_names),
      ...(Array.isArray(raw.kinds) ? { kinds } : {}),
      ...(raw.certainty === "confirmed" || raw.certainty === "possible" ? { certainty: raw.certainty } : {}),
    });
  }

  const notChecked: CounterNotChecked[] = [];
  for (const raw of list(body.not_checked)) {
    if (!isObject(raw)) continue;
    notChecked.push({
      index: num(raw.index),
      typed: str(raw.typed),
      strength: str(raw.strength),
      reason: raw.reason === "unknown_drug" ? "unknown_drug" : "no_drug_selected",
    });
  }

  const max = str(body.max_severity).toLowerCase();
  return {
    n_meds: num(body.n_meds),
    n_pairs: num(body.n_pairs),
    n_pairs_checked: num(body.n_pairs_checked),
    max_severity: SEVERITIES.includes(max) ? (max as Severity) : null,
    pairs,
    no_record: noRecord,
    duplicates,
    not_checked: notChecked,
  };
}

export async function counterCheck(items: CounterItem[], signal?: AbortSignal): Promise<CounterResult> {
  const body = {
    items: items.map((i) => ({ drug_id: i.drug_id, typed: i.typed.slice(0, 120), strength: (i.strength ?? "").slice(0, 40) })),
  };
  const parsed = parseCounterResult(await api<unknown>("/counter/check/", { method: "POST", body: JSON.stringify(body), signal }));
  if (!parsed) throw new Error("unexpected counter response");
  return parsed;
}

/** GET /api/counter/my-summary/ — the signed-in pharmacist's OWN numbers. Counts only, never names. */
export interface MyCounterStats {
  period_days: number;
  checks: number;
  checks_today: number;
  checks_with_pairs_found: number;
  checks_with_duplicate: number;
  /** A known interaction OR a repeated medicine, counted once per check (the two overlap, so not their sum). */
  checks_flagged: number;
  /** Checks where no record was found for any pair. NOT "safe". */
  checks_no_record: number;
}

export async function getMyCounterStats(days = 30, signal?: AbortSignal): Promise<MyCounterStats | null> {
  const body = await api<unknown>(`/counter/my-summary/?days=${days}`, { signal });
  if (!isObject(body)) return null;
  const sev = isObject(body.by_max_severity) ? body.by_max_severity : {};
  return {
    period_days: num(body.period_days, days),
    checks: num(body.checks),
    checks_today: num(body.checks_today),
    checks_with_pairs_found: num(body.checks_with_pairs_found),
    checks_with_duplicate: num(body.checks_with_duplicate),
    checks_flagged: num(body.checks_flagged),
    checks_no_record: num(sev.no_record),
  };
}
