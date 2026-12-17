import { useEffect, useSyncExternalStore } from "react";

const LEGACY_TOKEN_STORAGE_KEY = "onecore_access_token";
const ORG_STORAGE_KEY = "onecore_organization_id";
const REFRESH_SKEW_MS = 30_000;

export class ApiNotConfiguredError extends Error {
  constructor(message = "The OneCore API is not connected. Configure VITE_ONECORE_API_URL.") {
    super(message);
    this.name = "ApiNotConfiguredError";
  }
}

export class ApiError extends Error {
  status: number;
  detail?: unknown;

  constructor(message: string, status = 500, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export type CurrentUser = {
  id: number;
  email: string;
  full_name: string;
  platform_role: string;
  is_active?: boolean;
  phone?: string;
};

export type PublicProduct = {
  slug: string;
  name: string;
  category: string;
  version: string;
  description: string;
  features: string[];
  url: string;
};

export type OrganizationMembership = {
  id: number;
  name: string;
  slug: string;
  industry?: string;
  country?: string;
  currency?: string;
};

export type UserSessionSummary = {
  id: string;
  device_name: string;
  user_agent: string;
  auth_method: string;
  mfa_verified: boolean;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_reason: string;
  invalidated_by_auth_version: boolean;
  current: boolean;
};

export type LoginResponse = {
  access_token?: string;
  token_type?: string;
  csrf_token?: string;
  mfa_required?: boolean;
  challenge_token?: string;
  methods?: string[];
  mfa_enrollment_required?: boolean;
};

type AuthSnapshot = {
  token: string | null;
  ready: boolean;
  isAuthenticated: boolean;
  mfaSetupRequired: boolean;
};

let inMemoryAccessToken: string | null = null;
let inMemoryMfaSetupToken: string | null = null;
let inMemoryCsrfToken: string | null = null;
let inMemoryActiveOrganizationId: string | null = null;
let accessTokenExpiresAtMs: number | null = null;
let sessionBootstrapped = false;
let inFlightRestore: Promise<string | null> | null = null;
let inFlightRefresh: Promise<string | null> | null = null;

const listeners = new Set<() => void>();
let snapshotCache: AuthSnapshot = {
  token: null,
  ready: false,
  isAuthenticated: false,
  mfaSetupRequired: false,
};

function clearLegacyTokenStorage(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY);
    window.sessionStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY);
  } catch {
    /* storage unavailable */
  }
}

clearLegacyTokenStorage();

function syncSnapshot(): void {
  const ready = sessionBootstrapped || !isApiConfigured();
  const next: AuthSnapshot = {
    token: inMemoryAccessToken,
    ready,
    isAuthenticated: Boolean(inMemoryAccessToken),
    mfaSetupRequired: Boolean(inMemoryMfaSetupToken),
  };
  if (
    snapshotCache.token === next.token &&
    snapshotCache.ready === next.ready &&
    snapshotCache.isAuthenticated === next.isAuthenticated &&
    snapshotCache.mfaSetupRequired === next.mfaSetupRequired
  ) {
    return;
  }
  snapshotCache = next;
  for (const listener of listeners) {
    listener();
  }
}

function getAuthSnapshot(): AuthSnapshot {
  return snapshotCache;
}

export function subscribeAuthState(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function parseJwtExpiryMs(token: string | null): number | null {
  if (!token) return null;
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const json = atob(padded);
    const payload = JSON.parse(json) as { exp?: unknown };
    return typeof payload.exp === "number" ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}

function isTokenFresh(): boolean {
  if (!inMemoryAccessToken) return false;
  if (accessTokenExpiresAtMs === null) return true;
  return Date.now() + REFRESH_SKEW_MS < accessTokenExpiresAtMs;
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_ONECORE_API_URL;
  if (typeof configured !== "string") return "";
  return configured.trim().replace(/\/+$/, "");
}

export function isApiConfigured(): boolean {
  return Boolean(getApiBaseUrl());
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(
  token: string | null,
  options?: { csrfToken?: string | null; expiresAt?: string | null },
): void {
  clearLegacyTokenStorage();
  inMemoryAccessToken = token && token.trim() ? token.trim() : null;
  if (inMemoryAccessToken) {
    inMemoryMfaSetupToken = null;
    sessionBootstrapped = true;
    const parsedIso = options?.expiresAt ? Date.parse(options.expiresAt) : Number.NaN;
    accessTokenExpiresAtMs = Number.isFinite(parsedIso)
      ? parsedIso
      : parseJwtExpiryMs(inMemoryAccessToken);
  } else {
    accessTokenExpiresAtMs = null;
  }
  if (options?.csrfToken !== undefined) {
    inMemoryCsrfToken = options.csrfToken;
  }
  syncSnapshot();
}

export function getMfaSetupToken(): string | null {
  return inMemoryMfaSetupToken;
}

export function setMfaSetupToken(token: string | null): void {
  inMemoryMfaSetupToken = token && token.trim() ? token.trim() : null;
  if (inMemoryMfaSetupToken) {
    inMemoryAccessToken = null;
    accessTokenExpiresAtMs = null;
  }
  syncSnapshot();
}

export function getActiveOrganizationId(): string | null {
  if (inMemoryActiveOrganizationId) return inMemoryActiveOrganizationId;
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(ORG_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setActiveOrganizationId(organizationId: string | null): void {
  const normalized = organizationId && organizationId.trim() ? organizationId.trim() : null;
  inMemoryActiveOrganizationId = normalized;
  if (typeof window === "undefined") return;
  try {
    if (normalized) window.sessionStorage.setItem(ORG_STORAGE_KEY, normalized);
    else window.sessionStorage.removeItem(ORG_STORAGE_KEY);
    window.localStorage.removeItem(ORG_STORAGE_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function resetClientSessionStateForTest(): void {
  inMemoryAccessToken = null;
  inMemoryMfaSetupToken = null;
  inMemoryCsrfToken = null;
  inMemoryActiveOrganizationId = null;
  accessTokenExpiresAtMs = null;
  sessionBootstrapped = false;
  inFlightRestore = null;
  inFlightRefresh = null;
  clearLegacyTokenStorage();
  syncSnapshot();
}

export function describeApiError(error: unknown): string {
  if (error instanceof ApiNotConfiguredError) {
    return error.message;
  }
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "The request could not be completed.";
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
};

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let message = `Request failed (${response.status})`;
  let detail: unknown;
  try {
    const data = (await response.json()) as { detail?: unknown; message?: string };
    detail = data;
    if (typeof data.detail === "string" && data.detail.trim()) {
      message = data.detail;
    } else if (typeof data.message === "string" && data.message.trim()) {
      message = data.message;
    }
  } catch {
    /* response body is not JSON */
  }
  return new ApiError(message, response.status, detail);
}

function buildUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${base}/api/v1${normalized}`;
}

async function ensureCsrfToken(): Promise<{ csrfToken: string | null; hasRefreshCookie: boolean }> {
  const url = buildUrl("/auth/session/csrf");
  const response = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
    credentials: "include",
    cache: "no-store",
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const data = (await response.json()) as {
    csrf_token?: string;
    has_refresh_cookie?: boolean;
  };
  inMemoryCsrfToken = typeof data.csrf_token === "string" ? data.csrf_token : null;
  return {
    csrfToken: inMemoryCsrfToken,
    hasRefreshCookie: Boolean(data.has_refresh_cookie),
  };
}

export async function refreshAccessToken(options?: {
  onlyIfRefreshCookiePresent?: boolean;
}): Promise<string | null> {
  if (!isApiConfigured()) {
    sessionBootstrapped = true;
    syncSnapshot();
    return null;
  }
  if (inFlightRefresh) {
    return inFlightRefresh;
  }
  inFlightRefresh = (async () => {
    try {
      let csrf = inMemoryCsrfToken;
      if (!csrf || options?.onlyIfRefreshCookiePresent) {
        const csrfState = await ensureCsrfToken();
        csrf = csrfState.csrfToken;
        if (options?.onlyIfRefreshCookiePresent && !csrfState.hasRefreshCookie) {
          setAccessToken(null);
          return null;
        }
      }
      const response = await fetch(buildUrl("/auth/refresh"), {
        method: "POST",
        headers: {
          Accept: "application/json",
          ...(csrf ? { "X-OneCore-CSRF": csrf } : {}),
        },
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok) {
        setAccessToken(null, { csrfToken: null });
        return null;
      }
      const data = (await response.json()) as {
        access_token?: string;
        csrf_token?: string;
        expires_at?: string;
      };
      if (!data.access_token) {
        setAccessToken(null);
        return null;
      }
      setAccessToken(data.access_token, {
        csrfToken: data.csrf_token ?? csrf,
        expiresAt: data.expires_at ?? null,
      });
      return inMemoryAccessToken;
    } catch {
      return null;
    } finally {
      sessionBootstrapped = true;
      inFlightRefresh = null;
      syncSnapshot();
    }
  })();
  return inFlightRefresh;
}

export async function restoreSession(): Promise<string | null> {
  if (!isApiConfigured()) {
    sessionBootstrapped = true;
    syncSnapshot();
    return null;
  }
  if (isTokenFresh()) {
    sessionBootstrapped = true;
    syncSnapshot();
    return inMemoryAccessToken;
  }
  if (inFlightRestore) {
    return inFlightRestore;
  }
  inFlightRestore = (async () => {
    try {
      return await refreshAccessToken({ onlyIfRefreshCookiePresent: true });
    } finally {
      sessionBootstrapped = true;
      inFlightRestore = null;
      syncSnapshot();
    }
  })();
  return inFlightRestore;
}

export function useAuthSession(): AuthSnapshot {
  const snapshot = useSyncExternalStore(subscribeAuthState, getAuthSnapshot, getAuthSnapshot);
  useEffect(() => {
    if (!sessionBootstrapped && isApiConfigured()) {
      void restoreSession();
    } else if (!sessionBootstrapped) {
      sessionBootstrapped = true;
      syncSnapshot();
    }
  }, []);
  return snapshot;
}

export async function publicApiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = buildUrl(path);
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(options.headers ?? {}),
  };
  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body,
    credentials: "include",
    cache: "no-store",
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function resolveBearerForRequest(
  explicitHeaders?: Record<string, string>,
): Promise<string | null> {
  if (explicitHeaders?.Authorization) {
    return null;
  }
  if (inMemoryAccessToken) {
    if (!isTokenFresh()) {
      await refreshAccessToken();
    }
    return inMemoryAccessToken;
  }
  return null;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
  allowRetry = true,
): Promise<T> {
  const url = buildUrl(path);
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(options.headers ?? {}),
  };
  const token = await resolveBearerForRequest(options.headers);
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;

  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body,
    credentials: "include",
    cache: "no-store",
  });
  if (response.status === 401 && allowRetry && !options.headers?.Authorization) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return apiRequest<T>(path, options, false);
    }
  }
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function apiUpload<T>(
  path: string,
  file: File,
  fieldName = "file",
  allowRetry = true,
): Promise<T> {
  const url = buildUrl(path);
  const formData = new FormData();
  formData.append(fieldName, file);
  const headers: Record<string, string> = {};
  const token = await resolveBearerForRequest();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;

  const response = await fetch(url, {
    method: "POST",
    headers,
    body: formData,
    credentials: "include",
  });
  if (response.status === 401 && allowRetry) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return apiUpload<T>(path, file, fieldName, false);
    }
  }
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as T;
}

export async function apiDownloadAsset(path: string, allowRetry = true): Promise<Blob> {
  const url = buildUrl(path);
  const headers: Record<string, string> = {};
  const token = await resolveBearerForRequest();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;

  const response = await fetch(url, {
    headers,
    credentials: "include",
    cache: "no-store",
  });
  if (response.status === 401 && allowRetry) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return apiDownloadAsset(path, false);
    }
  }
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return await response.blob();
}

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationMembership[]>("/organizations"),
  workspaceAccess: () =>
    apiRequest<{ modules: string[]; permissions?: string[] }>("/workspace/access"),
  login: async (payload: {
    email: string;
    password: string;
    audience?: "customer" | "admin" | "developer";
  }): Promise<LoginResponse> => {
    const url = buildUrl("/auth/login");
    const form = new URLSearchParams();
    form.set("username", payload.email.trim());
    form.set("password", payload.password);
    if (payload.audience) {
      form.set("scope", payload.audience);
    }
    const response = await fetch(url, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: form.toString(),
      credentials: "include",
      cache: "no-store",
    });
    if (!response.ok) {
      throw await parseErrorResponse(response);
    }
    const data = (await response.json()) as LoginResponse;
    if (data.mfa_enrollment_required && data.access_token) {
      setMfaSetupToken(data.access_token);
    } else if (data.access_token && !data.mfa_required) {
      setAccessToken(data.access_token, { csrfToken: data.csrf_token ?? null });
    }
    return data;
  },
  completeMfaChallenge: async (payload: {
    challenge_token: string;
    code: string;
  }): Promise<LoginResponse> => {
    const data = await publicApiRequest<LoginResponse>("/auth/mfa/challenge", {
      method: "POST",
      body: payload,
    });
    if (data.access_token) {
      setAccessToken(data.access_token, { csrfToken: data.csrf_token ?? null });
    }
    return data;
  },
  mfaStatus: () => {
    const setupToken = getMfaSetupToken();
    return apiRequest<{
      enabled: boolean;
      setup_pending: boolean;
      recovery_codes_remaining: number;
      session_management_available: boolean;
    }>("/auth/mfa/status", {
      headers:
        setupToken && !inMemoryAccessToken ? { Authorization: `Bearer ${setupToken}` } : undefined,
    });
  },
  enrollMfa: (password: string) => {
    const setupToken = getMfaSetupToken();
    return apiRequest<{ status: string; secret: string; otpauth_uri: string; expires_in: number }>(
      "/auth/mfa/enroll",
      {
        method: "POST",
        body: { password },
        headers:
          setupToken && !inMemoryAccessToken
            ? { Authorization: `Bearer ${setupToken}` }
            : undefined,
      },
    );
  },
  confirmMfa: (code: string) => {
    const setupToken = getMfaSetupToken();
    return apiRequest<{ status: string; recovery_codes: string[]; message: string }>(
      "/auth/mfa/confirm",
      {
        method: "POST",
        body: { code },
        headers:
          setupToken && !inMemoryAccessToken
            ? { Authorization: `Bearer ${setupToken}` }
            : undefined,
      },
    );
  },
  sessions: () =>
    apiRequest<{
      sessions: UserSessionSummary[];
      current_session_id: string | null;
      legacy_session: boolean;
    }>("/auth/sessions"),
  revokeSession: (sessionId: string) =>
    apiRequest<{ status: string; current_session: boolean }>(
      `/auth/sessions/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
    ),
  revokeOtherSessions: () =>
    apiRequest<{ status: string; revoked_count: number; current_session_id: string }>(
      "/auth/sessions/revoke-others",
      { method: "POST" },
    ),
  logout: async (): Promise<void> => {
    const bearer = inMemoryAccessToken;
    let csrf = inMemoryCsrfToken;
    if (isApiConfigured()) {
      try {
        if (!csrf && !bearer) {
          const csrfState = await ensureCsrfToken();
          csrf = csrfState.csrfToken;
        }
        await fetch(buildUrl("/auth/logout"), {
          method: "POST",
          headers: {
            Accept: "application/json",
            ...(bearer ? { Authorization: `Bearer ${bearer}` } : {}),
            ...(csrf ? { "X-OneCore-CSRF": csrf } : {}),
          },
          credentials: "include",
          cache: "no-store",
        });
      } catch {
        /* Clear client session state even if the network logout fails */
      }
    }
    inMemoryCsrfToken = null;
    inMemoryMfaSetupToken = null;
    setAccessToken(null);
    setActiveOrganizationId(null);
  },
  publicProducts: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
  publicSolutions: () => publicApiRequest<Array<Record<string, unknown>>>("/catalog/solutions"),
};
