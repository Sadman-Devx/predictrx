import { api } from "./api";
import type { ConsentRecord, ConsentScope, Patient } from "./types";

/** Display order. Matches the backend `Consent.SCOPES`. */
export const CONSENT_SCOPES: readonly ConsentScope[] = ["analysis", "family_view", "retain_images"];

/** GET /api/patients/{id}/consents/ - list recorded consent rows (owner only). */
export const listConsents = (patientId: number) => api<ConsentRecord[]>(`/patients/${patientId}/consents/`);

/** POST /api/patients/{id}/consents/ - records one consent scope (owner only; the server writes the audit entry). */
export const recordConsent = (patientId: number, scope: ConsentScope, grantedBy: string) =>
  api<ConsentRecord>(`/patients/${patientId}/consents/`, {
    method: "POST",
    body: JSON.stringify({ scope, granted_by: grantedBy, granted_at: new Date().toISOString() }),
  });

/** POST /api/patients/{id}/consents/{cid}/revoke/ */
export const revokeConsent = (patientId: number, consentId: number) =>
  api<unknown>(`/patients/${patientId}/consents/${consentId}/revoke/`, {
    method: "POST",
    body: JSON.stringify({}),
  });

/** The consent records, or null when the source did not provide any list (nothing is guessed). */
export function consentsOf(source: Patient | ConsentRecord[] | null | undefined): ConsentRecord[] | null {
  const list = Array.isArray(source) ? source : Array.isArray(source?.consents) ? source.consents : null;
  if (!list) return null;
  return list.filter((c): c is ConsentRecord => !!c && typeof c.id === "number" && typeof c.scope === "string");
}

/** The active (not-revoked) record for a scope, or undefined when it is not active / unknown. */
export function activeConsent(records: ConsentRecord[] | null, scope: ConsentScope): ConsentRecord | undefined {
  return records?.find((c) => c.scope === scope && !c.revoked_at) ?? undefined;
}

/** True when the list says an analysis consent is active. Null when the list is missing / incomplete. */
export function analysisConsent(records: ConsentRecord[] | null): boolean | null {
  if (!records) return null;
  return records.some((c) => c.scope === "analysis" && !c.revoked_at);
}
