// Returns the API base URL for the current build without defaulting an explicit
// empty string to "/api" (empty string breaks requests into "/auth/...").
export function resolveApiBase(rawValue: string | undefined): string {
  const value = rawValue?.trim();
  return value ? value.replace(/\/+$/, "") : "/api";
}

const BASE = resolveApiBase(import.meta.env.VITE_API_URL);
const REFRESH_PATH = "/auth/token/refresh/";
const LOGIN_PATH = "/auth/login/";

export interface ApiErrorBody {
  code?: string;
  message?: string;
  details?: unknown;
}

export class ApiRequestError extends Error {
  constructor(
    public status: number,
    public body: unknown,
    public code?: string,
  ) {
    super(code || `HTTP ${status}`);
    this.name = "ApiRequestError";
  }
}

let accessToken: string | null = null;
let refreshPromise: Promise<boolean> | null = null;
let sessionExpiredHandler: (() => void) | null = null;

export function setSessionExpiredHandler(handler: (() => void) | null) {
  sessionExpiredHandler = handler;
}

/** Access token lives in memory only (never localStorage) so an XSS read can't steal a reusable session. */
export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getAccessToken() {
  return accessToken;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function toError(err: unknown): ApiErrorBody {
  if (!isRecord(err)) return {};
  if (isRecord(err.error)) return err.error as ApiErrorBody;
  // DRF serializers often return { field: ["msg"] }
  if (typeof err.detail === "string") return { message: err.detail, details: err };
  return { details: err };
}

async function parseBody(res: Response): Promise<unknown> {
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

async function refreshSession(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${BASE}${REFRESH_PATH}`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        if (!res.ok) {
          accessToken = null;
          sessionExpiredHandler?.();
          return false;
        }
        const body = (await parseBody(res)) as { access?: string } | null;
        accessToken = body?.access ?? null;
        if (!accessToken) sessionExpiredHandler?.();
        return Boolean(accessToken);
      } catch {
        accessToken = null;
        sessionExpiredHandler?.();
        return false;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

async function apiFetch(path: string, init: RequestInit = {}, retry = true): Promise<Response> {
  const headers = new Headers(init.headers);
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body && !headers.has("Content-Type") && !isFormData) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  const res = await fetch(`${BASE}${path}`, { ...init, headers, credentials: "include" });

  // A 401 on a normal call means the short-lived access token expired: refresh once via the httpOnly cookie.
  if (res.status === 401 && retry && path !== REFRESH_PATH && path !== LOGIN_PATH) {
    const refreshed = await refreshSession();
    if (refreshed) return apiFetch(path, init, false);
  }
  return res;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await apiFetch(path, init);
  if (res.status === 204) return undefined as T;

  const body = await parseBody(res);
  if (!res.ok) {
    const err = toError(body);
    throw new ApiRequestError(res.status, body, err.code);
  }
  return body as T;
}

// Some endpoints return a file (image/PDF). We keep the same 401->refresh handling, but return a Blob.
export async function apiBlob(path: string, init: RequestInit = {}): Promise<Blob> {
  const res = await apiFetch(path, init);
  if (!res.ok) {
    const body = await parseBody(res);
    const err = toError(body);
    throw new ApiRequestError(res.status, body, err.code);
  }
  return res.blob();
}

export type Tokens = { access: string; refresh?: string };

export async function login(email: string, password: string) {
  const data = await api<Tokens>(LOGIN_PATH, { method: "POST", body: JSON.stringify({ email, password }) });
  setAccessToken(data.access);
  return data;
}

type SocialProvider = "google" | "facebook" | "linkedin";

export interface GoogleLoginRequest {
  id_token: string;
  preferred_language?: "bn" | "en";
  role?: "doctor" | "pharmacist" | "family";
}

/** POST /api/auth/social/google/ (and other providers) - exchange a provider credential for our JWT pair. */
export async function loginWithProvider(provider: SocialProvider, payload: Record<string, unknown>) {
  const data = await api<Tokens>(`/auth/social/${provider}/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setAccessToken(data.access);
  return data;
}

export async function loginWithGoogle(payload: GoogleLoginRequest): Promise<import("./types").User> {
  await loginWithProvider("google", payload as unknown as Record<string, unknown>);
  return api<import("./types").User>("/auth/me/");
}

/** Try to rebuild a session from the refresh cookie (used on page load / hard refresh). */
export async function restoreSession(): Promise<boolean> {
  return refreshSession();
}

export async function logout() {
  try {
    await api("/auth/logout/", { method: "POST", body: JSON.stringify({}) });
  } finally {
    accessToken = null;
  }
}





