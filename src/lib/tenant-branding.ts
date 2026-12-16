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

export function safeTenantLogoUrl(value: string | undefined): string {
  return value && /^https?:\/\//i.test(value) ? value : "";
}

export function tenantBrandLabel(
  hostname: string,
  brand: TenantBrand | undefined,
): string {
  return isPlatformHostname(hostname) ? "OneCore" : brand?.name || "Workspace";
}
