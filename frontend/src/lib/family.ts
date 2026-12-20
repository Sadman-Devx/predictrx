import { api } from "./api";
import type { FamilyPatient, FamilySummary, Severity } from "./types";

const SEVERITIES: readonly string[] = ["major", "moderate", "minor", "unknown"];

/**
 * #9 (additive): richer shapes that EXTEND the existing FamilyPatient / FamilySummary in lib/types.ts.
 * Nothing in types.ts is renamed or removed, so anything built on the old shape still compiles.
 */
export interface FamilyPatientItem extends FamilyPatient {
  /** null = the server did not say. */
  has_analysis: boolean | null;
  /** Highest severity of the latest completed analysis; null = no analysis has been shared yet. */
  severity: Severity | null;
  needs_review: boolean;
  updated_at: string | null;
}

export interface FamilySummaryView extends FamilySummary {
  has_analysis: boolean | null;
  needs_review: boolean;
  /** Fixed "talk to your doctor" sentence from the server. "" when the server did not send that language. */
  talk_bn: string;
  talk_en: string;
  /** Fixed server notices, e.g. "the same medicine appears more than once". Names are generic names only. */
  notices: FamilyNotice[];
}

export interface FamilyNotice {
  kind: string;
  /** Generic name, or null when the server did not show one. */
  medicine: string | null;
  message_bn: string;
  message_en: string;
}

/** One finished analysis of a shared patient (no medicine names, no finding text). */
export interface FamilyTimelinePoint {
  /** Calendar day in the family member's own time zone, "YYYY-MM-DD" ("" when unknown). */
  date: string;
  occurred_at: string | null;
  level: Severity;
  needs_review: boolean;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function str(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function positiveInt(value: unknown): number | null {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : null;
}

/** A severity the UI knows, else null. An unknown value is shown as "no level", never as a made-up one. */
function severityOf(value: unknown): Severity | null {
  const s = str(value);
  return SEVERITIES.includes(s) ? (s as Severity) : null;
}

/** true / false only when the server really sent a boolean; otherwise null (not assumed). */
function flag(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

/** Names only. Strength and frequency are left out on purpose: the family view never carries dosing (design.md §1.6). */
function medicineNames(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const out: string[] = [];
  for (const item of value) {
    const name = typeof item === "string" ? item.trim() : isObject(item) ? str(item.generic_name) || str(item.name) || str(item.raw_text) : "";
    if (name && !out.includes(name)) out.push(name);
  }
  return out;
}

/**
 * GET /api/family/patients/ — `{ count, next, previous, results: [...] }`; a plain array is accepted too.
 * Each row (FamilyPatientItemSerializer): patient_id, patient_code, relationship, has_analysis, highest_severity,
 * needs_review, last_updated, consent. Rows without a usable patient id are dropped.
 */
export function parseFamilyList(body: unknown): FamilyPatientItem[] {
  const list: unknown = isObject(body) ? body.results : body;
  if (!Array.isArray(list)) return [];
  const out: FamilyPatientItem[] = [];
  for (const item of list) {
    if (!isObject(item)) continue;
    const id = positiveInt(item.patient_id) ?? positiveInt(item.id);
    if (id === null) continue;
    out.push({
      id,
      patient_code: str(item.patient_code),
      relationship: str(item.relationship),
      has_analysis: flag(item.has_analysis),
      severity: severityOf(item.highest_severity) ?? severityOf(item.severity),
      needs_review: item.needs_review === true,
      updated_at: str(item.last_updated) || str(item.updated_at) || null,
    });
  }
  return out;
}

/**
 * GET /api/family/patients/{id}/summary/ — the read-only latest summary (FamilySummarySerializer).
 * Real fields: alert { level, needs_review, message_bn, message_en }, talk_to_doctor_bn/en, medicines (strings),
 * last_updated, consent { granted_by }, disclaimer_version, has_analysis.
 * The old field names are kept as fallbacks, so a small rename on the server does not blank the page. A value that is
 * not the expected type is dropped; an unknown severity is shown as "no level".
 */
export function parseFamilySummary(body: unknown, fallbackId: number): FamilySummaryView | null {
  if (!isObject(body)) return null;
  const consent = isObject(body.consent) ? body.consent : {};
  const alert = isObject(body.alert) ? body.alert : {};
  const disclaimer = isObject(body.disclaimer) ? body.disclaimer : {};

  return {
    patient_id: positiveInt(body.patient_id) ?? fallbackId,
    patient_code: str(body.patient_code),
    relationship: str(body.relationship),
    severity: severityOf(alert.level) ?? severityOf(body.highest_severity) ?? severityOf(body.severity),
    text_bn: str(alert.message_bn) || str(body.summary_bn) || str(body.patient_card_bn),
    text_en: str(alert.message_en) || str(body.summary_en) || str(body.patient_card_en),
    medicines: medicineNames(body.medicines),
    updated_at: str(body.updated_at) || str(body.last_updated) || str(body.finished_at) || null,
    consent_granted_by: str(body.consent_granted_by) || str(consent.granted_by),
    disclaimer_version: str(body.disclaimer_version) || str(disclaimer.version),
    has_analysis: flag(body.has_analysis),
    needs_review: alert.needs_review === true,
    talk_bn: str(body.talk_to_doctor_bn),
    talk_en: str(body.talk_to_doctor_en),
    notices: noticesOf(body.notices),
  };
}

function noticesOf(value: unknown): FamilyNotice[] {
  if (!Array.isArray(value)) return [];
  const out: FamilyNotice[] = [];
  for (const item of value) {
    if (!isObject(item)) continue;
    const bn = str(item.message_bn);
    const en = str(item.message_en);
    if (!bn && !en) continue;
    out.push({ kind: str(item.kind), medicine: str(item.medicine) || null, message_bn: bn, message_en: en });
  }
  return out;
}

/** GET /api/family/patients/{id}/timeline/ — `{ results: [{ date, occurred_at, level, needs_review }] }`, newest first. */
export function parseFamilyTimeline(body: unknown): FamilyTimelinePoint[] {
  const list: unknown = isObject(body) ? body.results : null;
  if (!Array.isArray(list)) return [];
  const out: FamilyTimelinePoint[] = [];
  for (const item of list) {
    if (!isObject(item)) continue;
    out.push({
      date: str(item.date),
      occurred_at: str(item.occurred_at) || null,
      level: severityOf(item.level) ?? "unknown",
      needs_review: item.needs_review === true,
    });
  }
  return out;
}

export async function getFamilyTimeline(patientId: number, signal?: AbortSignal): Promise<FamilyTimelinePoint[]> {
  return parseFamilyTimeline(await api<unknown>(`/family/patients/${patientId}/timeline/`, { signal }));
}

/** GET /api/family/patients/ — patients linked to the signed-in family user with an active consent. */
export async function listFamilyPatients(signal?: AbortSignal): Promise<FamilyPatientItem[]> {
  return parseFamilyList(await api<unknown>("/family/patients/", { signal }));
}

/** Every successful read is written to the AuditLog by the server. */
export async function getFamilySummary(patientId: number, signal?: AbortSignal): Promise<FamilySummaryView | null> {
  return parseFamilySummary(await api<unknown>(`/family/patients/${patientId}/summary/`, { signal }), patientId);
}
