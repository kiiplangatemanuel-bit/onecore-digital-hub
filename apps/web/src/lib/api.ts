/** OneCore API client for the existing FastAPI service. */
export class ApiNotConfiguredError extends Error {
  constructor() {
    super("The OneCore API is not connected yet.");
    this.name = "ApiNotConfiguredError";
  }
}
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
export type AuthResponse = {
  access_token?: string;
  token_type?: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  [key: string]: unknown;
};
export type CurrentUser = { id: number; email: string; full_name: string; platform_role: string };
export type Organization = { id: number; name: string; slug: string; role: string };
export type PortalRecord = {
  id: number;
  status: string;
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};
export type PublicPortalRecord = PortalRecord & {
  portal: string;
  record_type: string;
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
export type WorkspaceDashboard = {
  organization_id: number;
  role: string;
  active_branch_id: string | null;
  subscription_status: string;
  modules: string[];
  kpis: Array<{ key: string; module: string; label: string; value: number }>;
  pending_task_count: number;
  overdue_task_count: number;
  tasks: Array<{
    id: number;
    title: string;
    module_key: string | null;
    due_at: string | null;
    branch_id: string | null;
    overdue: boolean;
  }>;
  alerts: Array<{
    key: string;
    severity: string;
    title: string;
    message: string;
    created_at: string | null;
    task_id?: number;
  }>;
  generated_at: string;
};
export type WorkspaceAccess = {
  organization_id: number;
  role: string;
  platform_role: string;
  subscription: { status: string; plan_code: string | null; ends_at: string | null };
  modules: string[];
  module_count: number;
  branch_scope: string | string[];
  branches: Array<{ id: string; code: string; name: string }>;
  actions: string[];
};
export function getApiBaseUrl(): string | null {
  const raw = import.meta.env["VITE_ONECORE_API_URL"] as string | undefined;
  return raw ? raw.replace(/\/+$/, "") : null;
}
export function isApiConfigured() {
  return getApiBaseUrl() !== null;
}
export function getAccessToken(): string | null {
  return typeof window === "undefined"
    ? null
    : window.sessionStorage.getItem("onecore_access_token");
}
function notifyAuthenticationChanged() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("onecore:auth-changed"));
  }
}
export function getActiveOrganizationId(): string | null {
  return typeof window === "undefined"
    ? null
    : window.sessionStorage.getItem("onecore_active_organization_id");
}
export function getActiveBranchId(): string | null {
  return typeof window === "undefined"
    ? null
    : window.sessionStorage.getItem("onecore_active_branch_id");
}
export function setActiveBranchId(value: string | null) {
  if (typeof window === "undefined") return;
  if (value) window.sessionStorage.setItem("onecore_active_branch_id", value);
  else window.sessionStorage.removeItem("onecore_active_branch_id");
}
export function setActiveOrganizationId(value: string | null) {
  if (typeof window === "undefined") return;
  const previous = window.sessionStorage.getItem("onecore_active_organization_id");
  // A branch identifier is tenant-scoped and must never survive a tenant switch.
  if (value === null || previous !== value) setActiveBranchId(null);
  if (value) window.sessionStorage.setItem("onecore_active_organization_id", value);
  else window.sessionStorage.removeItem("onecore_active_organization_id");
}
export function resolveActiveOrganizationId(
  selectedId: string | null,
  memberships: Array<{ id: string | number }>,
): string | null {
  if (selectedId && memberships.some((item) => String(item.id) === selectedId)) return selectedId;
  const first = memberships[0];
  return first ? String(first.id) : null;
}
export function resolveActiveBranchId(
  selectedId: string | null,
  branches: Array<{ id: string }>,
): string | null {
  return selectedId && branches.some((branch) => branch.id === selectedId) ? selectedId : null;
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
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw;
    }
  }
  if (!res.ok) {
    const value =
      data && typeof data === "object"
        ? ((data as { detail?: unknown; message?: unknown }).detail ??
          (data as { message?: unknown }).message)
        : undefined;
    const validationMessage = Array.isArray(value)
      ? value
          .map((item) => {
            if (!item || typeof item !== "object") return String(item);
            const issue = item as { loc?: unknown[]; msg?: unknown; message?: unknown };
            const field = Array.isArray(issue.loc)
              ? issue.loc.filter((part) => part !== "body").join(".")
              : "";
            return [field, issue.msg ?? issue.message ?? "Invalid value"]
              .filter(Boolean)
              .join(": ");
          })
          .join("; ")
      : value &&
          typeof value === "object" &&
          typeof (value as { message?: unknown }).message === "string"
        ? String((value as { message: string }).message)
        : undefined;
    const message =
      typeof value === "string"
        ? value
        : validationMessage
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
  const request: RequestInit = {
    method: init.method ?? "GET",
    headers,
    ...(init.signal ? { signal: init.signal } : {}),
    cache: "no-store",
    credentials: "omit",
  };
  if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(init.body);
  }
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  return parseResponse<T>(await fetch(`${base}${requestPath}`, request));
}

async function publicTicketRequest<T>(
  path: string,
  token: string,
  init: { method?: string; body?: unknown } = {},
): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Support-Access-Token": token,
  };
  const request: RequestInit = { method: init.method ?? "GET", headers, cache: "no-store" };
  if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(init.body);
  }
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  return parseResponse<T>(await fetch(`${base}${requestPath}`, request));
}

export async function apiRequest<T>(
  path: string,
  init: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const organizationId = getActiveOrganizationId();
  if (organizationId) headers["X-Organization-ID"] = organizationId;
  const branchId = getActiveBranchId();
  if (branchId) headers["X-Branch-ID"] = branchId;
  const req: RequestInit = {
    method: init.method ?? "GET",
    headers,
    ...(init.signal ? { signal: init.signal } : {}),
    cache: "no-store",
  };
  if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    req.body = JSON.stringify(init.body);
  }
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  return parseResponse<T>(await fetch(`${base}${requestPath}`, req));
}

/** Public guest submissions must not inherit a signed-in user's bearer or tenant headers. */
async function publicJsonRequest<T>(path: string, body: unknown): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const requestPath = path.startsWith("/api/v1/") ? path : `/api/v1${path}`;
  return parseResponse<T>(
    await fetch(`${base}${requestPath}`, {
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    }),
  );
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
    throw new ApiError("The requested document could not be downloaded.", response.status);
  }
  if (!response.headers.get("content-type")?.toLowerCase().includes("application/pdf")) {
    throw new ApiError("The server returned an unexpected document type.", 502);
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
  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
  if (!contentType.includes("text/csv") && !contentType.includes("application/csv")) {
    throw new ApiError("The server returned an unexpected CSV type.", 502);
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

export async function apiUpload<T>(
  path: string,
  file: File,
  fields: Record<string, string> = {},
): Promise<T> {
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
  return parseResponse<T>(
    await fetch(`${base}/api/v1${path}`, { method: "POST", headers, body, cache: "no-store" }),
  );
}

async function rootRequest<T>(path: string, signal?: AbortSignal): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  return parseResponse<T>(
    await fetch(`${base}${path}`, {
      headers: { Accept: "application/json" },
      ...(signal ? { signal } : {}),
      cache: "no-store",
      credentials: "omit",
    }),
  );
}

/** Wait for the existing Render API's database-aware readiness endpoint before sending credentials. */
async function waitForApiReady(_base: string, onStatus?: (message: string) => void): Promise<void> {
  // Do not gate credential submission on a separate readiness probe. A sleeping
  // Render instance can wake on the login POST itself, while the extra GET may
  // remain pending or fail its database/RLS readiness check and strand the UI.
  // The authentication endpoint is authoritative and returns the real failure.
  onStatus?.("Connecting securely to OneCore…");
}
export function describeApiError(err: unknown): string {
  if (err instanceof ApiNotConfiguredError || err instanceof ApiError) return err.message;
  if (err instanceof TypeError)
    return "We couldn't reach the OneCore service. Check your connection and try again.";
  return "Something went wrong. Please try again.";
}
export type PlatformStatus = {
  overall: "operational" | "degraded" | "outage" | "maintenance";
  updatedAt: string;
  components: { name: string; status: PlatformStatus["overall"] }[];
};
type Health = { status: string; service?: string };
const slugify = (v: string) => {
  const slug = v
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 118);
  return slug.length >= 3 ? slug : `org-${slug || "onecore"}`;
};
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
  login: async (body: {
    email: string;
    password: string;
    audience?: "customer" | "admin" | "developer";
    onStatus?: (message: string) => void;
  }) => {
    const base = getApiBaseUrl();
    if (!base) throw new ApiNotConfiguredError();
    clearAccessToken();
    setActiveOrganizationId(null);
    await waitForApiReady(base, body.onStatus);
    // FastAPI validates the OAuth2 scope; the audience query remains diagnostic metadata only.
    const audience = body.audience ?? "customer";
    const form = new URLSearchParams({
      username: body.email.trim().toLowerCase(),
      password: body.password,
      scope: audience,
    });
    const url = new URL(`${base}/api/v1/auth/login`);
    url.searchParams.set("audience", audience);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 90_000);
    try {
      const res = await fetch(url.toString(), {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: form.toString(),
        cache: "no-store",
        signal: controller.signal,
      });
      return persistAuth(await parseResponse<AuthResponse>(res));
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError("The OneCore sign-in request timed out. Please try again.", 408);
      }
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  },
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<Organization[]>("/organizations"),
  websiteHostContext: () =>
    apiRequest<{
      custom_domain: boolean;
      organization_id?: number;
      organization_name?: string;
      brand?: { name: string; logo_url: string; primary_color: string; accent_color: string };
    }>("/website/host-context"),
  workspaceAccess: () => apiRequest<WorkspaceAccess>("/workspace/access"),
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
    website?: string | undefined;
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
  listPublicVacancies: () =>
    rootRequest<Array<{ id: number; payload: Record<string, unknown>; status: string; created_at?: string; updated_at?: string }>>(
      "/api/v1/portals/careers/public/vacancy",
    ),
  myCareerApplications: () =>
    apiRequest<Array<{ id: number; payload: Record<string, unknown>; status: string; created_at?: string; updated_at?: string }>>(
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
  registrationOptions: (solutionCategories: string[] = []) =>
    publicApiRequest<{
      products: Array<Record<string, unknown>>;
      solutions: Array<{
        key: string;
        name: string;
        available: boolean;
        settings?: { enabled?: boolean; starter_included?: boolean; enterprise_included?: boolean };
        modules: Array<{
          module_key: string;
          name: string;
          monthly_amount: string;
          annual_amount: string;
        }>;
      }>;
      plans: Array<{
        code: string;
        name: string;
        description: string;
        monthly_amount: string;
        annual_amount: string;
        solution_categories: string[];
        category_names: string[];
        module_keys: string[];
      }>;
    }>(
      "/catalog/registration-options" +
        (solutionCategories.length
          ? "?solution_categories=" + encodeURIComponent(solutionCategories.join(","))
          : ""),
    ),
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
  completeMfaChallenge: (challengeToken: string, code: string) =>
    apiRequest<AuthResponse>("/auth/mfa/challenge", {
      method: "POST",
      body: { challenge_token: challengeToken, code },
    }).then(persistAuth),
  startMfaEnrollment: (password: string) =>
    apiRequest<{ status: string; secret: string; otpauth_uri: string; expires_in: number }>(
      "/auth/mfa/enroll",
      { method: "POST", body: { password } },
    ),
  confirmMfaEnrollment: (code: string) =>
    apiRequest<{ status: string; recovery_codes: string[]; message: string }>("/auth/mfa/confirm", {
      method: "POST",
      body: { code },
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
  readPublicSupportTicket: (ticket_number: string, token: string) =>
    publicTicketRequest<Record<string, unknown>>(
      "/support/public/tickets/" + encodeURIComponent(ticket_number),
      token,
    ),
  replyPublicSupportTicket: (ticket_number: string, token: string, body: string) =>
    publicTicketRequest<Record<string, unknown>>(
      "/support/public/tickets/" + encodeURIComponent(ticket_number) + "/messages",
      token,
      { method: "POST", body: { body } },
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
  createSupportRequest: (body: {
    name: string;
    email: string;
    phone?: string | undefined;
    topic: string;
    message: string;
    module_key?: string | null;
  }) =>
    publicJsonRequest<{
      ticket_number: string;
      status: string;
      verification_required?: boolean;
      verification_delivery_status?: "queued" | "blocked_missing_encryption_key";
      verification_expires_at?: string;
      access_token?: string;
    }>("/support/public/tickets", {
      subject: body.topic.trim(),
      category: categoryFor(body.topic),
      message: body.message.trim(),
      contact_name: body.name.trim(),
      contact_email: body.email.trim().toLowerCase(),
      contact_phone: body.phone?.trim() ?? "",
      module_key: body.module_key ?? null,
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
  listPublicPortalContent: (portal: string, recordType: string, signal?: AbortSignal) =>
    publicApiRequest<PublicPortalRecord[]>(
      `/portals/${encodeURIComponent(portal)}/public/${encodeURIComponent(recordType)}`,
      signal ? { signal } : {},
    ),
  listPublicProducts: () => publicApiRequest<PublicProduct[]>("/catalog/products"),
  getPublicSupportTicket: (ticketNumber: string, token: string) =>
    publicTicketRequest<Record<string, unknown>>(
      "/support/public/tickets/" + encodeURIComponent(ticketNumber),
      token,
    ),
  acceptOrganizationInvitation: (token: string) =>
    apiRequest<Record<string, unknown>>("/invitations/accept", {
      method: "POST",
      body: { token },
    }),
  logout: () => {
    clearAccessToken();
    setActiveOrganizationId(null);
  },
};
