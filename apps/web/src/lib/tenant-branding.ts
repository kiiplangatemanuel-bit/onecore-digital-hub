export type TenantHostBrandResponse = {
  custom_domain: boolean;
  organization_id?: number;
  brand?: {
    name?: string;
    logo_url?: string;
    primary_color?: string;
    support_email?: string;
    website_url?: string;
  };
};

const PLATFORM_HOST_SUFFIXES = [".onecore.co.ke", ".run.app", ".vercel.app", ".localhost"];

export function isPlatformHostname(hostname: string): boolean {
  const host = hostname.trim().toLowerCase();
  if (!host) return true;
  if (host === "localhost" || host === "127.0.0.1" || host === "0.0.0.0") return true;
  if (host === "onecore.co.ke" || host === "www.onecore.co.ke") return true;
  return PLATFORM_HOST_SUFFIXES.some((suffix) => host.endsWith(suffix));
}

export function safeTenantLogoUrl(url?: string | null): string | null {
  if (!url || typeof url !== "string") return null;
  const trimmed = url.trim();
  if (trimmed.startsWith("https://") || trimmed.startsWith("/api/v1/")) {
    return trimmed;
  }
  return null;
}

export function applyTenantBrand(brand?: TenantHostBrandResponse["brand"]): () => void {
  if (typeof document === "undefined" || !brand?.primary_color) {
    return () => {};
  }
  const color = brand.primary_color.trim();
  if (!/^#[0-9a-fA-F]{6}$/.test(color)) {
    return () => {};
  }
  const root = document.documentElement;
  const previous = root.style.getPropertyValue("--primary");
  root.style.setProperty("--primary", color);
  return () => {
    if (previous) root.style.setProperty("--primary", previous);
    else root.style.removeProperty("--primary");
  };
}
