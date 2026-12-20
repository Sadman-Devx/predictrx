import type { MessageKey } from "../i18n";
import { api, ApiRequestError } from "./api";

/**
 * Clinician side of the family flow (task #10). Mirrors backend/apps/patients (FamilyLinkSerializer,
 * FamilyLinkCreateSerializer, FamilyLinkCreatedSerializer, FamilyLinkDetailView). Existing endpoints only:
 *
 *   GET    /api/patients/{id}/family/        -> { count, next, previous, results: [FamilyLinkRow] }
 *   POST   /api/patients/{id}/family/        body { email, relationship, display_name?, consent_id? } -> 201 FamilyLinkRow + invited
 *   DELETE /api/patients/{id}/family/{link}/ -> 204 (switches access off; the row stays as history)
 *   PATCH  /api/patients/{id}/family/{link}/ body { notify_enabled } -> FamilyLinkRow (alert email on / off)
 */
export interface FamilyLinkRow {
  id: number;
  family_user_id: number | null;
  family_email: string;
  family_display_name: string;
  relationship: string;
  consent_id: number | null;
  /** The link itself is switched on. */
  is_active: boolean;
  /** True only while the link is on AND the family-view consent it rests on is still active. */
  access_active: boolean;
  /** The alert email is switched on for this person (default off). */
  notify_enabled: boolean;
  /** When the newest alert was CREATED for this person and patient; null = none yet. Not proof of delivery. */
  last_alert_at: string | null;
}

export interface FamilyLinkInput {
  email: string;
  relationship: string;
  display_name?: string;
}

export interface FamilyLinkCreated {
  link: FamilyLinkRow | null;
  /** True when a new family account was created (the server then sends the invitation email). */
  invited: boolean;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function str(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function id(value: unknown): number | null {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : null;
}

/** One row, or null when it has no usable id. Booleans are taken only when the server really sent a boolean. */
export function parseFamilyLink(item: unknown): FamilyLinkRow | null {
  if (!isObject(item)) return null;
  const linkId = id(item.id);
  if (linkId === null) return null;
  return {
    id: linkId,
    family_user_id: id(item.family_user_id),
    family_email: str(item.family_email),
    family_display_name: str(item.family_display_name),
    relationship: str(item.relationship),
    consent_id: id(item.consent_id),
    is_active: item.is_active === true,
    access_active: item.access_active === true,
    notify_enabled: item.notify_enabled === true,
    last_alert_at: str(item.last_alert_at) || null,
  };
}

/** Accepts the `{ results }` envelope or a plain array. */
export function parseFamilyLinks(body: unknown): FamilyLinkRow[] {
  const list: unknown = isObject(body) ? body.results : body;
  if (!Array.isArray(list)) return [];
  return list.map(parseFamilyLink).filter((row): row is FamilyLinkRow => row !== null);
}

export async function listFamilyLinks(patientId: number, signal?: AbortSignal): Promise<FamilyLinkRow[]> {
  return parseFamilyLinks(await api<unknown>(`/patients/${patientId}/family/`, { signal }));
}

export async function inviteFamilyMember(patientId: number, input: FamilyLinkInput): Promise<FamilyLinkCreated> {
  const body: Record<string, string> = {
    email: input.email.trim(),
    relationship: input.relationship.trim(),
  };
  const name = input.display_name?.trim();
  if (name) body.display_name = name;

  const res = await api<unknown>(`/patients/${patientId}/family/`, { method: "POST", body: JSON.stringify(body) });
  return {
    link: parseFamilyLink(res),
    invited: isObject(res) && res.invited === true,
  };
}

/** PATCH /api/patients/{id}/family/{link}/ — switch the alert email of one family member on or off. */
export async function setFamilyNotify(patientId: number, linkId: number, enabled: boolean): Promise<FamilyLinkRow | null> {
  const res = await api<unknown>(`/patients/${patientId}/family/${linkId}/`, {
    method: "PATCH",
    body: JSON.stringify({ notify_enabled: enabled }),
  });
  return parseFamilyLink(res);
}

export async function unlinkFamilyMember(patientId: number, linkId: number): Promise<void> {
  await api<void>(`/patients/${patientId}/family/${linkId}/`, { method: "DELETE" });
}

/** The machine code of an API error: the top-level code, or the one inside `details` (same rule as the scan screen). */
function codeOf(err: ApiRequestError): string | undefined {
  const body: any = err.body as any;
  const top = body?.error?.code;
  if (typeof top === "string") return top;
  const inner = body?.error?.details;
  return isObject(inner) && typeof inner.code === "string" ? inner.code : undefined;
}

/** Text for a failed invite or unlink. The frontend switches on the code, never on the English message. */
export function familyLinkErrorKey(err: unknown, fallback: MessageKey = "family.links.err.generic"): MessageKey {
  if (!(err instanceof ApiRequestError)) return fallback;
  if (err.status === 0) return "login.network";

  switch (codeOf(err)) {
    case "family_consent_required":
    case "invalid_consent":
      return "family.links.err.consent";
    case "already_linked":
      return "family.links.err.already";
    case "too_many_family_links":
      return "family.links.err.tooMany";
    case "family_account_unavailable":
      return "family.links.err.unavailable";
    case "validation_error":
      return "family.links.err.invalid";
    default:
      break;
  }

  if (err.status === 429) return "family.links.err.throttled";
  if (err.status === 404) return "patients.notFound";
  if (err.status === 403) return "consent.error.forbidden";
  if (err.status >= 500) return "login.server";
  return fallback;
}

