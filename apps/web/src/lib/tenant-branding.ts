export type TenantBrand = {
  name?: string;
  logo_url?: string;
  favicon_url?: string;
  primary_color?: string;
  accent_color?: string;
};

export type TenantHostBrandResponse = {
  custom_domain: boolean;
  brand?: TenantBrand;
  footer_attribution?: string;
};

const PLATFORM_HOSTNAMES = new Set([
  "localhost",
  "127.0.0.1",
  "0.0.0.0",
  "onecore.co.ke",
  "www.onecore.co.ke",
]);

export function isPlatformHostname(hostname: string): boolean {
  const normalized = hostname.trim().toLowerCase().replace(/\.$/, "");
  if (!normalized) return true;
  if (PLATFORM_HOSTNAMES.has(normalized)) return true;
  if (
    normalized.endsWith(".onecore.co.ke") ||
    normalized.endsWith(".vercel.app") ||
    normalized.endsWith(".run.app")
  ) {
    return true;
  }
  return false;
}

export function safeTenantLogoUrl(url?: string | null): string {
  if (!url) return "";
  const trimmed = url.trim();
  if (!trimmed) return "";
  if (trimmed.startsWith("/") && !trimmed.startsWith("//")) return trimmed;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.toString();
    }
  } catch {
    return "";
  }
  return "";
}

export function applyTenantBrand(brand?: TenantBrand): () => void {
  if (typeof document === "undefined" || !brand) {
    return () => {};
  }
  const root = document.documentElement;
  const prevPrimary = root.style.getPropertyValue("--primary");
  const prevRing = root.style.getPropertyValue("--ring");

  if (brand.primary_color && /^#[0-9a-fA-F]{6}$/.test(brand.primary_color)) {
    root.style.setProperty("--primary", brand.primary_color);
    root.style.setProperty("--ring", brand.primary_color);
  }

  return () => {
    if (prevPrimary) root.style.setProperty("--primary", prevPrimary);
    else root.style.removeProperty("--primary");
    if (prevRing) root.style.setProperty("--ring", prevRing);
    else root.style.removeProperty("--ring");
  };
}


export function isTenantRouteAllowed(pathname: string): boolean {
  return (
    pathname === "/" ||
    pathname === "/login" ||
    pathname === "/forgot-password" ||
    pathname === "/reset-password" ||
    pathname === "/verify-email" ||
    pathname === "/accept-invitation" ||
    pathname === "/mfa" ||
    pathname === "/app" ||
    pathname.startsWith("/app/") ||
    pathname === "/account" ||
    pathname.startsWith("/account/") ||
    pathname === "/files" ||
    pathname.startsWith("/files/") ||
    pathname === "/support" ||
    pathname.startsWith("/support/")
  );
}

export function tenantBrandLabel(hostname: string, brand: TenantBrand | undefined): string {
  return isPlatformHostname(hostname) ? "OneCore" : brand?.name || "Workspace";
}
