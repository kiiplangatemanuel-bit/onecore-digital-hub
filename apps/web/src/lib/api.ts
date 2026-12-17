import { useSyncExternalStore } from "react";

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

export class ApiNotConfiguredError extends Error {
  constructor(
    message = "The OneCore API is not connected. Configure VITE_ONECORE_API_URL to connect to a live backend.",
  ) {
    super(message);
    this.name = "ApiNotConfiguredError";
  }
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

export type PublicProduct = {
  slug: string;
  name: string;
  description: string;
  category: string;
  version: string;
  features: string[];
  url: string;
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
  branches: Array<{ id: string; code: string; name: string }>;
  actions: string[];
  workflow_actions: string[];
  policy: string;
};

export type AuthSessionState = {
  token: string | null;
  ready: boolean;
  isAuthenticated: boolean;
};

const CSRF_COOKIE_NAME = "onecore_csrf_token";

// Keep the access token and CSRF token exclusively in JavaScript memory; never
// persist bearer tokens in localStorage or sessionStorage.
let authState: AuthSessionState = { token: null, ready: true, isAuthenticated: false };
let csrfToken: string | null = null;
let activeOrganizationId: string | null = null;
let restoreInFlight: Promise<string | null> | null = null;
const listeners = new Set<() => void>();

function notify() {
  for (const listener of listeners) listener();
}

export function getApiBaseUrl(): string {
  const raw = (import.meta.env.VITE_ONECORE_API_URL as string | undefined) ?? "";
  return raw.trim().replace(/\/+$/, "");
}

export function isApiConfigured(): boolean {
  return getApiBaseUrl().length > 0;
}

export function getActiveOrganizationId(): string | null {
  return activeOrganizationId;
}

export function setActiveOrganizationId(organizationId: string | null) {
  activeOrganizationId = organizationId;
}

export function getAuthToken(): string | null {
  return authState.token;
}

export function setAuthToken(token: string | null) {
  authState = { token, ready: true, isAuthenticated: !!token };
  if (!token) {
    csrfToken = null;
  }
  notify();
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined" || !document.cookie) return null;
  for (const pair of document.cookie.split(";")) {
    const idx = pair.indexOf("=");
    if (idx <= 0) continue;
    const name = pair.slice(0, idx).trim();
    if (name === CSRF_COOKIE_NAME) {
      return decodeURIComponent(pair.slice(idx + 1).trim());
    }
  }
  return null;
}

export function getCsrfToken(): string | null {
  return csrfToken ?? readCsrfCookie();
}

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

/**
 * Reset module session state (intended for unit/integration test isolation).
 */
export function resetAuthSessionForTest(ready = !isApiConfigured()) {
  authState = { token: null, ready, isAuthenticated: false };
  csrfToken = null;
  activeOrganizationId = null;
  restoreInFlight = null;
  notify();
}

export function useAuthSession(): AuthSessionState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => authState,
    () => authState,
  );
}

export function describeApiError(error: unknown): string {
  if (error instanceof ApiNotConfiguredError) return error.message;
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Request failed. Please check your connection and try again.";
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  skipOrgHeader?: boolean;
};

function buildApiUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const normalized = path.startsWith("/") ? path : `/${path}`;
  if (normalized.startsWith("/api/v1/")) return `${base}${normalized}`;
  return `${base}/api/v1${normalized}`;
}

async function parseErrorResponse(res: Response): Promise<ApiError> {
  let detail: unknown = undefined;
  let message = `Request failed (${res.status})`;
  try {
    const data = (await res.json()) as { detail?: unknown; message?: string };
    detail = data.detail ?? data;
    if (typeof data.detail === "string") message = data.detail;
    else if (typeof data.message === "string") message = data.message;
  } catch {
    /* non-JSON response */
  }
  return new ApiError(message, res.status, detail);
}

async function fetchCsrfContext(): Promise<{ csrf_token: string; has_refresh_cookie: boolean }> {
  const res = await fetch(buildApiUrl("/auth/session/csrf"), {
    method: "GET",
    credentials: "include",
  });
  if (!res.ok) throw await parseErrorResponse(res);
  const data = (await res.json()) as { csrf_token: string; has_refresh_cookie: boolean };
  if (data.csrf_token) {
    csrfToken = data.csrf_token;
  }
  return data;
}

/**
 * Restore an active in-memory access token after page load or browser reload
 * using the HttpOnly refresh cookie and CSRF double-submit token.
 */
export async function restoreSession(): Promise<string | null> {
  if (!isApiConfigured()) {
    authState = { token: null, ready: true, isAuthenticated: false };
    notify();
    return null;
  }
  if (authState.token && authState.ready) {
    return authState.token;
  }
  if (restoreInFlight) {
    return restoreInFlight;
  }

  authState = { token: authState.token, ready: false, isAuthenticated: !!authState.token };
  notify();

  restoreInFlight = (async () => {
    try {
      const csrfState = await fetchCsrfContext();
      if (!csrfState.has_refresh_cookie) {
        authState = { token: null, ready: true, isAuthenticated: false };
        notify();
        return null;
      }
      const tokenToSend = csrfState.csrf_token || getCsrfToken() || "";
      const refreshRes = await fetch(buildApiUrl("/auth/refresh"), {
        method: "POST",
        headers: tokenToSend ? { "X-OneCore-CSRF": tokenToSend } : {},
        credentials: "include",
      });
      if (!refreshRes.ok) {
        authState = { token: null, ready: true, isAuthenticated: false };
        csrfToken = null;
        notify();
        return null;
      }
      const payload = (await refreshRes.json()) as {
        access_token?: string;
        csrf_token?: string;
      };
      if (payload.csrf_token) {
        csrfToken = payload.csrf_token;
      }
      const nextToken = payload.access_token ?? null;
      authState = { token: nextToken, ready: true, isAuthenticated: !!nextToken };
      notify();
      return nextToken;
    } catch {
      authState = { token: null, ready: true, isAuthenticated: false };
      csrfToken = null;
      notify();
      return null;
    } finally {
      restoreInFlight = null;
    }
  })();

  return restoreInFlight;
}

export async function refreshSession(): Promise<string | null> {
  if (!isApiConfigured()) return null;
  let tokenToSend = getCsrfToken();
  if (!tokenToSend) {
    const csrfState = await fetchCsrfContext();
    tokenToSend = csrfState.csrf_token;
    if (!csrfState.has_refresh_cookie) {
      setAuthToken(null);
      return null;
    }
  }
  const res = await fetch(buildApiUrl("/auth/refresh"), {
    method: "POST",
    headers: tokenToSend ? { "X-OneCore-CSRF": tokenToSend } : {},
    credentials: "include",
  });
  if (!res.ok) {
    setAuthToken(null);
    throw await parseErrorResponse(res);
  }
  const payload = (await res.json()) as {
    access_token: string;
    csrf_token?: string;
  };
  if (payload.csrf_token) {
    csrfToken = payload.csrf_token;
  }
  setAuthToken(payload.access_token);
  return payload.access_token;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = buildApiUrl(path);
  const headers: Record<string, string> = {
    ...(options.headers ?? {}),
  };
  if (authState.token) {
    headers.Authorization = `Bearer ${authState.token}`;
  }
  if (!options.skipOrgHeader && activeOrganizationId) {
    headers["X-Organization-ID"] = activeOrganizationId;
  }
  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    if (options.body instanceof FormData || typeof options.body === "string") {
      body = options.body;
    } else {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }
  }
  const res = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body,
    credentials: "include",
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function publicApiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return apiRequest<T>(path, { ...options, skipOrgHeader: true });
}

export async function apiUpload<T>(path: string, file: File, fieldName = "file"): Promise<T> {
  const form = new FormData();
  form.append(fieldName, file);
  return apiRequest<T>(path, { method: "POST", body: form });
}

export async function apiDownloadAsset(path: string): Promise<Blob> {
  const url = buildApiUrl(path);
  const headers: Record<string, string> = {};
  if (authState.token) headers.Authorization = `Bearer ${authState.token}`;
  if (activeOrganizationId) headers["X-Organization-ID"] = activeOrganizationId;
  const res = await fetch(url, { headers, credentials: "include" });
  if (!res.ok) throw await parseErrorResponse(res);
  return res.blob();
}

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me", { skipOrgHeader: true }),
  organizations: () => apiRequest<OrganizationSummary[]>("/organizations", { skipOrgHeader: true }),
  workspaceAccess: () => apiRequest<WorkspaceAccess>("/workspace/access"),
  restoreSession,
  refreshSession,
  login: async (
    email: string,
    password: string,
    audience: "customer" | "admin" = "customer",
  ) => {
    const url = buildApiUrl("/auth/login");
    const form = new URLSearchParams();
    form.set("username", email);
    form.set("password", password);
    form.set("scope", audience);
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
      credentials: "include",
    });
    if (!res.ok) throw await parseErrorResponse(res);
    const payload = (await res.json()) as {
      access_token?: string;
      csrf_token?: string;
      mfa_required?: boolean;
      mfa_enrollment_required?: boolean;
      challenge_token?: string;
    };
    if (payload.csrf_token) {
      csrfToken = payload.csrf_token;
    }
    if (payload.access_token && !payload.mfa_required && !payload.mfa_enrollment_required) {
      setAuthToken(payload.access_token);
    }
    return payload;
  },
  verifyMfaChallenge: async (challengeToken: string, code: string) => {
    const payload = await apiRequest<{ access_token: string; csrf_token?: string }>(
      "/auth/mfa/challenge",
      {
        method: "POST",
        body: { challenge_token: challengeToken, code },
        skipOrgHeader: true,
      },
    );
    if (payload.csrf_token) {
      csrfToken = payload.csrf_token;
    }
    if (payload.access_token) {
      setAuthToken(payload.access_token);
    }
    return payload;
  },
  logout: async () => {
    try {
      if (isApiConfigured()) {
        const headers: Record<string, string> = {};
        const tokenToSend = getCsrfToken();
        if (tokenToSend) {
          headers["X-OneCore-CSRF"] = tokenToSend;
        }
        await apiRequest("/auth/logout", {
          method: "POST",
          headers,
          skipOrgHeader: true,
        });
      }
    } catch {
      /* always clear local session state */
    } finally {
      setAuthToken(null);
      setActiveOrganizationId(null);
    }
  },
};

export type WebsiteReviewCategoryKey =
  | "onecore_websites"
  | "website_design_development"
  | "erp_implementations"
  | "school_management"
  | "university_management"
  | "corporate_software"
  | "ict_consultancy_support";

export const WEBSITE_REVIEW_CATEGORIES: Array<{
  key: WebsiteReviewCategoryKey;
  label: string;
}> = [
  { key: "onecore_websites", label: "OneCore websites" },
  { key: "website_design_development", label: "Website design and development services" },
  { key: "erp_implementations", label: "ERP implementations" },
  { key: "school_management", label: "School management systems" },
  { key: "university_management", label: "University management systems" },
  { key: "corporate_software", label: "Corporate software solutions" },
  { key: "ict_consultancy_support", label: "ICT consultancy and support" },
];

export type PublicWebsiteReview = {
  id: number;
  reviewer_name: string;
  organization_name: string;
  service_category: WebsiteReviewCategoryKey;
  service_label: string;
  rating: number;
  feedback: string;
  reviewed_at: string;
  verified: boolean;
  verification_label: string;
};

export type PublicWebsiteReviewFeed = {
  items: PublicWebsiteReview[];
  total: number;
  has_more: boolean;
};

export type ReviewApprovalHistoryEntry = {
  decision: string;
  actor_role: string;
  reason?: string;
  previous_status?: string | null;
  new_status?: string | null;
  decided_at: string;
};

export type WebsiteReviewReportSummary = {
  id: number;
  reason: string;
  details: string;
  status: string;
  created_at: string;
};

export type AdminWebsiteReview = PublicWebsiteReview & {
  status: "pending_approval" | "approved" | "rejected" | "archived" | "removed" | string;
  organization_id: number | null;
  verification_basis?: string;
  report_count: number;
  total_report_count?: number;
  last_report_reason?: string | null;
  reports?: WebsiteReviewReportSummary[];
  approval_history: ReviewApprovalHistoryEntry[];
  created_at?: string;
  updated_at: string;
};

export type WebsiteReviewSubmitInput = {
  organization_id?: number;
  organization_name: string;
  reviewer_display_name: string;
  service_category: WebsiteReviewCategoryKey;
  rating: number;
  feedback: string;
};

export type AdminWebsiteReviewFilters = {
  status?: string;
  category?: string;
  organization_id?: number;
  limit?: number;
  offset?: number;
};

export const reviewsApi = {
  listPublic: (params: { category?: string; limit?: number; offset?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.category && params.category !== "all") query.set("category", params.category);
    if (params.limit !== undefined) query.set("limit", String(params.limit));
    if (params.offset !== undefined) query.set("offset", String(params.offset));
    const qs = query.toString();
    return publicApiRequest<PublicWebsiteReviewFeed>(`/public-site/reviews${qs ? `?${qs}` : ""}`);
  },
  submit: (payload: WebsiteReviewSubmitInput) =>
    apiRequest<{ id: number; status: string; verified?: boolean; message?: string }>(
      "/public-site/reviews",
      {
        method: "POST",
        body: payload,
      },
    ),
  report: (reviewId: number, reason: string, details = "") =>
    apiRequest<{ reported: boolean; review_id?: number; report_id?: number }>(
      `/public-site/reviews/${reviewId}/report`,
      {
        method: "POST",
        body: { reason, details },
      },
    ),
  adminList: (params: string | AdminWebsiteReviewFilters = "all") => {
    const filters: AdminWebsiteReviewFilters =
      typeof params === "string" ? { status: params } : params;
    const query = new URLSearchParams();
    if (filters.status && filters.status !== "all") query.set("status", filters.status);
    if (filters.category && filters.category !== "all") query.set("category", filters.category);
    if (filters.organization_id !== undefined) {
      query.set("organization_id", String(filters.organization_id));
    }
    if (filters.limit !== undefined) query.set("limit", String(filters.limit));
    if (filters.offset !== undefined) query.set("offset", String(filters.offset));
    const qs = query.toString();
    return apiRequest<AdminWebsiteReview[]>(`/admin/public-site/reviews${qs ? `?${qs}` : ""}`, {
      skipOrgHeader: true,
    });
  },
  adminEdit: (
    reviewId: number,
    patch: Partial<{
      reviewer_name: string;
      organization_name: string;
      service_category: WebsiteReviewCategoryKey;
      rating: number;
      feedback: string;
      reason: string;
    }>,
  ) =>
    apiRequest<AdminWebsiteReview>(`/admin/public-site/reviews/${reviewId}`, {
      method: "PATCH",
      body: patch,
      skipOrgHeader: true,
    }),
  adminModerate: (
    reviewId: number,
    action: "approve" | "reject" | "archive" | "remove" | "restore" | "dismiss_reports",
    reason: string,
  ) =>
    apiRequest<AdminWebsiteReview>(`/admin/public-site/reviews/${reviewId}/moderate`, {
      method: "POST",
      body: { action, reason },
      skipOrgHeader: true,
    }),
};

// Automatically restore a cookie-backed session on browser boot when the API is configured.
if (
  typeof window !== "undefined" &&
  typeof import.meta.env.VITEST === "undefined" &&
  isApiConfigured()
) {
  authState = { token: null, ready: false, isAuthenticated: false };
  void restoreSession();
}
