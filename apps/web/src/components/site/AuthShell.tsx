import { useEffect, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { apiRequest, getApiBaseUrl } from "@/lib/api";
import {
  applyTenantBrand,
  isPlatformHostname,
  safeTenantLogoUrl,
  type TenantHostBrandResponse,
} from "@/lib/tenant-branding";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import hero from "@/assets/hero-infrastructure.jpg";

export function AuthShell({
  title,
  subtitle,
  children,
  footer,
  showPoweredBy = true,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
  showPoweredBy?: boolean;
}) {
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  const publicAppearance = useQuery({
    queryKey: ["public-site-appearance"],
    queryFn: () => apiRequest<{ auth_background_url?: string | null; auth_background_content_type?: string | null; auth_background_settings?: { position?: string; fit?: "cover" | "contain" | "fill"; overlay?: number; scale?: number } }>("/public-site/appearance"),
    enabled: !tenantHost,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const authBackgroundUrl = publicAppearance.data?.auth_background_url && getApiBaseUrl() ? getApiBaseUrl() + publicAppearance.data.auth_background_url : null;
  const authBackgroundIsVideo = publicAppearance.data?.auth_background_content_type?.startsWith("video/");
  const authSettings = publicAppearance.data?.auth_background_settings ?? {};
  const authPosition = authSettings.position ?? "center";
  const authFit = authSettings.fit ?? "cover";
  const authScale = Math.min(200, Math.max(50, authSettings.scale ?? 100));
  const authOverlay = Math.min(90, Math.max(0, authSettings.overlay ?? 45));
  const tenantBrandQuery = useQuery({
    queryKey: ["tenant-public-brand", hostname],
    queryFn: () =>
      apiRequest<TenantHostBrandResponse>(
        "/website/resolve-host?host=" + encodeURIComponent(hostname),
      ),
    enabled: tenantHost,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const brand = tenantBrandQuery.data?.custom_domain ? tenantBrandQuery.data.brand : undefined;
  const logoUrl = safeTenantLogoUrl(brand?.logo_url);
  useEffect(() => {
    const restore = applyTenantBrand(brand);
    if (tenantHost) document.title = `${title} — ${brand?.name || "Workspace"}`;
    return restore;
  }, [brand, tenantHost, title]);

  return (
    <div className="auth-shell relative isolate grid min-h-screen bg-background lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      {authBackgroundUrl && (
        <div className="pointer-events-none absolute inset-0 z-0 overflow-hidden" aria-hidden="true">
          {authBackgroundIsVideo ? (
            <video src={authBackgroundUrl} autoPlay muted loop playsInline className="h-full w-full" style={{ objectFit: authFit, objectPosition: authPosition, transform: `scale(${authScale / 100})` }} />
          ) : (
            <img src={authBackgroundUrl} alt="" className="h-full w-full" style={{ objectFit: authFit, objectPosition: authPosition, transform: `scale(${authScale / 100})` }} />
          )}
          <div className="absolute inset-0 bg-slate-950" style={{ opacity: authOverlay / 100 }} />
        </div>
      )}
      <div className="relative z-10 flex flex-col bg-background/75 px-5 py-6 backdrop-blur-md md:px-10 lg:px-14">
        <div className="flex items-center justify-between">
          {tenantHost ? (
            <a
              href="/"
              className="inline-flex min-w-0 items-center gap-3 font-semibold text-lg"
              style={{ color: brand?.primary_color }}
            >
              {logoUrl ? (
                <img
                  src={logoUrl}
                  alt={brand?.name || "Organisation"}
                  className="max-h-12 max-w-40 object-contain"
                />
              ) : null}
              <span className="truncate">{brand?.name || "Workspace"}</span>
            </a>
          ) : (
            <Logo />
          )}
          <ThemeToggle />
        </div>
        <main
          id="main"
          className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-12"
        >
          <div className="rounded-2xl border border-border/80 bg-card p-6 shadow-elevated sm:p-8">
            <p className="eyebrow mb-3 text-primary">
              {tenantHost ? `Secure ${brand?.name || "workspace"} access` : "Secure OneCore access"}
            </p>
            <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>
            <div className="mt-8">{children}</div>
            <div className="mt-8 border-t border-border/70 pt-5 text-sm text-muted-foreground">
              {footer}
            </div>
          </div>
        </main>
        <div className="flex flex-col items-center gap-1 text-xs text-muted-foreground">
          <span>© {new Date().getFullYear()} {tenantHost ? brand?.name || "Client" : "OneCore Solutions Ltd"}</span>
          {tenantHost && showPoweredBy && <span className="font-semibold tracking-wide">Powered by OneCore</span>}
          {tenantHost ? (
            <a href="/" className="mt-1 hover:text-foreground">
              ← Back to {brand?.name || "home"}
            </a>
          ) : (
            <Link to="/" className="mt-1 hover:text-foreground">
              ← Back to OneCore
            </Link>
          )}
        </div>
      </div>
      <div className="surface-ink relative z-10 hidden min-h-full overflow-hidden bg-slate-950/15 lg:block">
        {authBackgroundUrl ? (
          <div className="absolute inset-0 bg-slate-950/10" aria-hidden="true" />
        ) : (
          <img src={hero} alt="" width={1600} height={1104} className="absolute inset-0 h-full w-full object-cover opacity-70" />
        )}
        <div className="absolute inset-0 bg-gradient-to-t from-ink via-ink/40 to-transparent" />
        <div className="absolute bottom-0 max-w-2xl p-12 xl:p-16">
          <p className="eyebrow text-primary">
            {tenantHost ? brand?.name || "Your organisation" : "OneCore workspace"}
          </p>
          <p className="mt-3 max-w-md font-display text-3xl font-semibold leading-tight">
            Services, billing, team access and support — in one place.
          </p>
        </div>
      </div>
    </div>
  );
}
