/** OneCore API client for the existing FastAPI service. */
export class ApiNotConfiguredError extends Error {
  constructor() { super("The OneCore API is not connected yet."); this.name = "ApiNotConfiguredError"; }
}
export class ApiError extends Error {
  constructor(message: string, public status: number, public details?: unknown) { super(message); this.name = "ApiError"; }
}
export type AuthResponse = { access_token?: string; token_type?: string; mfa_required?: boolean; mfa_enrollment_required?: boolean; [key: string]: unknown };
export type CurrentUser = { id: number; email: string; full_name: string; platform_role: string };
export type Organization = { id: number; name: string; slug: string; role: string };

/** Keep persisted tenant selection inside the user's current membership set. */
export function resolveActiveOrganizationId(currentId: string | null | undefined, organizations: Organization[]): string | null {
  if (currentId && organizations.some((organization) => String(organization.id) === currentId)) return currentId;
  return organizations.length ? String(organizations[0].id) : null;
}

/** A saved branch is valid only while it remains in the selected membership's scope. */
export function resolveActiveBranchId(currentId: string | null | undefined, branches: Array<{ id: string }>): string | null {
  return currentId && branches.some((branch) => String(branch.id) === currentId) ? currentId : null;
}
export type WorkspaceDashboard = { organization_id: number; role: string; active_branch_id: string | null; subscription_status: string; modules: string[]; kpis: Array<{ key: string; module: string; label: string; value: number }>; pending_task_count: number; overdue_task_count: number; tasks: Array<{ id: number; title: string; module_key: string | null; due_at: string | null; branch_id: string | null; overdue: boolean }>; alerts: Array<{ key: string; severity: string; title: string; message: string; created_at: string | null; task_id?: number }>; generated_at: string };
export type WorkspaceAccess = { organization_id: number; role: string; platform_role: string; subscription: { status: string; plan_code: string | null; ends_at: string | null }; modules: string[]; module_count: number; branch_scope: string | string[]; branches: Array<{ id: string; code: string; name: string }>; actions: string[] };
export type WorkspaceModuleCatalog = { groups: Array<{ key: string; name: string; description: string; order: number; modules: Array<{ key: string; name: string; group: string; description: string; order: number; dependencies: string[]; platform_status: string; entitled: boolean; organization_enabled: boolean; user_can_read: boolean; available: boolean }> }>; access_model: { entitlement: string; organization_activation: string; user_permission: string; module_activation_grants_user_access: false } };
export function getApiBaseUrl(): string | null {
  const raw = import.meta.env["VITE_ONECORE_API_URL"] as string | undefined;
  return raw ? raw.replace(/\/+$/, "") : null;
}
export function isApiConfigured() { return getApiBaseUrl() !== null; }
export function getAccessToken(): string | null {
  return typeof window === "undefined" ? null : window.sessionStorage.getItem("onecore_access_token");
}
function notifyAuthenticationChanged() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("onecore:auth-changed"));
  }
}
export function getActiveOrganizationId(): string | null {
  return typeof window === "undefined" ? null : window.sessionStorage.getItem("onecore_active_organization_id");
}
export function getActiveBranchId(): string | null {
  return typeof window === "undefined" ? null : window.sessionStorage.getItem("onecore_active_branch_id");
}
export function setActiveBranchId(value: string | null) {
  if (typeof window === "undefined") return;
  if (value) window.sessionStorage.setItem("onecore_active_branch_id", value);
  else window.sessionStorage.removeItem("onecore_active_branch_id");
}
export function setActiveOrganizationId(value: string | null) {
  if (typeof window === "undefined") return;
  const previous = window.sessionStorage.getItem("onecore_active_organization_id");
  // A branch ID is meaningful only inside its parent organization. Never carry
  // a previous tenant's branch into a new organization or a different login.
  if (value === null || previous !== value) setActiveBranchId(null);
  if (value) window.sessionStorage.setItem("onecore_active_organization_id", value);
  else window.sessionStorage.removeItem("onecore_active_organization_id");
}
export function clearAccessToken() {
  if (typeof window !== "undefined") {
    window.sessionStorage.removeItem("onecore_access_token");
    notifyAuthenticationChanged();
  }
}
function persistAuth(result: AuthResponse) {
  if (result.access_token && typeof window !== "undefined") {
    window.sessionStorage.setItem("onecore_access_token", result.access_token);
    notifyAuthenticationChanged();
  }
  return result;
}
async function parseResponse<T>(res: Response): Promise<T> {
  const raw = await res.text();
  let data: unknown = null;
  if (raw) { try { data = JSON.parse(raw); } catch { data = raw; } }
  if (!res.ok) {
    const value = data && typeof data === "object" ? ((data as { detail?: unknown; message?: unknown }).detail ?? (data as { message?: unknown }).message) : undefined;
    const validationMessage = Array.isArray(value)
      ? value.map((item) => {
          if (!item || typeof item !== "object") return String(item);
          const issue = item as { loc?: unknown[]; msg?: unknown; message?: unknown };
          const field = Array.isArray(issue.loc) ? issue.loc.filter((part) => part !== "body").join(".") : "";
          return [field, issue.msg ?? issue.message ?? "Invalid value"].filter(Boolean).join(": ");
        }).join("; ")
      : value && typeof value === "object" && typeof (value as { message?: unknown }).message === "string"
        ? String((value as { message: string }).message)
        : undefined;
    const message = typeof value === "string" ? value : validationMessage
      ? `Validation failed: ${validationMessage}`
      : `Request failed (${res.status})`;
    throw new ApiError(message, res.status, data);
  }
  return data as T;
}
/** Public AI and other guest endpoints must not inherit browser identity or tenant context. */
export async function publicApiRequest<T>(
  path: string,
  init: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = { Accept: "application/json" };
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  // The anonymous AI allowance is represented by a signed, opaque token in
  // localStorage. It survives refreshes and browser restarts but carries no
  // authentication, organisation, or branch authority.
  if (requestPath.startsWith("/api/v1/ai/public/") && typeof window !== "undefined") {
    try {
      const visitorToken = window.localStorage.getItem("onecore_public_ai_visitor");
      if (visitorToken) headers["X-OneCore-Visitor"] = visitorToken;
    } catch {
      // Storage may be disabled; the API will issue a new anonymous allowance.
    }
  }
  const request: RequestInit = {
    method: init.method ?? "GET",
    headers,
    signal: init.signal,
    cache: "no-store",
    credentials: "omit",
  };
  if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(init.body);
  }
  const result = await parseResponse<T>(await fetch(`${base}${requestPath}`, request));
  if (requestPath === "/api/v1/ai/public/chat" && result && typeof result === "object") {
    const visitorToken = (result as { visitor_token?: unknown }).visitor_token;
    if (typeof visitorToken === "string" && visitorToken.length <= 256 && typeof window !== "undefined") {
      try { window.localStorage.setItem("onecore_public_ai_visitor", visitorToken); } catch { /* best-effort persistence */ }
    }
  }
  return result;
}

export async function apiRequest<T>(path: string, init: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string,string> = { Accept: "application/json" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;
  const branchId = getActiveBranchId();
  if (branchId) headers["X-Branch-ID"] = branchId;
  const req: RequestInit = { method: init.method ?? "GET", headers, signal: init.signal, cache: "no-store" };
  if (init.body !== undefined) { headers["Content-Type"] = "application/json"; req.body = JSON.stringify(init.body); }
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  return parseResponse<T>(await fetch(`${base}${requestPath}`, req));
}

export async function apiDownload(path: string): Promise<Blob> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = { Accept: "application/pdf" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;
  const branchId = getActiveBranchId();
  if (branchId) headers["X-Branch-ID"] = branchId;
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  const response = await fetch(`${base}${requestPath}`, { headers, cache: "no-store" });
  if (!response.ok) {
    await parseResponse<never>(response);
    throw new ApiError("The requested file could not be downloaded.", response.status);
  }
  if (!response.headers.get("content-type")?.toLowerCase().includes("application/pdf")) {
    throw new ApiError("The server returned an unexpected file type.", 502);
  }
  return response.blob();
}

export async function apiDownloadAsset(path: string): Promise<Blob> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = { Accept: "image/*" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;
  const branchId = getActiveBranchId();
  if (branchId) headers["X-Branch-ID"] = branchId;
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  const response = await fetch(`${base}${requestPath}`, { headers, cache: "no-store" });
  if (!response.ok) {
    await parseResponse<never>(response);
    throw new ApiError("The requested image could not be loaded.", response.status);
  }
  if (!response.headers.get("content-type")?.toLowerCase().startsWith("image/")) {
    throw new ApiError("The server returned an unexpected image type.", 502);
  }
  return response.blob();
}

export async function apiDownloadCsv(path: string): Promise<Blob> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = { Accept: "text/csv" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;
  const branchId = getActiveBranchId();
  if (branchId) headers["X-Branch-ID"] = branchId;
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  const response = await fetch(`${base}${requestPath}`, { headers, cache: "no-store" });
  if (!response.ok) {
    await parseResponse<never>(response);
    throw new ApiError("The requested CSV could not be downloaded.", response.status);
  }
  if (!response.headers.get("content-type")?.toLowerCase().includes("text/csv")) {
    throw new ApiError("The server returned an unexpected file type.", 502);
  }
  return response.blob();
}

export async function apiUpload<T>(path: string, file: File, fields: Record<string, string> = {}): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;
  const branchId = getActiveBranchId();
  if (branchId) headers["X-Branch-ID"] = branchId;
  const body = new FormData();
  body.append("file", file);
  for (const [key, value] of Object.entries(fields)) body.append(key, value);
  return parseResponse<T>(await fetch(`${base}/api/v1${path}`, { method: "POST", headers, body, cache: "no-store" }));
}

async function rootRequest<T>(path: string, signal?: AbortSignal): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  return parseResponse<T>(await fetch(`${base}${path}`, { headers: { Accept: "application/json" }, signal, cache: "no-store", credentials: "omit" }));
}
/**
 * Render free instances may sleep between requests. Probe the public readiness
 * endpoint before sending credentials, so login is not lost to a cold start.
 * The login POST itself is never retried: a lost response must not create
 * duplicate authentication/MFA challenges.
 */
async function waitForApiReady(_base: string, onStatus?: (message: string) => void): Promise<void> {
  // Do not gate credential submission on a separate readiness probe. A sleeping
  // Render instance can wake on the login POST itself, while the extra GET may
  // remain pending or fail its database/RLS readiness check and strand the UI.
  // The authentication endpoint is authoritative and returns the real failure.
  onStatus?.("Connecting securely to OneCore…");
}

async function publicJsonRequest<T>(path: string, body: unknown): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  return parseResponse<T>(await fetch(`${base}${path}`, {
    method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" },
    // Public requests must never carry browser cookies or implicit session credentials.
    credentials: "omit",
    body: JSON.stringify(body), cache: "no-store",
  }));
}
export function describeApiError(err: unknown): string {
  if (err instanceof ApiNotConfiguredError || err instanceof ApiError) return err.message;
  if (err instanceof TypeError) return "We couldn't reach the OneCore service. Check your connection and try again.";
  return "Something went wrong. Please try again.";
}
export type PublicPortalRecord = { id: number; portal: string; record_type: string; payload: Record<string, unknown>; status: string; created_at: string; updated_at: string };
export type PublicIncident = { id: number; payload: Record<string, unknown>; status: string; updated_at: string };
export type PublicMaintenanceNotice = {
  id: number;
  title: string;
  description: string;
  mode: string;
  status: "scheduled" | "active";
  services: string[];
  timezone: string;
  starts_at: string;
  ends_at: string;
  version: string;
};
export type MaintenanceNoticeAcknowledgement = {
  notice_id: number;
  version: string;
};
function isMaintenanceNoticeAcknowledgement(
  value: unknown,
): value is MaintenanceNoticeAcknowledgement {
  if (!value || typeof value !== "object") {
    return false;
  }
  const acknowledgement = value as Record<string, unknown>;
  return (
    typeof acknowledgement.notice_id === "number" &&
    Number.isInteger(acknowledgement.notice_id) &&
    typeof acknowledgement.version === "string" &&
    acknowledgement.version.length > 0
  );
}
function isMaintenanceNoticeAcknowledgementResponse(
  value: unknown,
): value is MaintenanceNoticeAcknowledgement & { acknowledged: true } {
  return (
    isMaintenanceNoticeAcknowledgement(value) &&
    "acknowledged" in value &&
    value.acknowledged === true
  );
}
export type PublicProduct = { slug: string; name: string; description: string; category: string; version: string; features: string[]; url: string };
export type PublicSupportMessage = { id: number; author_name: string; body: string; is_staff: boolean; created_at: string };
export type PublicSupportTicket = { ticket_number: string; subject: string; category: string; status: string; priority: string; contact_name: string; contact_email: string; created_at: string; updated_at: string; feedback_rating?:number|null; feedback_comment?:string|null; messages: PublicSupportMessage[]; attachments?:Array<{id:number;file_name:string;status:string}> };
export type PlatformStatus = { overall: "operational" | "degraded" | "outage" | "maintenance"; updatedAt: string; components: { name: string; status: PlatformStatus["overall"] }[] };
type Health = { status: string; service?: string };
const slugify = (v: string) => { const slug = v.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0,118); return slug.length >= 3 ? slug : `org-${slug || "onecore"}`; };
const categoryFor = (topic: string) => {
  const t = topic.toLowerCase();
  if (t.includes("bill") || t.includes("pricing")) return "billing";
  if (t.includes("technical")) return "technical";
  if (t.includes("security")) return "security";
  if (t.includes("integration")) return "integration";
  if (t.includes("account")) return "account";
  return "general";
};
export const api = {
  login: async (body: { email: string; password: string; audience?: "customer" | "admin" | "developer"; onStatus?: (message: string) => void }) => {
    const base = getApiBaseUrl();
    if (!base) throw new ApiNotConfiguredError();
    clearAccessToken();
    setActiveOrganizationId(null);
    await waitForApiReady(base, body.onStatus);
    // Keep both authentication contracts aligned during the backend rollout:
    // the deployed API reads the audience query parameter (workplace/admin),
    // while the newer API reads the OAuth2 scope field (customer/admin).
    const audience = body.audience === "admin" ? "admin" : "workplace";
    const scope = body.audience === "admin" ? "admin" : body.audience === "developer" ? "developer" : "customer";
    const form = new URLSearchParams({ username: body.email.trim().toLowerCase(), password: body.password, scope });
    const url = new URL(`${base}/api/v1/auth/login`);
    url.searchParams.set("audience", audience);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 90_000);
    try {
      const res = await fetch(url.toString(), { method: "POST", headers: { Accept: "application/json", "Content-Type": "application/x-www-form-urlencoded" }, body: form.toString(), cache: "no-store", signal: controller.signal });
      return persistAuth(await parseResponse<AuthResponse>(res));
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError("The OneCore sign-in service did not respond within 20 seconds. Please try again.", 408);
      }
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  },
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<Organization[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccess>("/workspace/access"),
  workspaceModuleCatalog: () => apiRequest<WorkspaceModuleCatalog>("/workspace/modules/catalog"),
  workspaceDashboard: () => apiRequest<WorkspaceDashboard>("/workspace/dashboard"),
  registerApplicant: (body: { name: string; email: string; password: string }) => apiRequest<{ status: string; message: string }>("/auth/register-applicant", { method: "POST", body: { full_name: body.name.trim(), email: body.email.trim().toLowerCase(), password: body.password } }),
  registerPartner: (body: { full_name: string; organization_name: string; email: string; password: string; partner_type: string; website?: string; overview: string }) => apiRequest<{ status: string; message: string }>("/auth/register-partner", { method: "POST", body: { ...body, full_name: body.full_name.trim(), organization_name: body.organization_name.trim(), email: body.email.trim().toLowerCase(), website: body.website?.trim() || null, overview: body.overview.trim() } }),
  myPartnerApplications: () => apiRequest<Array<{ id: number; payload: Record<string, unknown>; status: string; created_at: string; updated_at: string }>>("/portals/partners/records?record_type=partner_profile"),

  listPublicPortalContent: (portal: string, recordType: string, signal?: AbortSignal) => rootRequest<PublicPortalRecord[]>(`/api/v1/portals/${encodeURIComponent(portal)}/public/${encodeURIComponent(recordType)}`, signal),
  listPublicProducts: (signal?: AbortSignal) => rootRequest<PublicProduct[]>("/api/v1/catalog/products", signal),
  listRegistrationOptions: (signal?: AbortSignal) => rootRequest<{products:Array<{product_key:string;name:string;description:string;modules:Array<{module_key:string;name:string;description:string;product_key:string;product_name:string;currency:string;monthly_amount:string;annual_amount:string;dependencies:string[]}>}>;plans:Array<{code:"starter"|"business"|"enterprise";name:string;description:string;discount_percent:number;modules:Array<{module_key:string;name:string;description:string;product_key:string;product_name:string;monthly_amount:string;annual_amount:string;currency:string}>;module_keys:string[];monthly_amount:string;annual_amount:string;currency:string}>}>("/api/v1/catalog/registration-options", signal),
  registrationPaymentDetails: (token:string) => rootRequest<{status:string;organization_name:string;phone_masked:string;amount:string;currency:string;billing_interval:string;modules:Array<{module_name:string;product_name:string;amount:string;currency:string}>;expires_at:string;checkout_request_id:string|null;message:string}>(`/api/v1/organization-registration/${encodeURIComponent(token)}`),
  initiateRegistrationPayment: (token:string) => apiRequest<{status:string;checkout_request_id?:string;customer_message?:string;message?:string}>(`/organization-registration/${encodeURIComponent(token)}/stk-push`,{method:"POST",body:{}}),
  listPublicVacancies: () => rootRequest<Array<{id:number;payload:Record<string,unknown>;status:string}>>("/api/v1/portals/careers/public/vacancy"),
  myCareerApplications: () => apiRequest<Array<{id:number;payload:Record<string,unknown>;status:string}>>("/portals/careers/records?record_type=application"),
  applyForCareer: (body: { vacancy_id: number; cover_letter: string }) => apiRequest<{id:number;status:string}>("/portals/careers/records/application", {method:"POST",body:{organization_id:null,visibility:"private",payload:body}}),

  register: (body: { name: string; organization: string; email: string; phone: string; password: string; billing_interval:"monthly"|"annual" } & ({ plan_code:"starter"|"business"|"enterprise"; module_keys?: never } | { module_keys:string[]; plan_code?: never })) => apiRequest<{ status: string; message: string; payment_url: string; organization: { name: string; slug: string }; amount:string; currency:string; billing_interval:string }>("/auth/register-organization", { method: "POST", body: {
    organization_name: body.organization.trim(), organization_slug: slugify(body.organization), full_name: body.name.trim(),
    email: body.email.trim().toLowerCase(), password: body.password, phone: body.phone.trim(), industry: "general",
    country: "KE", currency: "KES", timezone: "Africa/Nairobi", ...(body.plan_code ? { plan_code: body.plan_code } : { module_keys: body.module_keys }), billing_interval:body.billing_interval,
  }}),
  verifyEmail: (token: string) => apiRequest<{ status: string; message: string }>("/auth/verify-email", { method: "POST", body: { token } }),
  completeMfaChallenge: (challengeToken: string, code: string) => apiRequest<AuthResponse>("/auth/mfa/challenge", { method: "POST", body: { challenge_token: challengeToken, code } }).then(persistAuth),
  startMfaEnrollment: (password: string) => apiRequest<{ status: string; secret: string; otpauth_uri: string; expires_in: number }>("/auth/mfa/enroll", { method: "POST", body: { password } }),
  confirmMfaEnrollment: (code: string) => apiRequest<{ status: string; recovery_codes: string[]; message: string }>("/auth/mfa/confirm", { method: "POST", body: { code } }),
  requestPasswordReset: (email: string) => apiRequest<{ status: string; message: string }>("/auth/password-reset/request", { method: "POST", body: { email } }),
  confirmPasswordReset: (token: string, newPassword: string) => apiRequest<{ status: string; message: string }>("/auth/password-reset/confirm", { method: "POST", body: { token, new_password: newPassword } }),
  listPublicIncidents: (signal?: AbortSignal) => rootRequest<PublicIncident[]>("/api/v1/portals/status/public/incident", signal),
  listPublicMaintenanceNotices: async (signal?: AbortSignal): Promise<PublicMaintenanceNotice[]> => {
    const result = await rootRequest<unknown>("/api/v1/admin/platform/public-maintenance-notices", signal);
    const isNotice = (item: unknown): item is PublicMaintenanceNotice => {
      if (!item || typeof item !== "object") return false;
      const notice = item as Record<string, unknown>;
      if (
        typeof notice.id !== "number" ||
        !Number.isInteger(notice.id) ||
        typeof notice.title !== "string" ||
        typeof notice.description !== "string" ||
        typeof notice.mode !== "string" ||
        (notice.status !== "scheduled" && notice.status !== "active") ||
        !Array.isArray(notice.services) ||
        !notice.services.every((service) => typeof service === "string") ||
        typeof notice.timezone !== "string" ||
        typeof notice.starts_at !== "string" ||
        !Number.isFinite(Date.parse(notice.starts_at)) ||
        typeof notice.ends_at !== "string" ||
        !Number.isFinite(Date.parse(notice.ends_at)) ||
        Date.parse(notice.ends_at) <= Date.parse(notice.starts_at) ||
        typeof notice.version !== "string" ||
        !notice.version ||
        !Number.isFinite(Date.parse(notice.version))
      ) {
        return false;
      }
      try {
        new Intl.DateTimeFormat("en", { timeZone: notice.timezone });
      } catch {
        return false;
      }
      return true;
    };
    if (!Array.isArray(result) || !result.every(isNotice)) {
      throw new ApiError(
        "The OneCore service returned an invalid maintenance notice response.",
        502,
        result,
      );
    }
    if (new Set(result.map((notice) => notice.id)).size !== result.length) {
      throw new ApiError(
        "The OneCore service returned an invalid maintenance notice response.",
        502,
        result,
      );
    }
    return result;
  },
  listMyMaintenanceNoticeAcknowledgements: async () => {
    const result = await apiRequest<unknown>("/admin/platform/maintenance-notice-acknowledgements");
    if (
      !Array.isArray(result) ||
      !result.every(isMaintenanceNoticeAcknowledgement) ||
      new Set(result.map((item) => item.notice_id)).size !== result.length
    ) {
      throw new ApiError(
        "The OneCore service returned invalid maintenance acknowledgement data.",
        502,
        result,
      );
    }
    return result;
  },
  acknowledgeMaintenanceNotice: async (noticeId: number, version: string) => {
    const result = await apiRequest<unknown>(
      `/admin/platform/maintenance-windows/${noticeId}/acknowledge`,
      { method: "POST", body: { version } },
    );
    if (!isMaintenanceNoticeAcknowledgementResponse(result)) {
      throw new ApiError(
        "The OneCore service returned an invalid maintenance acknowledgement response.",
        502,
        result,
      );
    }
    return result;
  },
  status: async (signal?: AbortSignal): Promise<PlatformStatus> => {
    const [health, ready] = await Promise.allSettled([rootRequest<Health>("/health", signal), rootRequest<Health>("/ready", signal)]);
    const ok = health.status === "fulfilled" && health.value.status === "ok";
    const readyOk = ready.status === "fulfilled" && ready.value.status === "ready";
    return { overall: ok && readyOk ? "operational" : ok ? "degraded" : "outage", updatedAt: new Date().toISOString(),
      components: [{ name: "OneCore API", status: ok ? "operational" : "outage" }, { name: "Database and security readiness", status: readyOk ? "operational" : "degraded" }] };
  },
  getPublicSupportTicket: async (ticketNumber: string, accessToken: string) => {
    const base = getApiBaseUrl();
    if (!base) throw new ApiNotConfiguredError();
    if (accessToken.trim().length < 32) throw new ApiError("Enter the private access key issued with this ticket.", 401);
    return parseResponse<PublicSupportTicket>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticketNumber.trim())}`, {
      headers: { Accept: "application/json", "X-Support-Access-Token": accessToken.trim() },
      cache: "no-store",
    }));
  },
  replyPublicSupportTicket: async (ticketNumber: string, accessToken: string, body: string) => {
    const base = getApiBaseUrl();
    if (!base) throw new ApiNotConfiguredError();
    if (accessToken.trim().length < 32) throw new ApiError("Enter the private access key issued with this ticket.", 401);
    return parseResponse<PublicSupportTicket>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticketNumber.trim())}/messages`, {
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json", "X-Support-Access-Token": accessToken.trim() },
      body: JSON.stringify({ body: body.trim() }),
      cache: "no-store",
    }));
  },
  createSupportRequest: (body: { name: string; email: string; phone?: string; topic: string; message: string; module_key?: string | null }) => publicJsonRequest<{ ticket_number: string; status: string; verification_required?: boolean; verification_expires_at?: string; verification_delivery_status?: string; access_token?: string }>("/api/v1/support/public/tickets", {
    subject: body.topic.trim(), category: categoryFor(body.topic), message: body.message.trim(),
    contact_name: body.name.trim(), contact_email: body.email.trim().toLowerCase(), contact_phone: body.phone?.trim() ?? "", module_key: body.module_key ?? null,
  }),
  mySupportTickets: () => apiRequest<Array<Record<string, unknown>>>("/support/tickets"),
  mySupportNotifications: () => apiRequest<{unread_count:number;items:Array<Record<string,unknown>>}>("/support/tickets/notifications"),
  markMySupportNotificationRead: (id:number) => apiRequest<Record<string,unknown>>("/support/tickets/notifications/"+id+"/read",{method:"POST"}),
  reopenMySupportTicket: (ticket_number:string,reason:string) => apiRequest<Record<string,unknown>>("/support/tickets/"+encodeURIComponent(ticket_number)+"/reopen",{method:"POST",body:{reason}}),
  submitMySupportFeedback: (ticket_number:string,rating:number,comment:string) => apiRequest<Record<string,unknown>>("/support/tickets/"+encodeURIComponent(ticket_number)+"/feedback",{method:"POST",body:{rating,comment}}),
  verifyPublicSupportTicket: (ticket_number:string,token:string) => publicJsonRequest<{ticket_number:string;status:string;access_token:string}>("/api/v1/support/public/tickets/verify",{ticket_number,token}),
  resendPublicSupportVerification: (ticket_number:string,email:string) => publicJsonRequest<{message:string}>("/api/v1/support/public/tickets/verification/resend",{ticket_number,email}),
  reopenPublicSupportTicket: async (ticket_number:string,token:string,reason:string) => {
    const base=getApiBaseUrl();if(!base)throw new ApiNotConfiguredError();
    return parseResponse<{status:string}>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticket_number)}/reopen`,{method:"POST",headers:{Accept:"application/json","Content-Type":"application/json","X-Support-Access-Token":token.trim()},body:JSON.stringify({reason}),cache:"no-store"}));
  },
  submitPublicSupportFeedback: async (ticket_number:string,token:string,rating:number,comment:string) => {
    const base=getApiBaseUrl();if(!base)throw new ApiNotConfiguredError();
    return parseResponse<{status:string}>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticket_number)}/feedback`,{method:"POST",headers:{Accept:"application/json","Content-Type":"application/json","X-Support-Access-Token":token.trim()},body:JSON.stringify({rating,comment}),cache:"no-store"}));
  },
  createPublicSupportAttachment: async (ticket_number:string,token:string,file:File) => {
    const base=getApiBaseUrl();if(!base)throw new ApiNotConfiguredError();
    const headers={Accept:"application/json","Content-Type":"application/json","X-Support-Access-Token":token.trim()};
    const intent=parseResponse<{id:number;upload_url:string;method:"PUT";required_headers:Record<string,string>}>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticket_number)}/attachments`,{method:"POST",headers,body:JSON.stringify({file_name:file.name,content_type:file.type,size_bytes:file.size}),cache:"no-store"}));
    const upload=await fetch(intent.upload_url,{method:intent.method,headers:intent.required_headers,body:file});
    if(!upload.ok)throw new ApiError("Private attachment upload failed. Check storage configuration and try again.",upload.status);
    return parseResponse<Record<string,unknown>>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticket_number)}/attachments/${intent.id}/complete`,{method:"POST",headers:{Accept:"application/json","X-Support-Access-Token":token.trim()},cache:"no-store"}));
  },
  downloadPublicSupportAttachment: async (ticket_number:string,token:string,id:number) => {
    const base=getApiBaseUrl(); if(!base) throw new ApiNotConfiguredError();
    return parseResponse<{download_url:string;expires_in:number}>(await fetch(`${base}/api/v1/support/public/tickets/${encodeURIComponent(ticket_number)}/attachments/${id}/download`,{headers:{Accept:"application/json","X-Support-Access-Token":token.trim()},cache:"no-store"}));
  },
  createOrganization: (body: { name: string; slug: string }) => apiRequest<Organization>("/organizations", { method: "POST", body }),
  logout: () => { clearAccessToken(); setActiveOrganizationId(null); },
};
