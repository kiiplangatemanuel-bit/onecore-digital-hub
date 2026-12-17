export type TenantHostBrand = {
  name?: string;
  tagline?: string;
  logo_url?: string | null;
  favicon_url?: string | null;
  primary_color?: string;
  accent_color?: string;
  font_family?: string;
};

export type TenantHostBrandResponse = {
  custom_domain?: boolean;
  organization_id?: number;
  organization_slug?: string;
  brand?: TenantHostBrand;
};

const PLATFORM_HOSTS = new Set([
  "localhost",
  "127.0.0.1",
  "0.0.0.0",
  "onecore.co.ke",
  "www.onecore.co.ke",
]);

export function isPlatformHostname(hostname: string): boolean {
  const normalized = hostname.trim().toLowerCase();
  if (!normalized) return true;
  if (PLATFORM_HOSTS.has(normalized)) return true;
  if (normalized.endsWith(".onecore.co.ke")) return true;
  // Treat preview/container hostnames (Run, Vercel, local) as platform hostnames unless custom domain
  if (
    normalized.endsWith(".run.app") ||
    normalized.endsWith(".vercel.app") ||
    normalized.endsWith(".localhost")
  ) {
    return true;
  }
  return false;
}

export function safeTenantLogoUrl(url?: string | null): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  if (trimmed.startsWith("/")) return trimmed;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.toString();
    }
  } catch {
    return null;
  }
  return null;
}

export function applyTenantBrand(brand?: TenantHostBrand): () => void {
  if (typeof document === "undefined" || !brand) return () => {};
  const root = document.documentElement;
  const previousPrimary = root.style.getPropertyValue("--primary");
  if (brand.primary_color && /^#[0-9a-fA-F]{6}$/.test(brand.primary_color)) {
    root.style.setProperty("--primary", brand.primary_color);
  }
  return () => {
    if (previousPrimary) root.style.setProperty("--primary", previousPrimary);
    else root.style.removeProperty("--primary");
  };
}
