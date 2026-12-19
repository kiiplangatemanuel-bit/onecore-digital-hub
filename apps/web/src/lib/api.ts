import { useSyncExternalStore } from "react";

export class ApiError extends Error {
  status: number;
  data?: unknown;
  details?: unknown;

  constructor(message: string, status = 500, data?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
    this.details = data;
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
  password_change_required?: boolean;
  organization_id?: number;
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

export type Organization = OrganizationSummary & {
  role?: string;
  industry?: string;
  currency?: string;
  country?: string;
  timezone?: string;
  is_active?: boolean;
};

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
export type AuthResponse = LoginResponse & { [key: string]: unknown };
export type PortalRecord = PublicPortalRecord;
export type WorkspaceDashboard = {
  organization_id: number;
  role: string;
  active_branch_id: string | null;
  subscription_status: string;
  modules: string[];
  kpis: Array<{ key: string; module: string; label: string; value: number }>;
  pending_task_count: number;
  overdue_task_count: number;
  tasks: Array<{ id: number; title: string; module_key: string | null; due_at: string | null; branch_id: string | null; overdue: boolean }>;
  alerts: Array<{ key: string; severity: string; title: string; message: string; created_at: string | null; task_id?: number }>;
  generated_at: string;
};
export type PlatformStatus = {
  overall: "operational" | "degraded" | "outage" | "maintenance";
  updatedAt: string;
  components: Array<{ name: string; status: PlatformStatus["overall"] }>;
};
type Health = { status: string; service?: string };
export type WorkspaceModuleCatalog = {
  groups: Array<{
    key: string;
    name: string;
    description: string;
    order: number;
    modules: Array<{
      key: string; name: string; group: string; description: string; order: number;
      dependencies: string[]; platform_status: string; entitled: boolean;
      organization_enabled: boolean; user_can_read: boolean; available: boolean;
    }>;
  }>;
  solutions: Array<{
    key: string; name: string; available_capabilities: number;
    capabilities: Array<{
      key: string; name: string; description: string; workspace_path: string;
      api_operations: Array<{ path: string; methods: string[] }>;
      entitled: boolean; organization_enabled: boolean; user_can_read: boolean; available: boolean;
    }>;
  }>;
  access_model: {
    entitlement: string;
    organization_activation: string;
    user_permission: string;
    module_activation_grants_user_access: boolean;
  };
};

export function resolveActiveOrganizationId(
  selected: string | null,
  memberships: Array<{ id: number }>,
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
  platform_role?: string;
  subscription?: { status: string; plan_code: string | null; ends_at: string | null };
  modules: string[];
  module_count?: number;
  branch_scope?: string | string[];
  branches?: Array<{ id: string; code: string; name: string }>;
  actions?: string[];
  permissions?: string[];
  branch_id?: string | null;
  active_branch_id?: string | null;
  product_profile?: import("@/lib/product-centre").WorkspaceProductProfile | null;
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
  category_names?: string[];
};

export type RegistrationSolutionOption = {
  key: string;
  name: string;
  available: boolean;
  modules?: string[];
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

// Access tokens are memory-only. Remove tokens written by older client builds
// before exposing auth state so an upgrade cannot silently reuse a persisted JWT.
function purgeLegacyAccessTokenStorage() {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem("onecore-access-token");
    window.localStorage.removeItem("onecore_access_token");
  } catch {
    // Storage can be unavailable in privacy-restricted browser contexts.
  }
  try {
    window.sessionStorage.removeItem("onecore-access-token");
    window.sessionStorage.removeItem("onecore_access_token");
  } catch {
    // Storage can be unavailable in privacy-restricted browser contexts.
  }
}

export function setAuthToken(token: string | null) {
  purgeLegacyAccessTokenStorage();
  if (token) setMfaSetupToken(null);
  sessionState = { token, ready: true };
  notifySessionListeners();
}

export function setAccessToken(token: string | null) {
  setAuthToken(token);
}

export function getAuthToken(): string | null {
  purgeLegacyAccessTokenStorage();
  return sessionState.token;
}

export function getAccessToken(): string | null {
  purgeLegacyAccessTokenStorage();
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
  if (activeOrganizationId !== organizationId) activeBranchId = null;
  activeOrganizationId = organizationId;
}

export function getActiveBranchId(): string | null {
  return activeBranchId;
}

const MFA_SETUP_TOKEN_STORAGE_KEY = "onecore_mfa_setup_token";

function isUsableMfaSetupToken(token: string | null): token is string {
  if (!token) return false;
  try {
    const payloadPart = token.split(".")[1];
    if (!payloadPart) return false;
    const normalized = payloadPart.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
    const claims = JSON.parse(atob(padded)) as {
      typ?: unknown;
      mfa_setup_only?: unknown;
      exp?: unknown;
    };
    return claims.typ === "mfa_setup"
      && claims.mfa_setup_only === true
      && typeof claims.exp === "number"
      && claims.exp * 1000 > Date.now();
  } catch {
    return false;
  }
}

function readMfaSetupTokenFromSession(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const stored = window.sessionStorage.getItem(MFA_SETUP_TOKEN_STORAGE_KEY);
    if (isUsableMfaSetupToken(stored)) return stored;
    if (stored) window.sessionStorage.removeItem(MFA_SETUP_TOKEN_STORAGE_KEY);
  } catch {
    // Continue with the in-memory setup token when browser storage is unavailable.
  }
  return null;
}

// Unlike a normal access token, this narrowly-scoped, <=10-minute credential
// may survive a same-tab reload so the first-login MFA enrollment can finish.
// It is never written to localStorage and is only attached to MFA setup routes.
let mfaSetupToken: string | null = readMfaSetupTokenFromSession();

export function setMfaSetupToken(value: string | null) {
  mfaSetupToken = isUsableMfaSetupToken(value) ? value : null;
  if (typeof window === "undefined") return;
  try {
    if (mfaSetupToken) {
      window.sessionStorage.setItem(MFA_SETUP_TOKEN_STORAGE_KEY, mfaSetupToken);
    } else {
      window.sessionStorage.removeItem(MFA_SETUP_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Keep the restricted token in memory if session storage is unavailable.
  }
}

export function getMfaSetupToken() {
  if (!isUsableMfaSetupToken(mfaSetupToken)) {
    mfaSetupToken = readMfaSetupTokenFromSession();
  }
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
  setMfaSetupToken(null);
  notifySessionListeners();
}

export function resetAuthClientState() {
  resetAuthSessionForTest(true);
}

export function resetClientSessionStateForTest(ready = true) {
  resetAuthSessionForTest(ready);
}

export function subscribeAuthChange(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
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
    normalized === "/auth/mfa/status" ||
    normalized === "/auth/mfa/enroll" ||
    normalized === "/auth/mfa/confirm" ||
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
  const normalizedPath = path.replace(/^\/api\/v1/, "").replace(/\/$/, "");
  const isMfaSetupEndpoint = [
    "/auth/mfa/status",
    "/auth/mfa/enroll",
    "/auth/mfa/confirm",
  ].includes(normalizedPath);
  const setupToken = authenticated && isMfaSetupEndpoint ? getMfaSetupToken() : null;
  if (setupToken) {
    // Prefer the restricted credential on enrollment routes, including when a
    // stale normal token is present. Never attach it to ordinary API requests.
    headers["Authorization"] = `Bearer ${setupToken}`;
  } else if (authenticated && sessionState.token) {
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
    method: options.method ?? "GET",
    headers,
    body,
    credentials: options.credentials ?? "include",
    cache: options.cache ?? "no-store",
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
  // Public resources must not receive refresh cookies or ambient user identity.
  // Auth bootstrap endpoints are the exception: they deliberately use the
  // HttpOnly refresh cookie and CSRF token to establish or rotate a session.
  const credentials = options.credentials ?? (isAuthCredentialRoute(path) ? "include" : "omit");
  return executeRequest<T>(path, { ...options, credentials }, false);
}

export function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return executeRequest<T>(path, options, true);
}
async function publicJsonRequest<T>(path: string, body: unknown): Promise<T> {
  return publicApiRequest<T>(path, { method: "POST", body, credentials: "omit" });
}

async function rootRequest<T>(path: string, signal?: AbortSignal): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const response = await fetch(`${base}${path}`, {
    headers: { Accept: "application/json" },
    signal,
    cache: "no-store",
    credentials: "omit",
  });
  if (!response.ok) throw await parseErrorResponse(response);
  return (await response.json()) as T;
}

function slugify(value: string): string {
  const slug = value.toLowerCase().normalize("NFKD").replace(/[\\u0300-\\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 118);
  return slug.length >= 3 ? slug : `org-${slug || "onecore"}`;
}

function persistAuth(result: AuthResponse): AuthResponse {
  if (result.access_token) setAuthToken(result.access_token);
  return result;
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
  fieldsOrMethod: Record<string, string | number | boolean | null | undefined> | "POST" | "PUT" | "PATCH" = "POST",
  overrideMethod: "POST" | "PUT" | "PATCH" = "POST",
): Promise<T> {
  const formData = payload instanceof FormData ? payload : new FormData();
  if (!(payload instanceof FormData)) formData.append("file", payload);
  const method = typeof fieldsOrMethod === "string" ? fieldsOrMethod : overrideMethod;
  if (typeof fieldsOrMethod !== "string") {
    for (const [key, value] of Object.entries(fieldsOrMethod)) {
      if (value !== null && value !== undefined) formData.append(key, String(value));
    }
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

async function waitForApiReadiness(onStatus?: (message: string) => void): Promise<void> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();

  // Render Free instances can take well over six seconds to resume after idle.
  // Warm the process first, then require the full database/RLS readiness check.
  // Never send credentials until both checks succeed.
  const maxAttempts = 24;
  const requestTimeoutMs = 8_000;
  const deadline = Date.now() + 120_000;
  let apiResponded = false;
  let readinessBlocked = false;
  onStatus?.("Connecting to OneCore API. This can take up to two minutes after inactivity…");

  const probe = async (path: "/health" | "/ready"): Promise<Response | null> => {
    const controller = new AbortController();
    const timeout = setTimeout(
      () => controller.abort(),
      Math.min(requestTimeoutMs, Math.max(1_000, deadline - Date.now())),
    );
    try {
      return await fetch(`${base}${path}`, {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: controller.signal,
      });
    } catch {
      return null;
    } finally {
      clearTimeout(timeout);
    }
  };

  for (let attempt = 0; attempt < maxAttempts && Date.now() < deadline; attempt += 1) {
    const health = await probe("/health");
    if (health?.ok) {
      apiResponded = true;
      onStatus?.("OneCore API is online. Checking database and security readiness…");
      const ready = await probe("/ready");
      if (!ready || !ready.ok) readinessBlocked = true;
      if (ready?.ok) {
        try {
          const readiness = await ready.json() as { status?: string };
          if (readiness.status === "ready") {
            onStatus?.("OneCore API is ready.");
            return;
          }
          readinessBlocked = true;
        } catch {
          readinessBlocked = true;
        }
      } else if (ready && ready.status !== 404) {
        readinessBlocked = true;
      }
    }

    if (attempt < maxAttempts - 1) {
      onStatus?.(
        apiResponded
          ? "OneCore API is online but its services are still becoming ready…"
          : "Waking up OneCore API…",
      );
      await new Promise((resolve) => setTimeout(resolve, Math.min(5_000, Math.max(0, deadline - Date.now()))));
    }
  }

  if (apiResponded && readinessBlocked) {
    throw new ApiError(
      "OneCore API is running, but database or security readiness is failing. Please contact the platform administrator; sign-in has not been attempted.",
      503,
    );
  }
  throw new ApiError(
    "OneCore API did not respond after two minutes. The hosting service may be starting or unavailable. Please try again shortly.",
    503,
  );
}

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationMembership[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccessSnapshot>("/workspace/access"),
  login: async (
    emailOrPayload: string | {
      email: string;
      password: string;
      audience?: LoginAudience;
      scope?: LoginAudience;
      onStatus?: (message: string) => void;
    },
    passwordArg?: string,
    scopeOrOptions: LoginAudience | { audience?: LoginAudience } = "customer",
  ): Promise<LoginResponse> => {
    const email = typeof emailOrPayload === "string" ? emailOrPayload : emailOrPayload.email;
    const password = typeof emailOrPayload === "string" ? (passwordArg ?? "") : emailOrPayload.password;
    const requestedScope = typeof emailOrPayload === "string"
      ? scopeOrOptions
      : (emailOrPayload.audience ?? emailOrPayload.scope ?? "customer");
    const scope =
      typeof requestedScope === "string"
        ? requestedScope
        : (requestedScope?.audience ?? "customer");
    const onStatus = typeof emailOrPayload === "string" ? undefined : emailOrPayload.onStatus;
    setAuthToken(null);
    setActiveOrganizationId(null);
    setActiveBranchId(null);
    csrfToken = null;
    setMfaSetupToken(null);
    await waitForApiReadiness(onStatus);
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
    if (result.organization_id !== undefined) {
      setActiveOrganizationId(String(result.organization_id));
    }
    if (result.mfa_enrollment_required && result.access_token) {
      // Privileged users receive a restricted token before MFA enrollment.
      // Keep it separate from the normal session token and use it only on
      // /auth/mfa/{status,enroll,confirm}.
      setMfaSetupToken(result.access_token);
    } else if (result.access_token && !result.mfa_required) {
      setMfaSetupToken(null);
      setAuthToken(result.access_token);
    }
    return result;
  },
  changeStudentTemporaryPassword: async (payload: {
    institution_slug: string;
    student_number: string;
    temporary_password: string;
    new_password: string;
  }): Promise<{ status: string }> =>
    publicApiRequest("/auth/student/password-change", {
      method: "POST",
      body: payload,
      credentials: "omit",
    }),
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
      setMfaSetupToken(null);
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
  websiteHostContext: () =>
    apiRequest<{
      custom_domain: boolean;
      organization_id?: number;
      organization_name?: string;
      brand?: { name: string; logo_url: string; primary_color: string; accent_color: string };
    }>("/website/host-context"),
  workspaceDashboard: () => apiRequest<WorkspaceDashboard>("/workspace/dashboard"),
  myPortalRecords: (
    portal: "careers" | "partners",
    recordType: "applicant_profile" | "application" | "partner_profile",
  ) => apiRequest<PortalRecord[]>(`/portals/${portal}/records?record_type=${recordType}`),
  myPartnerApplications: () =>
    apiRequest<{ application: PortalRecord }>("/portals/partners/workspace").then((result) => [
      result.application,
    ]),
  partnerWorkspace: () =>
    apiRequest<{
      application: PortalRecord;
      organization: { id: number; name: string; currency: string } | null;
      membership: { role: string; is_active: boolean } | null;
    }>("/portals/partners/workspace"),
  partnerRecords: (
    recordType: "referral" | "lead" | "commission" | "payout",
    organizationId: number,
  ) =>
    apiRequest<PortalRecord[]>(
      `/portals/partners/records?record_type=${encodeURIComponent(recordType)}&organization_id=${organizationId}`,
    ),
  partnerTeam: () =>
    apiRequest<
      Array<{ user_id: number; name: string; email: string; role: string; is_active: boolean }>
    >("/portals/partners/team"),
  acceptOrganizationInvitation: (token: string) =>
    apiRequest<{ organization_id: number; organization_name: string; role: string }>(
      "/invitations/accept",
      { method: "POST", body: { token } },
    ),
  partnerInvitations: () =>
    apiRequest<
      Array<{
        id: number;
        email: string;
        role: string;
        expires_at: string;
        accepted_at: string | null;
        revoked_at: string | null;
      }>
    >("/portals/partners/team/invitations"),
  createPartnerRecord: (
    recordType: "referral" | "lead" | "payout",
    organizationId: number,
    payload: Record<string, unknown>,
  ) =>
    apiRequest<PortalRecord>(`/portals/partners/records/${recordType}`, {
      method: "POST",
      body: { organization_id: organizationId, visibility: "organization", payload },
    }),
  createPartnerInvitation: (email: string, role: "partner_manager" | "partner_staff") =>
    apiRequest<{
      id: number;
      email: string;
      role: string;
      expires_at: string;
      invitation_token: string;
      acceptance_endpoint: string;
      delivery: string;
    }>("/portals/partners/team/invitations", { method: "POST", body: { email, role } }),
  revokePartnerInvitation: (invitationId: number) =>
    apiRequest<{ status: string; id: number }>(
      `/portals/partners/team/invitations/${invitationId}`,
      { method: "DELETE" },
    ),
  registerPartner: (body: {
    name: string;
    organization: string;
    email: string;
    password: string;
    partnerType: "referral" | "reseller" | "implementation" | "integration" | "technology";
    website?: string;
    overview: string;
  }) =>
    apiRequest<{ status: string; message: string }>("/auth/register-partner", {
      method: "POST",
      body: {
        full_name: body.name.trim(),
        organization_name: body.organization.trim(),
        email: body.email.trim().toLowerCase(),
        password: body.password,
        partner_type: body.partnerType,
        website: body.website?.trim() || null,
        overview: body.overview.trim(),
      },
    }),
  registerApplicant: (body: { name: string; email: string; password: string }) =>
    apiRequest<{ status: string; message: string }>("/auth/register-applicant", {
      method: "POST",
      body: {
        full_name: body.name.trim(),
        email: body.email.trim().toLowerCase(),
        password: body.password,
      },
    }),
  myCareerApplications: () =>
    apiRequest<Array<{ id: number; payload: Record<string, unknown>; status: string; created_at?: string }>>(
      "/portals/careers/records?record_type=application",
    ),
  applyForCareer: (body: { vacancy_id: number; cover_letter: string }) =>
    apiRequest<{ id: number; status: string }>("/portals/careers/records/application", {
      method: "POST",
      body: { organization_id: null, visibility: "private", payload: body },
    }),
  registrationPaymentDetails: (token: string) =>
    publicApiRequest<{
      status: string;
      organization_name: string;
      phone_masked: string;
      amount: string;
      currency: string;
      billing_interval: string;
      modules: Array<{
        module_name: string;
        product_name: string;
        amount: string;
        currency: string;
      }>;
      expires_at: string;
      checkout_request_id: string | null;
      message: string;
    }>("/organization-registration/" + encodeURIComponent(token)),
  initiateRegistrationPayment: (token: string) =>
    publicApiRequest<{
      status: string;
      checkout_request_id?: string;
      customer_message?: string;
      message?: string;
    }>("/organization-registration/" + encodeURIComponent(token) + "/stk-push", {
      method: "POST",
      body: {},
    }),
  register: (body: {
    name: string;
    organization: string;
    email: string;
    password: string;
    phone: string;
    companyRegistrationNumber: string;
    planCode: "starter" | "custom" | "enterprise";
    solutionCategories: string[];
    billingInterval: "monthly" | "annual";
    industry: string;
    country: string;
    timezone: string;
  }) =>
    apiRequest<{
      status: string;
      message: string;
      payment_url: string;
      organization: { name: string; slug: string };
      amount: string;
      currency: string;
      billing_interval: string;
    }>("/auth/register-organization", {
      method: "POST",
      body: {
        organization_name: body.organization.trim(),
        organization_slug: slugify(body.organization),
        company_registration_number: body.companyRegistrationNumber.trim(),
        full_name: body.name.trim(),
        email: body.email.trim().toLowerCase(),
        password: body.password,
        phone: body.phone.trim(),
        industry: body.industry,
        country: body.country,
        currency: "KES",
        timezone: body.timezone,
        plan_code: body.planCode,
        solution_categories: body.solutionCategories,
        billing_interval: body.billingInterval,
      },
    }),
  recoverOrganizationRegistration: (email: string, organizationSlug: string) =>
    publicApiRequest<{ status: string; message: string }>("/auth/registration/recover", {
      method: "POST",
      body: {
        email: email.trim().toLowerCase(),
        organization_slug: organizationSlug.trim().toLowerCase(),
      },
    }),
  verifyEmail: (token: string) =>
    apiRequest<{ status: string; message: string }>("/auth/verify-email", {
      method: "POST",
      body: { token },
    }),
  completeMfaChallenge: (
    challenge: string | { challenge_token: string; code: string },
    suppliedCode?: string,
  ) => {
    const challengeToken = typeof challenge === "string" ? challenge : challenge.challenge_token;
    const code = typeof challenge === "string" ? suppliedCode ?? "" : challenge.code;
    return apiRequest<AuthResponse>("/auth/mfa/challenge", {
      method: "POST",
      body: { challenge_token: challengeToken, code },
    }).then(persistAuth);
  },
  startMfaEnrollment: (password: string) =>
    apiRequest<{ status: string; secret: string; otpauth_uri: string; expires_in: number }>(
      "/auth/mfa/enroll",
      { method: "POST", body: { password } },
    ),
  confirmMfaEnrollment: (code: string) =>
    apiRequest<{ status: string; recovery_codes: string[]; message: string }>("/auth/mfa/confirm", {
      method: "POST",
      body: { code },
    }).then((result) => {
      setMfaSetupToken(null);
      return result;
    }),
  requestPasswordReset: (email: string) =>
    apiRequest<{ status: string; message: string }>("/auth/password-reset/request", {
      method: "POST",
      body: { email },
    }),
  confirmPasswordReset: (token: string, newPassword: string) =>
    apiRequest<{ status: string; message: string }>("/auth/password-reset/confirm", {
      method: "POST",
      body: { token, new_password: newPassword },
    }),
  status: async (signal?: AbortSignal): Promise<PlatformStatus> => {
    const [health, ready] = await Promise.allSettled([
      rootRequest<Health>("/health", signal),
      rootRequest<Health>("/ready", signal),
    ]);
    const ok = health.status === "fulfilled" && health.value.status === "ok";
    const readyOk = ready.status === "fulfilled" && ready.value.status === "ready";
    return {
      overall: ok && readyOk ? "operational" : ok ? "degraded" : "outage",
      updatedAt: new Date().toISOString(),
      components: [
        { name: "OneCore API", status: ok ? "operational" : "outage" },
        { name: "Database and security readiness", status: readyOk ? "operational" : "degraded" },
      ],
    };
  },
  reopenPublicSupportTicket: (ticket_number: string, token: string, reason: string) =>
    publicTicketRequest<Record<string, unknown>>(
      "/support/public/tickets/" + encodeURIComponent(ticket_number) + "/reopen",
      token,
      { method: "POST", body: { reason } },
    ),
  submitPublicSupportFeedback: (
    ticket_number: string,
    token: string,
    rating: number,
    comment: string,
  ) =>
    publicTicketRequest<Record<string, unknown>>(
      "/support/public/tickets/" + encodeURIComponent(ticket_number) + "/feedback",
      token,
      { method: "POST", body: { rating, comment } },
    ),
  createPublicSupportAttachment: (ticket_number: string, token: string, file: File) =>
    publicTicketRequest<{
      id: number;
      upload_url: string;
      method: string;
      required_headers: Record<string, string>;
    }>("/support/public/tickets/" + encodeURIComponent(ticket_number) + "/attachments", token, {
      method: "POST",
      body: { file_name: file.name, content_type: file.type, size_bytes: file.size },
    }),
  completePublicSupportAttachment: (ticket_number: string, token: string, id: number) =>
    publicTicketRequest<Record<string, unknown>>(
      "/support/public/tickets/" +
        encodeURIComponent(ticket_number) +
        "/attachments/" +
        id +
        "/complete",
      token,
      { method: "POST", body: {} },
    ),
  getPublicSupportAttachmentDownload: (ticket_number: string, token: string, id: number) =>
    publicTicketRequest<{ download_url: string; expires_in: number }>(
      "/support/public/tickets/" +
        encodeURIComponent(ticket_number) +
        "/attachments/" +
        id +
        "/download",
      token,
    ),
  verifySupportTicket: (ticket_number: string, token: string) =>
    publicJsonRequest<{ ticket_number: string; status: string; access_token: string }>(
      "/support/public/tickets/verify",
      { ticket_number, token },
    ),
  resendSupportVerification: (ticket_number: string, email: string) =>
    publicJsonRequest<{ message: string }>("/support/public/tickets/verification/resend", {
      ticket_number,
      email,
    }),
  mySupportTickets: () => apiRequest<Array<Record<string, unknown>>>("/support/tickets"),
  mySupportNotifications: () =>
    apiRequest<{ unread_count: number; items: Array<Record<string, unknown>> }>(
      "/support/tickets/notifications",
    ),
  markMySupportNotificationRead: (id: number) =>
    apiRequest<Record<string, unknown>>("/support/tickets/notifications/" + id + "/read", {
      method: "POST",
    }),
  reopenMySupportTicket: (ticket_number: string, reason: string) =>
    apiRequest<Record<string, unknown>>(
      "/support/tickets/" + encodeURIComponent(ticket_number) + "/reopen",
      { method: "POST", body: { reason } },
    ),
  submitMySupportFeedback: (ticket_number: string, rating: number, comment: string) =>
    apiRequest<Record<string, unknown>>(
      "/support/tickets/" + encodeURIComponent(ticket_number) + "/feedback",
      { method: "POST", body: { rating, comment } },
    ),
  createOrganization: (body: { name: string; slug: string }) =>
    apiRequest<Organization>("/organizations", { method: "POST", body }),
  enrollMfa: (password: string) => api.startMfaEnrollment(password),
  confirmMfa: (code: string) => api.confirmMfaEnrollment(code),
  sessions: () => api.listSessions(),
  downloadPublicSupportAttachment: (ticketNumber: string, token: string, id: number) =>
    api.getPublicSupportAttachmentDownload(ticketNumber, token, id),
  workspaceModuleCatalog: () =>
    apiRequest<WorkspaceModuleCatalog>("/workspace/modules/catalog"),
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
