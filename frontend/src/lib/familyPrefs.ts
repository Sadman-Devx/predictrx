/**
 * Small per-device preferences of a family member (never tokens, never patient data beyond an id and a timestamp):
 *  - which shared patients are muted (hides the highlight and the "new update" mark on THIS device only),
 *  - when each patient's summary was last opened (to know what is new).
 * Storage can be missing or blocked: every access is wrapped, and the screen works without it.
 */
const MUTED_KEY = "predictrx.family.muted";
const SEEN_KEY = "predictrx.family.seen";

function read(key: string): Record<string, unknown> {
  try {
    const raw = window.localStorage.getItem(key);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

function write(key: string, value: Record<string, unknown>) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore */
  }
}

// Keyed by the signed-in user too, so two people on one device do not share a mute list.
const slot = (userId: number | undefined, patientId: number) => `${userId ?? 0}:${patientId}`;

export function isMuted(userId: number | undefined, patientId: number): boolean {
  return read(MUTED_KEY)[slot(userId, patientId)] === true;
}

export function setMuted(userId: number | undefined, patientId: number, muted: boolean) {
  const all = read(MUTED_KEY);
  if (muted) all[slot(userId, patientId)] = true;
  else delete all[slot(userId, patientId)];
  write(MUTED_KEY, all);
}

export function lastSeen(userId: number | undefined, patientId: number): string | null {
  const v = read(SEEN_KEY)[slot(userId, patientId)];
  return typeof v === "string" ? v : null;
}

export function markSeen(userId: number | undefined, patientId: number, updatedAt: string | null) {
  if (!updatedAt) return;
  const all = read(SEEN_KEY);
  all[slot(userId, patientId)] = updatedAt;
  write(SEEN_KEY, all);
}

/** True when the patient's latest update is newer than the one this device has opened. */
export function hasNewUpdate(userId: number | undefined, patientId: number, updatedAt: string | null): boolean {
  if (!updatedAt) return false;
  const seen = lastSeen(userId, patientId);
  if (!seen) return true;
  const a = Date.parse(updatedAt);
  const b = Date.parse(seen);
  return Number.isFinite(a) && Number.isFinite(b) ? a > b : updatedAt !== seen;
}
