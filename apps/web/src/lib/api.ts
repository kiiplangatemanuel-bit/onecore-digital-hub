import { useSyncExternalStore } from "react";

export class ApiNotConfiguredError extends Error {
  constructor(
    message = "The OneCore API is not connected. Configure VITE_ONECORE_API_URL to enable live data.",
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
  return typeof raw === "string" ? raw.trim().replace(/\/+$/, "") : "";
}

export function isApiConfigured(): boolean {
  return getApiBaseUrl().length > 0;
}

export function describeApiError(error: unknown): string {
  if (error instanceof ApiNotConfiguredError) {
    return error.message;
  }
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return "The request could not be completed.";
}

type AuthState = {
  token: string | null;
  ready: boolean;
  isAuthenticated: boolean;
};

let authToken: string | null = null;
const authReady = true;
let activeOrganizationId: string | null = null;
const listeners = new Set<() => void>();

let cachedSnapshot: AuthState = {
  token: authToken,
  ready: authReady,
  isAuthenticated: false,
};

function notifyListeners() {
  cachedSnapshot = {
    token: authToken,
    ready: authReady,
    isAuthenticated: Boolean(authToken),
  };
  for (const listener of listeners) {
    listener();
  }
}

function subscribeAuth(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getAuthSnapshot(): AuthState {
  return cachedSnapshot;
}

export function useAuthSession(): AuthState {
  return useSyncExternalStore(subscribeAuth, getAuthSnapshot, getAuthSnapshot);
}

export function setAuthToken(token: string | null) {
  authToken = token;
  notifyListeners();
}

export function getActiveOrganizationId(): string | null {
  return activeOrganizationId;
}

export function setActiveOrganizationId(id: string | null) {
  activeOrganizationId = id;
}

export type RequestOptions = {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
};

async function parseErrorMessage(
  response: Response,
): Promise<{ message: string; detail?: unknown }> {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      const payload = (await response.json()) as { detail?: unknown; message?: string };
      if (typeof payload.detail === "string") {
        return { message: payload.detail, detail: payload.detail };
      }
      if (Array.isArray(payload.detail) && payload.detail.length > 0) {
        const first = payload.detail[0] as { msg?: string };
        return {
          message: first?.msg || `Request failed (${response.status})`,
          detail: payload.detail,
        };
      }
      if (typeof payload.message === "string") {
        return { message: payload.message, detail: payload };
      }
    } catch {
      /* fall through */
    }
  }
  const text = await response.text().catch(() => "");
  return { message: text || `Request failed (${response.status})` };
}

function buildApiUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) {
    throw new ApiNotConfiguredError();
  }
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  const normalizedPath = path.startsWith("/api/v1")
    ? path
    : `/api/v1${path.startsWith("/") ? path : `/${path}`}`;
  return `${base}${normalizedPath}`;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = buildApiUrl(path);
  const headers: Record<string, string> = {
    ...(options.headers ?? {}),
  };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }
  if (activeOrganizationId) {
    headers["X-Organization-Id"] = activeOrganizationId;
  }
  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    if (options.body instanceof FormData || typeof options.body === "string") {
      body = options.body;
    } else {
      headers["Content-Type"] = headers["Content-Type"] ?? "application/json";
      body = JSON.stringify(options.body);
    }
  }
  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body,
    credentials: "include",
    signal: options.signal,
  });
  if (!response.ok) {
    const parsed = await parseErrorMessage(response);
    throw new ApiError(parsed.message, response.status, parsed.detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function publicApiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = buildApiUrl(path);
  const headers: Record<string, string> = {
    ...(options.headers ?? {}),
  };
  let body: BodyInit | undefined;
  if (options.body !== undefined) {
    if (options.body instanceof FormData || typeof options.body === "string") {
      body = options.body;
    } else {
      headers["Content-Type"] = headers["Content-Type"] ?? "application/json";
      body = JSON.stringify(options.body);
    }
  }
  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body,
    signal: options.signal,
  });
  if (!response.ok) {
    const parsed = await parseErrorMessage(response);
    throw new ApiError(parsed.message, response.status, parsed.detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function apiUpload<T>(path: string, file: File, fieldName = "file"): Promise<T> {
  const form = new FormData();
  form.append(fieldName, file);
  return apiRequest<T>(path, { method: "POST", body: form });
}

export async function apiDownloadAsset(path: string): Promise<Blob> {
  const url = buildApiUrl(path);
  const headers: Record<string, string> = {};
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }
  if (activeOrganizationId) {
    headers["X-Organization-Id"] = activeOrganizationId;
  }
  const response = await fetch(url, { headers, credentials: "include" });
  if (!response.ok) {
    const parsed = await parseErrorMessage(response);
    throw new ApiError(parsed.message, response.status, parsed.detail);
  }
  return await response.blob();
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
  modules: string[];
  permissions?: string[];
  role?: string;
  organization_id?: number;
  branch_id?: string | null;
  product_profile?: import("@/lib/product-centre").WorkspaceProductProfile | null;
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

export type LoginResult = {
  access_token: string;
  token_type: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  challenge_token?: string;
  csrf_token?: string;
};

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationSummary[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccess>("/workspace/access"),
  async login(email: string, password: string, audience: "customer" | "admin" = "customer") {
    const url = buildApiUrl("/auth/login");
    const params = new URLSearchParams();
    params.set("username", email.trim().toLowerCase());
    params.set("password", password);
    params.set("scope", audience);
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: params.toString(),
      credentials: "include",
    });
    if (!response.ok) {
      const parsed = await parseErrorMessage(response);
      throw new ApiError(parsed.message, response.status, parsed.detail);
    }
    const payload = (await response.json()) as LoginResult;
    if (payload.access_token && !payload.mfa_required && !payload.mfa_enrollment_required) {
      setAuthToken(payload.access_token);
    }
    return payload;
  },
  async logout() {
    try {
      if (isApiConfigured() && authToken) {
        await apiRequest("/auth/logout", { method: "POST" });
      }
    } catch {
      /* clear local session state regardless of network result */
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

export const WEBSITE_REVIEW_CATEGORIES: readonly {
  key: WebsiteReviewCategoryKey;
  label: string;
}[] = [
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
  verification_basis: string;
  status: "pending_approval" | "approved" | "rejected" | "archived" | "removed";
  organization_id: number;
  report_count: number;
  total_report_count: number;
  last_report_reason: string | null;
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

export const reviewsApi = {
  listPublic: (params: { category?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params.category && params.category !== "all") qs.set("category", params.category);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    return publicApiRequest<{ items: PublicWebsiteReview[]; total: number; has_more: boolean }>(
      `/public-site/reviews?${qs.toString()}`,
    );
  },
  submit: (payload: {
    organization_id?: number;
    organization_name: string;
    reviewer_display_name: string;
    service_category: WebsiteReviewCategoryKey;
    rating: number;
    feedback: string;
  }) =>
    apiRequest<{ id: number; status: string; verified: boolean; message?: string }>(
      "/public-site/reviews",
      { method: "POST", body: payload },
    ),
  report: (reviewId: number, reason: string, details: string) =>
    apiRequest<{ reported: boolean; review_id: number; report_id: number }>(
      `/public-site/reviews/${reviewId}/report`,
      { method: "POST", body: { reason, details } },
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
    if (params.organization_id !== undefined)
      qs.set("organization_id", String(params.organization_id));
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    return apiRequest<AdminWebsiteReview[]>(`/admin/public-site/reviews?${qs.toString()}`);
  },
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
    apiRequest<AdminWebsiteReview>(`/admin/public-site/reviews/${reviewId}`, {
      method: "PATCH",
      body: payload,
    }),
  adminModerate: (
    reviewId: number,
    action: "approve" | "reject" | "archive" | "remove" | "restore" | "dismiss_reports",
    reason: string,
  ) =>
    apiRequest<AdminWebsiteReview>(`/admin/public-site/reviews/${reviewId}/moderate`, {
      method: "POST",
      body: { action, reason },
    }),
};
