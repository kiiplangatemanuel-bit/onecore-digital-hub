export type TenantBrand = {
  name?: string;
  tagline?: string;
  logo_url?: string;
  primary_color?: string;
  accent_color?: string;
};

export type TenantHostBrandResponse = {
  custom_domain: boolean;
  hostname?: string;
  organization_id?: number;
  brand?: TenantBrand;
};

const PLATFORM_HOSTS = new Set(["localhost", "127.0.0.1", "onecore.co.ke", "www.onecore.co.ke"]);

export function isPlatformHostname(hostname: string): boolean {
  const host = (hostname || "").trim().toLowerCase();
  if (!host) return true;
  if (PLATFORM_HOSTS.has(host)) return true;
  if (host.endsWith(".onecore.co.ke")) return true;
  if (host.endsWith(".run.app") || host.endsWith(".vercel.app") || host.endsWith(".local")) {
    return true;
  }
  return false;
}

export function safeTenantLogoUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (trimmed.startsWith("https://") || trimmed.startsWith("/api/v1/")) return trimmed;
  return null;
}

export function applyTenantBrand(brand?: TenantBrand): () => void {
  if (typeof document === "undefined" || !brand?.primary_color) {
    return () => {};
  }
  const root = document.documentElement;
  const prevPrimary = root.style.getPropertyValue("--primary");
  if (/^#[0-9a-fA-F]{6}$/.test(brand.primary_color)) {
    root.style.setProperty("--primary", brand.primary_color);
    root.style.setProperty("--ring", brand.primary_color);
  }
  return () => {
    if (prevPrimary) {
      root.style.setProperty("--primary", prevPrimary);
      root.style.setProperty("--ring", prevPrimary);
    } else {
      root.style.removeProperty("--primary");
      root.style.removeProperty("--ring");
    }
  };
}
