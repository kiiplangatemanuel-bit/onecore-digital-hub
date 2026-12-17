const LEGACY_TOKEN_KEY = "onecore-access-token";
const ORG_KEY = "onecore-organization-id";
const CSRF_COOKIE_NAME = "onecore_csrf_token";
const CSRF_HEADER_NAME = "X-OneCore-CSRF";

let inMemoryAccessToken: string | null = null;
let inMemoryCsrfToken: string | null = null;
let refreshPromise: Promise<boolean> | null = null;
const authListeners = new Set<() => void>();

export function subscribeAuthChange(listener: () => void): () => void {
  authListeners.add(listener);
  return () => {
    authListeners.delete(listener);
  };
}

function notifyAuthChange(): void {
  authListeners.forEach((listener) => {
    try {
      listener();
    } catch {
      /* ignore listener errors */
    }
  });
}

function purgeLegacyStoredToken(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(LEGACY_TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
  try {
    window.sessionStorage.removeItem(LEGACY_TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined" || !document.cookie) return null;
  const pairs = document.cookie.split(";");
  for (const part of pairs) {
    const [rawName, ...rest] = part.trim().split("=");
    if (rawName === CSRF_COOKIE_NAME) {
      const value = decodeURIComponent(rest.join("=")).trim();
      if (value) return value;
    }
  }
  return null;
}

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken || readCsrfCookie();
}

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token && token.trim() ? token.trim() : null;
}

export class ApiNotConfiguredError extends Error {
  constructor(
    message = "The OneCore API is not connected. Set VITE_ONECORE_API_URL to connect this workspace to a OneCore backend.",
  ) {
    super(message);
    this.name = "ApiNotConfiguredError";
  }
}

export class ApiError extends Error {
  status: number;
  detail?: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_ONECORE_API_URL;
  if (typeof raw !== "string") return "";
  return raw.trim().replace(/\/+$/, "");
}

export function isApiConfigured(): boolean {
  return getApiBaseUrl().length > 0;
}

export function getAccessToken(): string | null {
  purgeLegacyStoredToken();
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token && token.trim() ? token.trim() : null;
  purgeLegacyStoredToken();
  notifyAuthChange();
}

export function getActiveOrganizationId(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

export function setActiveOrganizationId(id: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (id) window.localStorage.setItem(ORG_KEY, id);
    else window.localStorage.removeItem(ORG_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function describeApiError(error: unknown): string {
  if (error instanceof ApiNotConfiguredError) return error.message;
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return "The request to the OneCore service could not be completed.";
}

export type CurrentUser = {
  id: number;
  email: string;
  full_name: string;
  platform_role: string;
};

export type OrganizationSummary = {
  id: number;
  name: string;
  slug: string;
  role: string;
};

export type WorkspaceAccess = {
  organization_id: number;
  membership_id: number;
  role: string;
  platform_role: string;
  subscription: {
    status: string;
    plan_code: string | null;
    ends_at: string | null;
  };
  modules: string[];
  module_count: number;
  branch_scope: "*" | string[];
  branches: { id: string; code: string; name: string }[];
  actions: string[];
  workflow_actions: string[];
  policy: string;
};

export type PublicProduct = {
  slug: string;
  name: string;
  description: string;
  category: string;
  version: string;
  features: string[];
  url: string;
};

export type LoginResponse = {
  access_token?: string;
  token_type?: string;
  csrf_token?: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  challenge_token?: string;
};

type RefreshResponse = {
  access_token?: string;
  csrf_token?: string;
};

type ApiRequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  authenticated?: boolean;
};

function apiEndpoint(path: string): string {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const normalized = path.startsWith("/") ? path : `/${path}`;
  if (normalized.startsWith("/api/v1/") || normalized === "/api/v1") {
    return `${base}${normalized}`;
  }
  return `${base}/api/v1${normalized}`;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let detail: unknown;
  let message = `Request failed (${response.status})`;
  const text = await response.text().catch(() => "");
  if (text) {
    try {
      const parsed = JSON.parse(text) as { detail?: unknown; message?: string };
      detail = parsed.detail ?? parsed;
      if (typeof parsed.detail === "string") message = parsed.detail;
      else if (Array.isArray(parsed.detail) && parsed.detail.length > 0) {
        const first = parsed.detail[0] as { msg?: string };
        message = first?.msg || JSON.stringify(parsed.detail);
      } else if (typeof parsed.message === "string") {
        message = parsed.message;
      }
    } catch {
      message = text.slice(0, 300);
    }
  }
  return new ApiError(message, response.status, detail);
}

async function fetchCsrfBootstrap(): Promise<{ csrfToken: string | null; hasRefreshCookie: boolean }> {
  if (!isApiConfigured()) return { csrfToken: null, hasRefreshCookie: false };
  const existing = getCsrfToken();
  try {
    const response = await fetch(apiEndpoint("/auth/session/csrf"), {
      method: "GET",
      credentials: "include",
    });
    if (!response.ok) return { csrfToken: existing, hasRefreshCookie: false };
    const payload = (await response.json()) as {
      csrf_token?: string;
      has_refresh_cookie?: boolean;
    };
    const token = payload.csrf_token?.trim() || existing;
    if (token) setCsrfToken(token);
    return {
      csrfToken: token || null,
      hasRefreshCookie: payload.has_refresh_cookie === true,
    };
  } catch {
    return { csrfToken: existing, hasRefreshCookie: false };
  }
}

export async function refreshSession(force = false): Promise<boolean> {
  if (typeof window === "undefined" || !isApiConfigured()) return false;
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    try {
      let csrf = getCsrfToken();
      if (!csrf || !force) {
        const bootstrap = await fetchCsrfBootstrap();
        csrf = bootstrap.csrfToken || csrf;
        if (!force && !bootstrap.hasRefreshCookie && !inMemoryAccessToken) {
          return false;
        }
      }
      if (!csrf) return false;

      const response = await fetch(apiEndpoint("/auth/refresh"), {
        method: "POST",
        credentials: "include",
        headers: {
          [CSRF_HEADER_NAME]: csrf,
          "Content-Type": "application/json",
        },
        body: "{}",
      });
      if (!response.ok) {
        if (response.status === 401 || response.status === 403) {
          setAccessToken(null);
          setCsrfToken(null);
          setActiveOrganizationId(null);
        }
        return false;
      }
      const data = (await response.json()) as RefreshResponse;
      if (data.csrf_token) setCsrfToken(data.csrf_token);
      if (data.access_token) {
        setAccessToken(data.access_token);
        return true;
      }
      return false;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function ensureSessionRestored(): Promise<boolean> {
  if (getAccessToken()) return true;
  if (typeof window === "undefined" || !isApiConfigured()) return false;
  return refreshSession(false);
}

async function performRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
  allowRefreshRetry = true,
): Promise<T> {
  const { body, authenticated = true, headers: customHeaders, credentials, ...rest } = options;
  const headers = new Headers(customHeaders);

  if (authenticated) {
    if (!getAccessToken()) {
      await ensureSessionRestored();
    }
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const orgId = getActiveOrganizationId();
    if (orgId && !path.startsWith("/admin/")) {
      headers.set("X-Organization-Id", orgId);
    }
  }

  let preparedBody: BodyInit | undefined;
  if (body !== undefined && body !== null) {
    if (
      body instanceof FormData ||
      body instanceof URLSearchParams ||
      typeof body === "string" ||
      body instanceof Blob
    ) {
      preparedBody = body;
    } else {
      headers.set("Content-Type", "application/json");
      preparedBody = JSON.stringify(body);
    }
  }

  const response = await fetch(apiEndpoint(path), {
    ...rest,
    credentials: credentials ?? (path.startsWith("/auth/") ? "include" : undefined),
    headers,
    body: preparedBody,
  });

  if (
    response.status === 401 &&
    authenticated &&
    allowRefreshRetry &&
    !path.startsWith("/auth/refresh") &&
    !path.startsWith("/auth/login") &&
    !path.startsWith("/auth/logout")
  ) {
    const refreshed = await refreshSession(true);
    if (refreshed) {
      return performRequest<T>(path, options, false);
    }
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as unknown as T;
}

export async function publicApiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  return performRequest<T>(path, { ...options, authenticated: false });
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  return performRequest<T>(path, { ...options, authenticated: true });
}

export async function apiUpload<T>(path: string, file: File, fieldName = "file"): Promise<T> {
  const form = new FormData();
  form.append(fieldName, file);
  return performRequest<T>(path, {
    method: "POST",
    body: form,
    authenticated: true,
  });
}

export async function apiDownloadAsset(path: string): Promise<Blob> {
  if (!getAccessToken()) {
    await ensureSessionRestored();
  }
  const headers = new Headers();
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const orgId = getActiveOrganizationId();
  if (orgId && !path.startsWith("/admin/")) {
    headers.set("X-Organization-Id", orgId);
  }
  const response = await fetch(apiEndpoint(path), { headers });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return response.blob();
}

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationSummary[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccess>("/workspace/access"),
  workspaceDashboard: () => apiRequest<Record<string, unknown>>("/workspace/dashboard"),
  login: async (
    email: string,
    password: string,
    audience: "customer" | "admin" | "developer" = "customer",
  ) => {
    const form = new URLSearchParams();
    form.set("username", email.trim().toLowerCase());
    form.set("password", password);
    form.set("scope", audience);
    const result = await publicApiRequest<LoginResponse>("/auth/login", {
      method: "POST",
      body: form,
      credentials: "include",
    });
    if (result.csrf_token) setCsrfToken(result.csrf_token);
    if (result.access_token) {
      setAccessToken(result.access_token);
    }
    return result;
  },
  completeMfaChallenge: async (challengeToken: string, code: string) => {
    const result = await publicApiRequest<LoginResponse>("/auth/mfa/challenge", {
      method: "POST",
      body: { challenge_token: challengeToken, code: code.trim() },
      credentials: "include",
    });
    if (result.csrf_token) setCsrfToken(result.csrf_token);
    if (result.access_token) {
      setAccessToken(result.access_token);
    }
    return result;
  },
  refreshSession,
  ensureSessionRestored,
  logout: (): Promise<void> => {
    const activeToken = getAccessToken();
    const csrf = getCsrfToken();
    setAccessToken(null);
    setCsrfToken(null);
    setActiveOrganizationId(null);

    if (typeof window === "undefined" || !isApiConfigured()) {
      return Promise.resolve();
    }
    const headers: Record<string, string> = {};
    if (activeToken) headers.Authorization = `Bearer ${activeToken}`;
    if (csrf) headers[CSRF_HEADER_NAME] = csrf;
    return fetch(apiEndpoint("/auth/logout"), {
      method: "POST",
      credentials: "include",
      headers,
    })
      .then(() => undefined)
      .catch(() => undefined);
  },
};
