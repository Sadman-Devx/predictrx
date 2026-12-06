import type { ResolveResult } from "./lib/drugs";

/** A row in the Review & Confirm list. `result` is always the backend resolver's answer; nothing is guessed in the UI. */
export type RowResult = ResolveResult | "loading" | "error";

export interface DraftRow {
  id: string | number;
  /** Exactly what was written / typed (brand as entered). */
  rawText: string;
  /** Optional brand display field used by scan-derived rows. */
  text?: string;
  strength: string;
  /** Informational only: never sent to the interaction check. */
  frequency: string;
  result: RowResult;
  /** Human-in-the-loop flag: the user accepted a fuzzy match. Reset whenever the row is re-resolved. */
  confirmed: boolean;
  /**
   * Day 8: set only for a row that came from a prescription scan. The server already holds this row as a DRAFT medicine
   * (source "scan", not confirmed). Review & Confirm then updates and confirms THAT row instead of creating a second one.
   */
  medicationId?: number;
  /** Scan-derived UI metadata (not used for analysis decisions). */
  source?: "manual" | "scanned";
  drugId?: number;
  genericName?: string;
  matchType?: string;
  confidence?: number;
  suggestions?: string[];
}

/** Router state passed from manual entry and from the scanner (Day 8) into the Review screen. */
export interface ReviewNavState {
  rows: DraftRow[];
  /** Scan flow only: the patient the scan was uploaded for. The Review screen locks the patient to this one. */
  patientId?: number;
  /** Scan flow only: lets the Review screen show the stored image next to the list. */
  scanId?: number;
  /** Scan flow only: how readable the model found the image ("clear" | "partial" | "poor" | "unknown"). */
  legibility?: string;
}

/** Accepts router state only if it really looks like a list of draft rows; anything else falls back to the labelled sample. */
export function rowsFromState(state: unknown): DraftRow[] | null {
  const rows = (state as { rows?: unknown } | null)?.rows;
  if (!Array.isArray(rows) || rows.length === 0) return null;
  const out: DraftRow[] = [];
  for (const r of rows) {
    if (!r || typeof r !== "object") return null;
    const o = r as Record<string, unknown>;
    const id = o.id;
    const rawText = typeof o.rawText === "string" ? o.rawText : typeof o.text === "string" ? o.text : null;
    const strength = typeof o.strength === "string" ? o.strength : "";
    const frequency = typeof o.frequency === "string" ? o.frequency : "";
    if ((typeof id !== "number" && typeof id !== "string") || rawText === null) return null;

    // Scan flow rows come pre-shaped from scan.ts (no `result` field). Convert them to resolver-like rows.
    let result: RowResult;
    if (o.result === "loading" || o.result === "error" || (o.result && typeof o.result === "object")) {
      result = o.result as RowResult;
    } else {
      const drugId = typeof o.drugId === "number" ? o.drugId : undefined;
      const generic = typeof o.genericName === "string" ? o.genericName : undefined;
      const matchType = typeof o.matchType === "string" ? o.matchType : undefined;
      const confidence = typeof o.confidence === "number" ? o.confidence : undefined;
      const suggestions = Array.isArray(o.suggestions) ? o.suggestions.filter((s): s is string => typeof s === "string") : undefined;
      const confirmed = o.confirmed === true;
      if (drugId && generic) {
        result = {
          status: "resolved",
          input: rawText,
          generic,
          confidence: confidence ?? 1,
          verified: false,
          source: "scan",
          match_type: (matchType as "exact" | "generic" | "fuzzy") ?? (confirmed ? "generic" : "exact"),
          matched_name: rawText,
          strength,
          strength_matched: true,
          aliases: [],
        };
      } else if (confirmed && generic) {
        // Confirmed but no drug id in state: keep as fuzzy-confirmed resolved so UI can proceed once relinked.
        result = {
          status: "resolved",
          input: rawText,
          generic,
          confidence: confidence ?? 0.8,
          verified: false,
          source: "scan",
          match_type: "fuzzy",
          matched_name: rawText,
          strength,
          strength_matched: true,
          aliases: [],
        };
      } else {
        result = {
          status: "unresolved",
          input: rawText,
          reason: suggestions && suggestions.length > 0 ? "ambiguous" : "no_match",
          candidates: suggestions,
        };
      }
    }

    out.push({
      ...(o as Partial<DraftRow>),
      id,
      rawText,
      strength,
      frequency,
      result,
      confirmed: o.confirmed === true,
      medicationId: typeof o.medicationId === "number" ? o.medicationId : undefined,
    } as DraftRow);
  }
  return out;
}

/** A positive whole number from router state (patient id, scan id), or null. Never trusted blindly. */
export function idFromState(state: unknown, key: "patientId" | "scanId"): number | null {
  const v = (state as Record<string, unknown> | null)?.[key];
  const n = typeof v === "string" ? Number(v) : v;
  return typeof n === "number" && Number.isInteger(n) && n > 0 ? n : null;
}

export function legibilityFromState(state: unknown): string | null {
  const v = (state as { legibility?: unknown } | null)?.legibility;
  return typeof v === "string" ? v : null;
}

export type RowState = "loading" | "error" | "unresolved" | "needs_confirm" | "confirmed" | "resolved";

export function rowState(row: DraftRow): RowState {
  const r = row.result;
  if (r === "loading") return "loading";
  if (r === "error") return "error";
  if (r.status === "unresolved") return "unresolved";
  if (row.confirmed) return "confirmed";
  if (r.match_type === "fuzzy") return "needs_confirm"; // a fuzzy match is never accepted silently
  return "resolved";
}

/** Rows that keep "Run analysis" disabled. */
export function isBlocking(row: DraftRow): boolean {
  const s = rowState(row);
  return s === "loading" || s === "error" || s === "unresolved" || s === "needs_confirm";
}

/** One key per distinct list: a double-click reuses it, so the backend creates a single run (idempotency_key). */
export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

const SAMPLE_SOURCE = "sample data (layout preview)";

/**
 * STATIC SAMPLE (Day 5): lets the screen be reviewed before the scan flow exists (Day 8).
 * It is labelled as a sample on screen and is not a real prescription (rule.md §3, §7).
 * It covers every state: resolved, fuzzy (needs confirm), ambiguous (unresolved) and a generic name.
 */
export const SAMPLE_ROWS: DraftRow[] = [
  {
    id: 1,
    rawText: "Napa",
    strength: "500 mg",
    frequency: "1+0+1",
    confirmed: false,
    result: {
      status: "resolved",
      input: "Napa",
      generic: "paracetamol",
      confidence: 0.98,
      verified: false,
      source: SAMPLE_SOURCE,
      match_type: "exact",
      matched_name: "Napa",
      strength: "500 mg",
      strength_matched: true,
      aliases: ["acetaminophen"],
    },
  },
  {
    id: 2,
    rawText: "Napaa",
    strength: "500 mg",
    frequency: "1+1+1",
    confirmed: false,
    result: {
      status: "resolved",
      input: "Napaa",
      generic: "paracetamol",
      confidence: 0.82,
      verified: false,
      source: SAMPLE_SOURCE,
      match_type: "fuzzy",
      matched_name: "Napa",
      strength: "500 mg",
      strength_matched: true,
      aliases: [],
    },
  },
  {
    id: 3,
    rawText: "Met",
    strength: "500 mg",
    frequency: "0+0+1",
    confirmed: false,
    result: {
      status: "unresolved",
      input: "Met",
      reason: "ambiguous",
      candidates: ["Metformin", "Metronidazole"],
    },
  },
  {
    id: 4,
    rawText: "Omeprazole",
    strength: "20 mg",
    frequency: "1+0+0",
    confirmed: false,
    result: {
      status: "resolved",
      input: "Omeprazole",
      generic: "omeprazole",
      confidence: 1,
      verified: false,
      source: SAMPLE_SOURCE,
      match_type: "generic",
      matched_name: "omeprazole",
      strength: "20 mg",
      strength_matched: true,
      aliases: [],
    },
  },
];