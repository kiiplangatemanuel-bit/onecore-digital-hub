import { useSyncExternalStore } from "react";

export class ApiNotConfiguredError extends Error {
  constructor(message = "The OneCore API is not connected. Configure VITE_ONECORE_API_URL.") {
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

export type CurrentUser = {
  id: number;
  email: string;
  full_name: string;
  platform_role: string;
  is_active?: boolean;
};

export type OrganizationMembership = {
  id: number;
  name: string;
  slug: string;
  role?: string;
  industry?: string;
  country?: string;
  currency?: string;
  timezone?: string;
  is_active?: boolean;
};

export type WorkspaceAccessSnapshot = {
  organization_id: number;
  organization_name?: string;
  role?: string;
  branch_scope?: string;
  modules: string[];
  permissions?: string[];
  subscription_status?: string;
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

export type WebsiteReviewCategoryKey =
  | "onecore_websites"
  | "website_design_development"
  | "erp_implementations"
  | "school_management"
  | "university_management"
  | "corporate_software"
  | "ict_consultancy_support";

export const WEBSITE_REVIEW_CATEGORIES: { key: WebsiteReviewCategoryKey; label: string }[] = [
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

export type AdminWebsiteReview = PublicWebsiteReview & {
  verification_basis?: string;
  status: string;
  organization_id: number;
  report_count: number;
  total_report_count: number;
  last_report_reason?: string | null;
  reports?: Array<{
    id: number;
    reason: string;
    details: string;
    status: string;
    created_at: string;
  }>;
  approval_history: Array<{
    decision: string;
    actor_role: string;
    reason: string;
    previous_status?: string | null;
    new_status?: string | null;
    decided_at: string;
  }>;
  created_at: string;
  updated_at: string;
};

export function getApiBaseUrl(): string {
  const raw = (import.meta.env.VITE_ONECORE_API_URL as string | undefined) ?? "";
  return raw.trim().replace(/\/+$/, "");
}

export function isApiConfigured(): boolean {
  return Boolean(getApiBaseUrl());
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
  return "Unexpected network or service error.";
}

type SessionState = {
  token: string | null;
  ready: boolean;
};

const apiConfiguredAtLoad = isApiConfigured();
let sessionState: SessionState = {
  token: null,
  ready: !apiConfiguredAtLoad || typeof window === "undefined",
};
let activeOrganizationId: string | null = null;
let csrfToken: string | null = null;
let sessionInitPromise: Promise<void> | null = null;
const listeners = new Set<() => void>();

function notifySessionListeners() {
  for (const listener of listeners) {
    listener();
  }
}

export function setAuthToken(token: string | null) {
  sessionState = { token, ready: true };
  notifySessionListeners();
}

export function getAuthToken(): string | null {
  return sessionState.token;
}

export function getActiveOrganizationId(): string | null {
  return activeOrganizationId;
}

export function setActiveOrganizationId(organizationId: string | null) {
  activeOrganizationId = organizationId;
}

export async function initAuthSession(): Promise<void> {
  if (!isApiConfigured() || typeof window === "undefined") {
    if (!sessionState.ready) {
      sessionState = { ...sessionState, ready: true };
      notifySessionListeners();
    }
    return;
  }
  if (sessionInitPromise) return sessionInitPromise;
  sessionInitPromise = (async () => {
    try {
      const csrfRes = await publicApiRequest<{ csrf_token?: string; has_refresh_cookie?: boolean }>(
        "/auth/session/csrf",
      );
      if (csrfRes.csrf_token) {
        csrfToken = csrfRes.csrf_token;
      }
      if (csrfRes.has_refresh_cookie && csrfToken && !sessionState.token) {
        const refreshed = await publicApiRequest<{ access_token?: string; csrf_token?: string }>(
          "/auth/refresh",
          {
            method: "POST",
            headers: { "X-OneCore-CSRF": csrfToken },
          },
        );
        if (refreshed.csrf_token) csrfToken = refreshed.csrf_token;
        if (refreshed.access_token) {
          sessionState = { token: refreshed.access_token, ready: true };
          notifySessionListeners();
          return;
        }
      }
    } catch {
      /* Continue cleanly as unauthenticated when no valid refresh cookie exists */
    }
    sessionState = { ...sessionState, ready: true };
    notifySessionListeners();
  })();
  return sessionInitPromise;
}

if (apiConfiguredAtLoad && typeof window !== "undefined") {
  void initAuthSession();
}

export function useAuthSession() {
  const snapshot = useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => sessionState,
    () => sessionState,
  );
  return {
    token: snapshot.token,
    ready: snapshot.ready,
    isAuthenticated: Boolean(snapshot.token),
  };
}

function buildApiUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) {
    throw new ApiNotConfiguredError();
  }
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (normalizedPath.startsWith("/api/v1/") || normalizedPath === "/api/v1") {
    return `${base}${normalizedPath}`;
  }
  return `${base}/api/v1${normalizedPath}`;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let detail: unknown;
  let message = `Request failed (${response.status})`;
  const contentType = response.headers.get("content-type") ?? "";
  try {
    if (contentType.includes("application/json")) {
      const data = (await response.json()) as Record<string, unknown>;
      detail = data;
      if (typeof data.detail === "string") {
        message = data.detail;
      } else if (Array.isArray(data.detail) && data.detail.length > 0) {
        const first = data.detail[0] as { msg?: string } | undefined;
        if (first?.msg) message = first.msg;
      } else if (typeof data.message === "string") {
        message = data.message;
      }
    } else {
      const text = await response.text();
      if (text.trim()) message = text.trim();
    }
  } catch {
    /* keep HTTP status fallback */
  }
  return new ApiError(message, response.status, detail);
}

type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
};

async function executeRequest<T>(
  path: string,
  options: RequestOptions = {},
  authenticated = true,
): Promise<T> {
  const url = buildApiUrl(path);
  const headers = new Headers(options.headers);
  if (authenticated && sessionState.token) {
    headers.set("Authorization", `Bearer ${sessionState.token}`);
  }
  if (authenticated && activeOrganizationId) {
    headers.set("X-Organization-Id", activeOrganizationId);
  }

  let body: BodyInit | undefined;
  if (options.body !== undefined && options.body !== null) {
    if (
      typeof options.body === "string" ||
      options.body instanceof FormData ||
      options.body instanceof URLSearchParams ||
      options.body instanceof Blob
    ) {
      body = options.body;
    } else {
      if (!headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
      }
      body = JSON.stringify(options.body);
    }
  }

  const response = await fetch(url, {
    ...options,
    headers,
    body,
    credentials: "include",
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as T;
}

export function publicApiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return executeRequest<T>(path, options, false);
}

export function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return executeRequest<T>(path, options, true);
}

export async function apiUpload<T>(path: string, file: File): Promise<T> {
  const url = buildApiUrl(path);
  const formData = new FormData();
  formData.append("file", file);
  const headers = new Headers();
  if (sessionState.token) {
    headers.set("Authorization", `Bearer ${sessionState.token}`);
  }
  if (activeOrganizationId) {
    headers.set("X-Organization-Id", activeOrganizationId);
  }
  const response = await fetch(url, {
    method: "POST",
    headers,
    body: formData,
    credentials: "include",
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as T;
}

export async function apiDownloadAsset(path: string): Promise<Blob> {
  const url = buildApiUrl(path);
  const headers = new Headers();
  if (sessionState.token) {
    headers.set("Authorization", `Bearer ${sessionState.token}`);
  }
  if (activeOrganizationId) {
    headers.set("X-Organization-Id", activeOrganizationId);
  }
  const response = await fetch(url, {
    method: "GET",
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return response.blob();
}

export type LoginResponse = {
  access_token?: string;
  token_type?: string;
  csrf_token?: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  challenge_token?: string;
  methods?: string[];
};

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationMembership[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccessSnapshot>("/workspace/access"),
  login: async (email: string, password: string, scope = "customer"): Promise<LoginResponse> => {
    const form = new URLSearchParams();
    form.set("username", email.trim().toLowerCase());
    form.set("password", password);
    form.set("scope", scope);
    const result = await publicApiRequest<LoginResponse>("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form,
    });
    if (result.csrf_token) csrfToken = result.csrf_token;
    if (result.access_token && !result.mfa_required && !result.mfa_enrollment_required) {
      setAuthToken(result.access_token);
    }
    return result;
  },
  mfaChallenge: async (challengeToken: string, code: string): Promise<LoginResponse> => {
    const result = await publicApiRequest<LoginResponse>("/auth/mfa/challenge", {
      method: "POST",
      body: { challenge_token: challengeToken, code: code.trim() },
    });
    if (result.csrf_token) csrfToken = result.csrf_token;
    if (result.access_token) {
      setAuthToken(result.access_token);
    }
    return result;
  },
  logout: async () => {
    try {
      if (isApiConfigured() && (sessionState.token || csrfToken)) {
        await apiRequest("/auth/logout", {
          method: "POST",
          headers: csrfToken ? { "X-OneCore-CSRF": csrfToken } : undefined,
        });
      }
    } catch {
      /* clear local in-memory state even if server logout fails */
    } finally {
      csrfToken = null;
      setAuthToken(null);
      setActiveOrganizationId(null);
    }
  },
  catalogProducts: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
};

export const reviewsApi = {
  listPublic: (params: { category?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params.category && params.category !== "all") qs.set("category", params.category);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const query = qs.toString();
    return publicApiRequest<{ items: PublicWebsiteReview[]; total: number; has_more: boolean }>(
      `/public-site/reviews${query ? `?${query}` : ""}`,
    );
  },
  submit: (payload: {
    organization_id?: number;
    organization_name?: string;
    reviewer_display_name: string;
    service_category: WebsiteReviewCategoryKey;
    rating: number;
    feedback: string;
  }) =>
    apiRequest<{ id: number; status: string; verified: boolean; message?: string }>(
      "/public-site/reviews",
      {
        method: "POST",
        body: payload,
      },
    ),
  report: (reviewId: number, reason: string, details: string) =>
    publicApiRequest<{ reported: boolean; review_id: number; report_id: number }>(
      `/public-site/reviews/${reviewId}/report`,
      {
        method: "POST",
        body: { reason, details },
      },
    ),
  adminList: (params: {
    status?: string;
    category?: string;
    organization_id?: number;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.category && params.category !== "all") qs.set("category", params.category);
    if (params.organization_id !== undefined) {
      qs.set("organization_id", String(params.organization_id));
    }
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const query = qs.toString();
    return apiRequest<AdminWebsiteReview[]>(
      `/admin/public-site/reviews${query ? `?${query}` : ""}`,
    );
  },
  adminModerate: (
    reviewId: number,
    action: "approve" | "reject" | "archive" | "remove" | "restore" | "dismiss_reports",
    reason: string,
  ) =>
    apiRequest(`/admin/public-site/reviews/${reviewId}/moderate`, {
      method: "POST",
      body: { action, reason },
    }),
  adminEdit: (
    reviewId: number,
    payload: {
      reviewer_name?: string;
      organization_name?: string;
      service_category?: WebsiteReviewCategoryKey;
      rating?: number;
      feedback?: string;
      reason: string;
    },
  ) =>
    apiRequest(`/admin/public-site/reviews/${reviewId}`, {
      method: "PATCH",
      body: payload,
    }),
};
