/**
 * OneCore backend API client.
 *
 * All calls go to the existing OneCore API under `/api/v1/*`. The base URL comes from
 * VITE_ONECORE_API_URL (e.g. https://onecore.co.ke). Until it is set, every call throws
 * ApiNotConfiguredError and the UI must say the feature is not connected — never fake data.
 *
 * Endpoint paths below are ASSUMED and must be confirmed against the real API contract.
 */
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

export function getApiBaseUrl(): string | null {
  const raw = import.meta.env.VITE_ONECORE_API_URL as string | undefined;
  return raw ? raw.replace(/\/+$/, "") : null;
}

export function isApiConfigured() {
  return getApiBaseUrl() !== null;
}

export async function apiRequest<T>(
  path: string,
  init: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) throw new ApiNotConfiguredError();
  const res = await fetch(`${base}/api/v1${path}`, {
    method: init.method ?? "GET",
    credentials: "include",
    headers: { Accept: "application/json", ...(init.body ? { "Content-Type": "application/json" } : {}) },
    body: init.body ? JSON.stringify(init.body) : undefined,
    signal: init.signal,
  });
  const text = await res.text();
  const data = text ? safeJson(text) : null;
  if (!res.ok) {
    const msg =
      (data && typeof data === "object" && "message" in data && typeof data.message === "string" && data.message) ||
      `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, data);
  }
  return data as T;
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export function describeApiError(err: unknown): string {
  if (err instanceof ApiNotConfiguredError) return err.message;
  if (err instanceof ApiError) return err.message;
  if (err instanceof TypeError) return "We couldn't reach the OneCore service. Check your connection and try again.";
  return "Something went wrong. Please try again.";
}

/* ---- Endpoint wrappers (paths pending confirmation) ---- */

export type PlatformStatus = {
  overall: "operational" | "degraded" | "outage" | "maintenance";
  updatedAt: string;
  components: { name: string; status: PlatformStatus["overall"] }[];
};

export const api = {
  login: (body: { email: string; password: string }) => apiRequest<unknown>("/auth/login", { method: "POST", body }),
  register: (body: { name: string; organization: string; email: string; password: string }) =>
    apiRequest<unknown>("/auth/register", { method: "POST", body }),
  status: (signal?: AbortSignal) => apiRequest<PlatformStatus>("/status", { signal }),
  createSupportRequest: (body: { name: string; email: string; topic: string; message: string }) =>
    apiRequest<unknown>("/support/requests", { method: "POST", body }),
};
