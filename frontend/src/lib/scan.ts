import type { DraftRow } from "../review";
import { api, apiBlob } from "./api";
import { resolveMedications, type ResolveResult } from "./drugs";
import type { ResolutionStatus } from "./types";

// Mirrors backend/apps/clinical (ScanUploadSerializer, ScanDetailSerializer, DraftMedicationSerializer). Keep in sync with /api/schema/.
export type ScanStatus = "queued" | "processing" | "extracted" | "failed";
export type ScanMode = "prescription" | "strip";

export interface ScanUploadResponse {
  scan_id: number;
  status: ScanStatus;
  mode: ScanMode;
  /** true = the same image was just uploaded for this patient, so the existing scan is returned (no second vision call). */
  idempotent_replay: boolean;
  retain_until: string;
}

/** Resolver hint stored with a draft (basis of an automatic match, or suggestions for an unresolved row). */
export interface DraftHint {
  status?: string;
  generic?: string;
  confidence?: number;
  match_type?: string;
  verified?: boolean;
  reason?: string;
  candidates?: string[];
}

/** One DRAFT medicine read from the image. Always `confirmed_by_user: false` until a person confirms it on the Review screen. */
export interface ScanDraft {
  id: number;
  patient: number;
  scan: number | null;
  raw_text: string;
  brand_name: string;
  strength: string;
  frequency: string;
  drug: number | null;
  generic_name: string | null;
  resolution_status: ResolutionStatus;
  confirmed_by_user: boolean;
  source: string;
  resolution: DraftHint | null;
  created_at: string;
}

export interface ScanDetail {
  scan_id: number;
  patient_id: number;
  status: ScanStatus;
  mode: ScanMode;
  is_final: boolean;
  error_code: string;
  retain_until: string;
  /** true while the private image file is still stored (false once deleted/expired). */
  image_available: boolean;
  requires_confirmation: boolean;
  legibility: string | null;
  created_at: string;
  disclaimer_version: string;
  /** null while the scan is not extracted; a list (possibly empty) once extracted. */
  drafts: ScanDraft[] | null;
}

export interface DraftUpdate {
  raw_text?: string;
  brand_name?: string;
  strength?: string;
  frequency?: string;
  drug_id?: number | null;
  confirmed_by_user?: boolean;
}

/** POST /api/prescriptions/scan/ - upload the image (multipart). Poll getScan() until status is extracted/failed. */
export const uploadScan = (patientId: number, file: File, mode: ScanMode = "prescription") => {
  const form = new FormData();
  form.append("patient_id", String(patientId));
  form.append("mode", mode);
  form.append("image", file);
  return api<ScanUploadResponse>("/prescriptions/scan/", { method: "POST", body: form });
};

/** GET /api/prescriptions/scan/{id}/ - the scan and, when extracted, its draft list. */
export const getScan = (scanId: number, signal?: AbortSignal) =>
  api<ScanDetail>(`/prescriptions/scan/${scanId}/`, { signal });

/** GET /api/prescriptions/scan/{id}/image/ - the private scan image as a Blob (owner only). */
export const getScanImage = (scanId: number) => apiBlob(`/prescriptions/scan/${scanId}/image/`);

/** DELETE /api/prescriptions/scan/{id}/ - remove the stored image now (the draft rows stay). */
export const deleteScanImage = (scanId: number) => api<void>(`/prescriptions/scan/${scanId}/`, { method: "DELETE" });

/** Body for PATCH /api/medications/{id}/ when the Review screen confirms a scanned row. */
export const draftUpdateFromRow = (row: DraftRow): DraftUpdate => {
  const name = row.rawText || row.text || "";
  return {
    raw_text: name,
    brand_name: name,
    strength: row.strength,
    frequency: row.frequency,
    drug_id: row.drugId ?? null,
    confirmed_by_user: row.confirmed,
  };
};

/** Save a confirmed/edited scanned draft. The server links/unlinks the drug and sets the real resolution status. */
export const confirmScanDraft = (medicationId: number, body: DraftUpdate) =>
  api<{ id: number }>(`/medications/${medicationId}/`, { method: "PATCH", body: JSON.stringify(body) });

/** Remove a scanned draft the person deleted on the Review screen (the server refuses if a run was built from it). */
export const deleteScanDraft = (medicationId: number) =>
  api<void>(`/medications/${medicationId}/`, { method: "DELETE" });

/** Re-read a single typed medicine through the resolver (used by the inline "Check" on the Review screen). */
export async function resolveRow(row: DraftRow): Promise<ResolveResult | null> {
  const text = (row.rawText || row.text || "").trim();
  if (!text) return null;
  const { results } = await resolveMedications([{ name: text, strength: row.strength.trim() || undefined }]);
  return results[0] ?? null;
}

/** A scan draft -> a Review-screen row. Brand text is the editable name; the backend's resolution hint carries the match info. */
export function draftToRow(d: ScanDraft): DraftRow {
  const hint = d.resolution;
  const isUnknown = d.resolution_status === "unresolved";
  // "generic" is the generic name the resolver matched to; show it as a linked (read-only) name when present.
  const generic = hint?.generic;
  const genericName = !isUnknown && (d.generic_name || generic) ? (d.generic_name || generic) : undefined;
  const base = {
    id: `m-${d.id}`,
    medicationId: d.id,
    source: (d.source === "scan" ? "scanned" : "manual") as "manual" | "scanned",
    text: d.brand_name || d.raw_text,
    rawText: d.brand_name || d.raw_text,
    strength: d.strength,
    frequency: d.frequency,
    drugId: d.drug ?? undefined,
    confirmed: d.confirmed_by_user,
    genericName,
    matchType: isUnknown ? undefined : hint?.match_type,
    confidence: typeof hint?.confidence === "number" ? hint.confidence : undefined,
    suggestions: isUnknown && Array.isArray(hint?.candidates) ? hint.candidates : undefined,
  };
  if (genericName) {
    return {
      ...base,
      result: {
        status: "resolved",
        input: base.rawText,
        generic: genericName,
        confidence: typeof base.confidence === "number" ? base.confidence : 1,
        verified: false,
        source: "scan",
        match_type: ((base.matchType as "exact" | "generic" | "fuzzy" | undefined) ?? "exact"),
        matched_name: base.rawText,
        strength: base.strength,
        strength_matched: true,
        aliases: [],
      },
    };
  }
  return {
    ...base,
    result: {
      status: "unresolved",
      input: base.rawText,
      reason: base.suggestions && base.suggestions.length > 0 ? "ambiguous" : "no_match",
      candidates: base.suggestions,
    },
  };
}

export function draftsToRows(drafts: ScanDraft[]): DraftRow[] {
  return drafts.map(draftToRow);
}









