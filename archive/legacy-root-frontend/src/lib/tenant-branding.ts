export type TenantBrand = {
  name: string;
  logo_url: string;
  favicon_url?: string;
  primary_color: string;
  accent_color: string;
};

export type TenantHostBrandResponse = {
  custom_domain: boolean;
  brand?: TenantBrand;
  footer_attribution?: string;
};

export function isPlatformHostname(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/\.$/, "");
  return (
    !host ||
    host === "localhost" ||
    host === "127.0.0.1" ||
    host === "onecore.co.ke" ||
    host.endsWith(".onecore.co.ke") ||
    host === "onecore-digital-hub.vercel.app" ||
    host.endsWith(".vercel.app")
  );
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

export function safeTenantLogoUrl(value: string | undefined): string {
  return value && /^https?:\/\//i.test(value) ? value : "";
}

export function tenantBrandLabel(
  hostname: string,
  brand: TenantBrand | undefined,
): string {
  return isPlatformHostname(hostname) ? "OneCore" : brand?.name || "Workspace";
}

export function applyTenantBrand(brand: TenantBrand | undefined): () => void {
  if (typeof document === "undefined" || !brand) return () => undefined;

  const root = document.documentElement;
  const values: Record<string, string> = {
    "--primary": brand.primary_color,
    "--ring": brand.primary_color,
    "--sidebar-primary": brand.primary_color,
    "--sidebar-ring": brand.primary_color,
    "--accent": brand.accent_color,
  };
  const previous = Object.keys(values).map((key) => [key, root.style.getPropertyValue(key)] as const);
  for (const [key, value] of Object.entries(values)) root.style.setProperty(key, value);

  const faviconUrl = safeTenantLogoUrl(brand.favicon_url);
  const favicon = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
  const previousFavicon = favicon?.href;
  if (favicon && faviconUrl) favicon.href = faviconUrl;

  return () => {
    for (const [key, value] of previous) {
      if (value) root.style.setProperty(key, value);
      else root.style.removeProperty(key);
    }
    if (favicon && previousFavicon !== undefined) favicon.href = previousFavicon;
  };
}
