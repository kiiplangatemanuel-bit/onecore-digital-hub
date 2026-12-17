import { useSyncExternalStore } from "react";

export class ApiError extends Error {
  status: number;
  data?: unknown;

  constructor(message: string, status = 500, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export class ApiNotConfiguredError extends Error {
  constructor(message = "The OneCore API is not configured. Set VITE_ONECORE_API_URL.") {
    super(message);
    this.name = "ApiNotConfiguredError";
  }
}

export type CurrentUser = {
  id: number;
  email: string;
  full_name: string;
  platform_role: string;
  is_active?: boolean;
  mfa_enabled?: boolean;
};

export type LoginAudience = "customer" | "admin" | "developer";

export type LoginResponse = {
  access_token?: string;
  token_type?: string;
  csrf_token?: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  challenge_token?: string;
  expires_in?: number;
  methods?: string[];
  user?: CurrentUser;
};

export type LoginResult = LoginResponse;

export type MfaStatusResponse = {
  enabled: boolean;
  setup_pending: boolean;
  recovery_codes_remaining: number;
  session_management_available: boolean;
};

export type MfaEnrollResponse = {
  status: string;
  secret: string;
  otpauth_uri: string;
  expires_in: number;
};

export type UserSessionItem = {
  id: string;
  device_name: string;
  user_agent: string;
  auth_method: string;
  mfa_verified: boolean;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_reason: string | null;
  invalidated_by_auth_version: boolean;
  current: boolean;
};

export type UserSessionsResponse = {
  sessions: UserSessionItem[];
  current_session_id: string | null;
  legacy_session: boolean;
};

export type OrganizationSummary = {
  id: number;
  name: string;
  slug: string;
  role?: string;
  industry?: string;
  country?: string;
  currency?: string;
  is_active?: boolean;
};

export type OrganizationMembership = OrganizationSummary;

export type Organization = OrganizationSummary;

export type PublicPortalRecord = {
  id: number;
  portal?: string;
  record_type?: string;
  status: string;
  payload: {
    title?: string;
    slug?: string;
    summary?: string;
    description?: string;
    body?: string;
    location?: string;
    [key: string]: unknown;
  };
  created_at?: string;
  updated_at?: string;
};

export type PublicSupportTicket = {
  ticket_number: string;
  subject: string;
  category: string;
  status: string;
  priority: string;
  contact_name: string;
  contact_email: string;
  created_at: string;
  updated_at: string;
  messages: Array<{
    id?: number;
    author_name?: string;
    body: string;
    is_staff?: boolean;
    created_at?: string;
  }>;
};

export type PublicSupportRequestResult = {
  ticket_number: string;
  status: string;
  verification_required?: boolean;
  verification_delivery_status?: string;
  verification_expires_at?: string;
  access_token?: string;
};

export function resolveActiveOrganizationId(
  selected: string | null,
  memberships: Organization[],
): string | null {
  if (selected && memberships.some((item) => String(item.id) === selected)) return selected;
  return memberships.length ? String(memberships[0].id) : null;
}

export function resolveActiveBranchId(
  selected: string | null,
  branches: Array<{ id: string }>,
): string | null {
  return selected && branches.some((item) => item.id === selected) ? selected : null;
}

export type WorkspaceAccess = {
  organization_id?: number;
  role?: string;
  modules: string[];
  permissions?: string[];
};

export type WorkspaceAccessSnapshot = WorkspaceAccess;

export type PublicProduct = {
  slug: string;
  name: string;
  description: string;
  category: string;
  version: string;
  features: string[];
  url: string;
};

export type RegistrationPlanOption = {
  code: string;
  name: string;
  description?: string;
  monthly_amount?: string | number;
  annual_amount?: string | number;
  discount_percent?: number;
  currency?: string;
  module_keys?: string[];
  solution_categories?: string[];
};

export type RegistrationSolutionOption = {
  key: string;
  name: string;
  available: boolean;
  publication_readiness?: string;
  pricing_readiness?: string;
  pricing?: {
    monthly_amount?: string;
    annual_amount?: string;
    currency?: string;
  };
  settings?: {
    enabled?: boolean;
    starter_included?: boolean;
    enterprise_included?: boolean;
  };
};

export type RegistrationOptionsResponse = {
  products: Array<{
    product_key: string;
    name: string;
    description?: string;
    modules: Array<{
      module_key: string;
      name: string;
      monthly_amount: string;
      annual_amount: string;
      solution_category?: string | null;
    }>;
  }>;
  solutions: RegistrationSolutionOption[];
  plans: RegistrationPlanOption[];
  legacy_plans?: RegistrationPlanOption[];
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
  total_report_count?: number;
  last_report_reason?: string | null;
  reports?: Array<{
    id: number;
    reason: string;
    details: string;
    status?: string;
    created_at?: string;
  }>;
  approval_history: Array<{
    decision: string;
    actor_role: string;
    reason: string;
    previous_status?: string | null;
    new_status?: string | null;
    decided_at: string;
  }>;
  created_at?: string;
  updated_at?: string;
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

let sessionState: SessionState = {
  token: null,
  ready: true,
};
let activeOrganizationId: string | null = null;
let activeBranchId: string | null = null;
let csrfToken: string | null = null;
let sessionInitPromise: Promise<string | null> | null = null;
let refreshPromise: Promise<string | null> | null = null;
const listeners = new Set<() => void>();

let cachedSnapshot = {
  token: sessionState.token,
  ready: sessionState.ready,
  isAuthenticated: Boolean(sessionState.token),
};

function notifySessionListeners() {
  cachedSnapshot = {
    token: sessionState.token,
    ready: sessionState.ready,
    isAuthenticated: Boolean(sessionState.token),
  };
  for (const listener of listeners) {
    listener();
  }
}

export function setAuthToken(token: string | null) {
  sessionState = { token, ready: true };
  notifySessionListeners();
}

export function setAccessToken(token: string | null) {
  setAuthToken(token);
}

export function getAuthToken(): string | null {
  return sessionState.token;
}

export function getAccessToken(): string | null {
  return sessionState.token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

export function getActiveOrganizationId(): string | null {
  return activeOrganizationId;
}

export function setActiveOrganizationId(organizationId: string | null) {
  activeOrganizationId = organizationId;
}

export function getActiveBranchId(): string | null {
  return activeBranchId;
}

let mfaSetupToken: string | null = null;

export function setMfaSetupToken(value: string | null) {
  mfaSetupToken = value;
}

export function getMfaSetupToken() {
  return mfaSetupToken;
}

export function setActiveBranchId(branchId: string | null) {
  activeBranchId = branchId;
}

export function resetAuthSessionForTest(ready = true) {
  sessionState = { token: null, ready };
  activeOrganizationId = null;
  activeBranchId = null;
  csrfToken = null;
  sessionInitPromise = null;
  refreshPromise = null;
  mfaSetupToken = null;
  notifySessionListeners();
}

export function resetAuthClientState() {
  resetAuthSessionForTest(true);
}

export function useAuthSession() {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => cachedSnapshot,
    () => cachedSnapshot,
  );
}

function buildApiUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) {
    throw new ApiNotConfiguredError();
  }
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (normalizedPath.startsWith("/api/v1/") || normalizedPath === "/api/v1") {
    return `${base}${normalizedPath}`;
  }
  return `${base}/api/v1${normalizedPath}`;
}

function isAuthCredentialRoute(path: string): boolean {
  const normalized = path.replace(/^\/api\/v1/, "");
  return (
    normalized === "/auth/login" ||
    normalized === "/auth/refresh" ||
    normalized === "/auth/logout" ||
    normalized === "/auth/mfa/challenge" ||
    normalized === "/auth/session/csrf"
  );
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

async function ensureCsrfToken(): Promise<string | null> {
  if (csrfToken) return csrfToken;
  if (!isApiConfigured()) return null;
  const response = await fetch(buildApiUrl("/auth/session/csrf"), {
    method: "GET",
    headers: { Accept: "application/json" },
    credentials: "include",
  });
  if (!response.ok) return null;
  const payload = (await response.json()) as {
    csrf_token?: string;
    has_refresh_cookie?: boolean;
  };
  if (payload.csrf_token) {
    csrfToken = payload.csrf_token;
  }
  return csrfToken;
}

export async function refreshAuthSession(): Promise<string | null> {
  if (!isApiConfigured()) return null;
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const csrf = await ensureCsrfToken();
      if (!csrf) {
        sessionState = { token: null, ready: true };
        notifySessionListeners();
        return null;
      }
      const response = await fetch(buildApiUrl("/auth/refresh"), {
        method: "POST",
        headers: {
          Accept: "application/json",
          "X-OneCore-CSRF": csrf,
        },
        credentials: "include",
      });
      if (!response.ok) {
        sessionState = { token: null, ready: true };
        notifySessionListeners();
        return null;
      }
      const payload = (await response.json()) as {
        access_token?: string;
        csrf_token?: string;
      };
      if (payload.csrf_token) {
        csrfToken = payload.csrf_token;
      }
      if (payload.access_token) {
        sessionState = { token: payload.access_token, ready: true };
        notifySessionListeners();
        return payload.access_token;
      }
      sessionState = { token: null, ready: true };
      notifySessionListeners();
      return null;
    } catch {
      sessionState = { token: null, ready: true };
      notifySessionListeners();
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function restoreSession(): Promise<string | null> {
  if (!isApiConfigured() || typeof window === "undefined") {
    if (!sessionState.ready) {
      sessionState = { ...sessionState, ready: true };
      notifySessionListeners();
    }
    return sessionState.token;
  }
  if (sessionInitPromise) return sessionInitPromise;
  sessionState = { ...sessionState, ready: false };
  notifySessionListeners();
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
          return refreshed.access_token;
        }
      }
    } catch {
      /* Continue cleanly as unauthenticated when no valid refresh cookie exists */
    } finally {
      sessionInitPromise = null;
    }
    sessionState = { ...sessionState, ready: true };
    notifySessionListeners();
    return sessionState.token;
  })();
  return sessionInitPromise;
}

export async function initAuthSession(): Promise<void> {
  await restoreSession();
}

export async function bootstrapAuthSession(): Promise<void> {
  await restoreSession();
}

type RequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  _retried?: boolean;
};

function toHeaderRecord(input?: HeadersInit): Record<string, string> {
  const out: Record<string, string> = {};
  if (!input) return out;
  if (input instanceof Headers) {
    input.forEach((value, key) => {
      out[key] = value;
    });
    return out;
  }
  if (Array.isArray(input)) {
    for (const [key, value] of input) {
      out[key] = value;
    }
    return out;
  }
  for (const [key, value] of Object.entries(input)) {
    if (value !== undefined) {
      out[key] = String(value);
    }
  }
  return out;
}

function hasHeader(headers: Record<string, string>, name: string): boolean {
  const lower = name.toLowerCase();
  return Object.keys(headers).some((key) => key.toLowerCase() === lower);
}

async function executeRequest<T>(
  path: string,
  options: RequestOptions = {},
  authenticated = true,
): Promise<T> {
  const url = buildApiUrl(path);
  const headers = toHeaderRecord(options.headers);
  if (!hasHeader(headers, "Accept")) {
    headers["Accept"] = "application/json";
  }
  if (authenticated && sessionState.token) {
    headers["Authorization"] = `Bearer ${sessionState.token}`;
  }
  if (authenticated && activeOrganizationId) {
    headers["X-Organization-Id"] = activeOrganizationId;
  }
  if (authenticated && activeBranchId) {
    headers["X-Branch-Id"] = activeBranchId;
  }

  let body: BodyInit | undefined;
  if (options.body !== undefined && options.body !== null) {
    if (options.body instanceof FormData) {
      body = options.body;
    } else if (options.body instanceof URLSearchParams) {
      if (!hasHeader(headers, "Content-Type")) {
        headers["Content-Type"] = "application/x-www-form-urlencoded;charset=UTF-8";
      }
      body = options.body.toString();
    } else if (typeof options.body === "string") {
      if (!hasHeader(headers, "Content-Type")) {
        headers["Content-Type"] = "application/json";
      }
      body = options.body;
    } else {
      if (!hasHeader(headers, "Content-Type")) {
        headers["Content-Type"] = "application/json";
      }
      body = JSON.stringify(options.body);
    }
  }

  const response = await fetch(url, {
    ...options,
    headers,
    body,
    credentials: options.credentials ?? "include",
  });

  if (
    authenticated &&
    response.status === 401 &&
    !options._retried &&
    !isAuthCredentialRoute(path)
  ) {
    const refreshed = await refreshAuthSession();
    if (refreshed) {
      return executeRequest<T>(path, { ...options, _retried: true }, true);
    }
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType || contentType.includes("application/json")) {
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

async function publicTicketRequest<T>(
  path: string,
  token: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Support-Access-Token": token,
  };
  const request: RequestInit = {
    method: options.method ?? "GET",
    headers,
    cache: "no-store",
    credentials: "omit",
  };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(options.body);
  }
  const response = await fetch(buildApiUrl(path), request);
  if (!response.ok) throw await parseErrorResponse(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function apiUpload<T>(
  path: string,
  payload: FormData | File,
  method: "POST" | "PUT" | "PATCH" = "POST",
): Promise<T> {
  const formData = payload instanceof FormData ? payload : new FormData();
  if (!(payload instanceof FormData)) {
    formData.append("file", payload);
  }
  return apiRequest<T>(path, { method, body: formData });
}

async function authenticatedDownload(path: string, accept: string, expectedType: "application/pdf" | "text/csv"): Promise<Blob> {
  const headers: Record<string, string> = { Accept: accept };
  if (sessionState.token) headers.Authorization = `Bearer ${sessionState.token}`;
  if (activeOrganizationId) headers["X-Organization-ID"] = activeOrganizationId;
  if (activeBranchId) headers["X-Branch-ID"] = activeBranchId;
  const response = await fetch(buildApiUrl(path), {
    headers,
    cache: "no-store",
    credentials: "include",
  });
  if (!response.ok) throw await parseErrorResponse(response);
  const contentType = (response.headers.get("content-type") ?? "").toLowerCase();
  const valid = expectedType === "application/pdf"
    ? contentType.includes("application/pdf")
    : contentType.includes("text/csv") || contentType.includes("application/csv") || contentType.includes("application/octet-stream");
  if (!valid) throw new ApiError("The server returned an unexpected document type.", 502);
  return response.blob();
}

export function apiDownload(path: string): Promise<Blob> {
  return authenticatedDownload(path, "application/pdf", "application/pdf");
}

export function apiDownloadCsv(path: string): Promise<Blob> {
  return authenticatedDownload(path, "text/csv", "text/csv");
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

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationMembership[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccessSnapshot>("/workspace/access"),
  login: async (
    email: string,
    password: string,
    scopeOrOptions: LoginAudience | { audience?: LoginAudience } = "customer",
  ): Promise<LoginResponse> => {
    const scope =
      typeof scopeOrOptions === "string"
        ? scopeOrOptions
        : (scopeOrOptions?.audience ?? "customer");
    const form = new URLSearchParams();
    form.set("username", email.trim().toLowerCase());
    form.set("password", password);
    form.set("scope", scope);
    const result = await publicApiRequest<LoginResponse>("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
      body: form,
    });
    if (result.csrf_token) csrfToken = result.csrf_token;
    if (result.access_token && !result.mfa_required) {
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
  verifyMfaChallenge: async (challengeToken: string, code: string): Promise<LoginResponse> =>
    api.mfaChallenge(challengeToken, code),
  logout: async () => {
    try {
      if (isApiConfigured() && (sessionState.token || csrfToken)) {
        const headers: Record<string, string> = {};
        if (!sessionState.token) {
          const csrf = await ensureCsrfToken();
          if (csrf) headers["X-OneCore-CSRF"] = csrf;
        } else if (csrfToken) {
          headers["X-OneCore-CSRF"] = csrfToken;
        }
        await apiRequest("/auth/logout", {
          method: "POST",
          headers,
        });
      }
    } catch {
      /* clear local in-memory state even if server logout fails */
    } finally {
      csrfToken = null;
      setAuthToken(null);
      setActiveOrganizationId(null);
      setActiveBranchId(null);
    }
  },
  mfaStatus: () => apiRequest<MfaStatusResponse>("/auth/mfa/status"),
  mfaEnroll: (password: string) =>
    apiRequest<MfaEnrollResponse>("/auth/mfa/enroll", {
      method: "POST",
      body: { password },
    }),
  mfaConfirm: (code: string) =>
    apiRequest<{ status: string; recovery_codes: string[]; message: string }>("/auth/mfa/confirm", {
      method: "POST",
      body: { code },
    }),
  mfaRotateRecoveryCodes: (password: string, code: string) =>
    apiRequest<{ recovery_codes: string[]; message: string }>("/auth/mfa/recovery-codes/rotate", {
      method: "POST",
      body: { password, code },
    }),
  mfaDisable: (password: string, code: string) =>
    apiRequest<{ status: string; message: string }>("/auth/mfa/disable", {
      method: "POST",
      body: { password, code },
    }),
  listSessions: () => apiRequest<UserSessionsResponse>("/auth/sessions"),
  revokeOtherSessions: () =>
    apiRequest<{ status: string; revoked_count: number }>("/auth/sessions/revoke-others", {
      method: "POST",
    }),
  revokeSession: (sessionId: string) =>
    apiRequest<{ status: string; current_session: boolean }>(`/auth/sessions/${sessionId}`, {
      method: "DELETE",
    }),
  listPublicProducts: () => publicApiRequest<PublicProduct[]>("/catalog/products", { credentials: "omit" }),
  listPublicPortalContent: (portal: string, recordType: string, signal?: AbortSignal) =>
    publicApiRequest<PublicPortalRecord[]>(
      `/portals/${encodeURIComponent(portal)}/public/${encodeURIComponent(recordType)}`,
      { signal, credentials: "omit" },
    ),
  listPublicVacancies: () =>
    publicApiRequest<PublicPortalRecord[]>("/portals/careers/public/vacancy", { credentials: "omit" }),
  getPublicSupportTicket: (ticketNumber: string, token: string) =>
    publicTicketRequest<PublicSupportTicket>(
      `/support/public/tickets/${encodeURIComponent(ticketNumber)}`,
      token,
    ),
  readPublicSupportTicket: (ticketNumber: string, token: string) =>
    api.getPublicSupportTicket(ticketNumber, token),
  replyPublicSupportTicket: (ticketNumber: string, token: string, body: string) =>
    publicTicketRequest<PublicSupportTicket>(
      `/support/public/tickets/${encodeURIComponent(ticketNumber)}/messages`,
      token,
      { method: "POST", body: { body } },
    ),
  createSupportRequest: (body: {
    name: string;
    email: string;
    phone?: string;
    topic: string;
    message: string;
    module_key?: string | null;
  }) => {
    const topic = body.topic.toLowerCase();
    const category = topic.includes("bill") || topic.includes("pricing") ? "billing"
      : topic.includes("technical") ? "technical"
      : topic.includes("security") ? "security"
      : topic.includes("integration") ? "integration"
      : topic.includes("account") ? "account" : "general";
    return publicApiRequest<PublicSupportRequestResult>("/support/public/tickets", {
      method: "POST",
      body: {
        subject: body.topic.trim(),
        category,
        message: body.message.trim(),
        contact_name: body.name.trim(),
        contact_email: body.email.trim().toLowerCase(),
        contact_phone: body.phone?.trim() ?? "",
        module_key: body.module_key ?? null,
      },
      credentials: "omit",
    });
  },
  catalogProducts: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
  registrationOptions: (solutionCategories?: string[]) => {
    const qs = new URLSearchParams();
    if (solutionCategories && solutionCategories.length > 0) {
      qs.set("solution_categories", solutionCategories.join(","));
    }
    const query = qs.toString();
    return publicApiRequest<RegistrationOptionsResponse>(
      `/catalog/registration-options${query ? `?${query}` : ""}`,
    );
  },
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
  report: (reviewId: number, reason: string, details: string) => {
    const path = `/public-site/reviews/${reviewId}/report`;
    const body = { reason, details };
    return sessionState.token
      ? apiRequest<{ reported: boolean; review_id: number; report_id: number }>(path, {
          method: "POST",
          body,
        })
      : publicApiRequest<{ reported: boolean; review_id: number; report_id: number }>(path, {
          method: "POST",
          body,
        });
  },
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
