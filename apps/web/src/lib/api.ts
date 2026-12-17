const TOKEN_KEY = "onecore_access_token";
const ORG_KEY = "onecore_organization_id";
const BRANCH_KEY = "onecore_branch_id";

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

export class ApiNotConfiguredError extends Error {
  constructor(
    message = "The OneCore API is not connected. Configure VITE_ONECORE_API_URL to enable live data.",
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
  branch_scope: string | string[];
  branches: Array<{ id: string; code: string; name: string }>;
  actions: string[];
  workflow_actions: string[];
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

export function getApiBaseUrl(): string | null {
  const raw =
    (import.meta as unknown as { env?: Record<string, string | undefined> }).env
      ?.VITE_ONECORE_API_URL ?? "";
  const trimmed = raw.trim().replace(/\/+$/, "");
  return trimmed || null;
}

export function isApiConfigured(): boolean {
  return getApiBaseUrl() !== null;
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setAccessToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function getActiveOrganizationId(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

export function setActiveOrganizationId(organizationId: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (organizationId) window.localStorage.setItem(ORG_KEY, organizationId);
    else window.localStorage.removeItem(ORG_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function getActiveBranchId(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(BRANCH_KEY);
  } catch {
    return null;
  }
}

export function setActiveBranchId(branchId: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (branchId) window.localStorage.setItem(BRANCH_KEY, branchId);
    else window.localStorage.removeItem(BRANCH_KEY);
  } catch {
    /* storage unavailable */
  }
}

export function describeApiError(error: unknown): string {
  if (error instanceof ApiNotConfiguredError) return error.message;
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return "An unexpected error occurred while contacting the OneCore API.";
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  skipAuth?: boolean;
};

async function parseErrorMessage(
  response: Response,
): Promise<{ message: string; detail: unknown }> {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      const payload = (await response.json()) as { detail?: unknown; message?: string };
      if (typeof payload.detail === "string" && payload.detail) {
        return { message: payload.detail, detail: payload.detail };
      }
      if (Array.isArray(payload.detail) && payload.detail.length > 0) {
        const first = payload.detail[0] as { msg?: string };
        return { message: first?.msg || response.statusText, detail: payload.detail };
      }
      if (typeof payload.message === "string" && payload.message) {
        return { message: payload.message, detail: payload };
      }
      return { message: response.statusText || `HTTP ${response.status}`, detail: payload };
    } catch {
      /* fall through to text */
    }
  }
  const text = await response.text().catch(() => "");
  return { message: text || response.statusText || `HTTP ${response.status}`, detail: text };
}

function resolveEndpoint(path: string): string {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const normalized = path.startsWith("/") ? path : `/${path}`;
  if (normalized.startsWith("/api/v1")) return `${base}${normalized}`;
  return `${base}/api/v1${normalized}`;
}

export async function publicApiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return apiRequest<T>(path, { ...options, skipAuth: true });
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = resolveEndpoint(path);
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(options.headers ?? {}),
  };

  if (!options.skipAuth) {
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const orgId = getActiveOrganizationId();
    if (orgId && !path.startsWith("/admin/")) {
      headers["X-Organization-ID"] = orgId;
    }
    const branchId = getActiveBranchId();
    if (branchId && !path.startsWith("/admin/")) {
      headers["X-Branch-ID"] = branchId;
    }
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
    cache: "no-store",
  });

  if (!response.ok) {
    const parsed = await parseErrorMessage(response);
    throw new ApiError(parsed.message, response.status, parsed.detail);
  }

  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as unknown as T;
}

export async function apiUpload<T>(path: string, file: File, fieldName = "file"): Promise<T> {
  const formData = new FormData();
  formData.append(fieldName, file);
  return apiRequest<T>(path, { method: "POST", body: formData });
}

export async function apiDownloadAsset(path: string): Promise<Blob> {
  const url = resolveEndpoint(path);
  const headers: Record<string, string> = {};
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(url, { headers, cache: "no-store" });
  if (!response.ok) {
    const parsed = await parseErrorMessage(response);
    throw new ApiError(parsed.message, response.status, parsed.detail);
  }
  return response.blob();
}

export type LoginResponse = {
  access_token?: string;
  token_type?: string;
  mfa_required?: boolean;
  mfa_enrollment_required?: boolean;
  challenge_token?: string;
};

export const api = {
  me: () => apiRequest<CurrentUser>("/auth/me"),
  organizations: () => apiRequest<OrganizationSummary[]>("/organizations"),
  workspaceAccess: () => apiRequest<WorkspaceAccess>("/workspace/access"),
  login: async (
    email: string,
    password: string,
    audience: "customer" | "admin" | "developer" = "customer",
  ): Promise<LoginResponse> => {
    const url = resolveEndpoint("/auth/login");
    const form = new URLSearchParams();
    form.set("username", email.trim().toLowerCase());
    form.set("password", password);
    form.set("scope", audience);
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
      cache: "no-store",
    });
    if (!response.ok) {
      const parsed = await parseErrorMessage(response);
      throw new ApiError(parsed.message, response.status, parsed.detail);
    }
    return (await response.json()) as LoginResponse;
  },
  logout: () => {
    setAccessToken(null);
    setActiveOrganizationId(null);
    setActiveBranchId(null);
  },
};
