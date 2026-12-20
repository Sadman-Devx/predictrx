import type { DraftRow } from "../review";
import type { ResolveResult } from "./drugs";

/**
 * Duplicate-medicine rule on the client — the SAME rule as the server (backend/apps/drugs/duplicates.py):
 * a duplicate is one generic drug (same `drug_id`) entered two or more times. A row without a drug link (unresolved,
 * still loading, or a spelling match the person has not confirmed) never counts: a guess must not become a claim.
 */
export type RowId = string | number;

export interface DrugEntry {
  id: RowId;
  drugId: number | null | undefined;
}

/** drug_id → the ids of the rows sharing it. Only groups of two or more are returned. */
export function duplicateGroups(entries: DrugEntry[]): Map<number, RowId[]> {
  const all = new Map<number, RowId[]>();
  for (const e of entries) {
    if (typeof e.drugId !== "number" || !Number.isInteger(e.drugId) || e.drugId <= 0) continue;
    const list = all.get(e.drugId) ?? [];
    list.push(e.id);
    all.set(e.drugId, list);
  }
  for (const [key, ids] of [...all]) if (ids.length < 2) all.delete(key);
  return all;
}

/** The drug a draft row is linked to, or null when it is not (yet) safe to say so. */
export function draftDrugId(row: DraftRow): number | null {
  const r = row.result;
  if (typeof r === "object" && r !== null) {
    if (r.status !== "resolved") return null;
    if (r.match_type === "fuzzy" && !row.confirmed) return null;
    return typeof r.drug_id === "number" ? r.drug_id : (row.drugId ?? null);
  }
  if (r === "loading" || r === "error") return null;
  return row.drugId ?? null;
}

/**
 * Is the link from what was typed to its generic NOT a guess? True for a generic name, or an exact brand match whose
 * mapping row a pharmacist verified (the same rule as `duplicate_certainty` on the server). A spelling match, an
 * unverified brand row, or anything still loading is not confirmed.
 */
export function resultIsConfirmed(result: ResolveResult | "loading" | "error" | null | undefined): boolean {
  return typeof result === "object" && result !== null && result.status === "resolved"
    && (result.match_type === "generic" || (result.match_type === "exact" && result.verified === true));
}

/** Rows that belong to a duplicate group in which at least one link is not confirmed: say "possible", never "same". */
export function possibleDuplicateRows(entries: (DrugEntry & { linkConfirmed: boolean })[]): Set<RowId> {
  const byId = new Map(entries.map((e) => [e.id, e]));
  const out = new Set<RowId>();
  for (const ids of duplicateGroups(entries).values()) {
    if (ids.every((id) => byId.get(id)?.linkConfirmed === true)) continue;
    for (const id of ids) out.add(id);
  }
  return out;
}

/** Row id → the number of rows that share its drug (only rows that are part of a duplicate). */
export function duplicateCountByRow(entries: DrugEntry[]): Map<RowId, number> {
  const out = new Map<RowId, number>();
  for (const ids of duplicateGroups(entries).values()) for (const id of ids) out.set(id, ids.length);
  return out;
}
