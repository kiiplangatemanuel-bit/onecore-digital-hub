import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import {
  Outlet,
  Link,
  createRootRouteWithContext,
  useRouter,
  useLocation,
  HeadContent,
  Scripts,
  type ErrorComponentProps,
} from "@tanstack/react-router";
import { useEffect, useState, type ReactNode } from "react";

import appCss from "../styles.css?url";
import { Toaster } from "@/components/ui/sonner";
import { themeInitScript } from "@/components/site/ThemeToggle";
import { OneCoreAIFloatingAssistant } from "@/components/workspace/OneCoreAIFloatingAssistant";
import { isPlatformHostname, isTenantRouteAllowed } from "@/lib/tenant-branding";
import { api, setActiveBranchId, setActiveOrganizationId, useAuthSession } from "@/lib/api";
import { AuthSessionBootstrap } from "@/components/auth/AuthSessionBootstrap";

function NotFoundComponent() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <p className="eyebrow text-primary">Error 404</p>
        <h1 className="mt-2 text-4xl font-bold text-foreground">Page not found</h1>
        <p className="mt-2 text-xs font-semibold tracking-wide text-muted-foreground">404 · Not Found</p>
        <p className="mt-2 text-sm text-muted-foreground">
          The page you're looking for doesn't exist or has been moved.
        </p>
        <div className="mt-6">
          <Link
            to="/"
            className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            Go home
          </Link>
        </div>
      </div>
    </div>
  );
}

function ErrorComponent({ error, reset }: ErrorComponentProps) {
  console.error(error);
  const router = useRouter();
  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">
          This page didn't load
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Something went wrong on our end. You can try refreshing or head back home.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <button
            onClick={() => {
              router.invalidate();
              reset();
            }}
            className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            Try again
          </button>
          <a
            href="/"
            className="inline-flex items-center justify-center rounded-md border border-input bg-background px-4 py-2 text-sm font-medium text-foreground transition-colors hover:bg-accent"
          >
            Go home
          </a>
        </div>
      </div>
    </div>
  );
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    // Replace these placeholders with the app's name and description when first building the app.
    // Each content route, / included, must still set its own head(). Never add og:image or
    // twitter:image here: every page without its own would inherit the root's preview image.
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { title: "OneCore Solutions Ltd" },
      {
        name: "description",
        content:
          "OneCore Solutions Ltd — integrated business systems and industry solutions.",
      },
      { name: "author", content: "OneCore Solutions Ltd" },
      { property: "og:site_name", content: "OneCore Solutions" },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
      { name: "theme-color", content: "#111418" },
    ],
    links: [
      {
        rel: "stylesheet",
        href: appCss,
      },
      { rel: "icon", href: "/favicon.ico", type: "image/x-icon" },
      { rel: "preconnect", href: "https://fonts.googleapis.com" },
      { rel: "preconnect", href: "https://fonts.gstatic.com", crossOrigin: "anonymous" },
      {
        rel: "stylesheet",
        href: "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&family=Space+Grotesk:wght@500;600;700&display=swap",
      },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootShell({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  );
}

function TenantHostGate({ children }: { children: ReactNode }) {
  const pathname = useLocation({ select: (location) => location.pathname });
  const [hostname, setHostname] = useState("");
  useEffect(() => {
    setHostname(window.location.hostname.toLowerCase());
  }, []);
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  const allowed = isTenantRouteAllowed(pathname);
  const { token } = useAuthSession();
  const tenantWorkspacePath =
    pathname === "/app" ||
    pathname.startsWith("/app/") ||
    pathname === "/account" ||
    pathname.startsWith("/account/") ||
    pathname === "/files" ||
    pathname.startsWith("/files/") ||
    pathname === "/support" ||
    pathname.startsWith("/support/");
  const hostContext = useQuery({
    queryKey: ["website-host-context", hostname],
    queryFn: api.websiteHostContext,
    enabled: tenantHost && tenantWorkspacePath && !!token,
    retry: false,
    staleTime: 0,
    refetchOnMount: "always",
  });
  const [verifiedOrganizationId, setVerifiedOrganizationId] = useState("");
  useEffect(() => {
    const id = hostContext.data?.organization_id;
    if (id) {
      const value = String(id);
      setActiveOrganizationId(value);
      setActiveBranchId(null);
      setVerifiedOrganizationId(value);
    }
  }, [hostContext.data?.organization_id]);
  const needsTenantContext = tenantHost && tenantWorkspacePath && !!token;
  const contextFailed =
    needsTenantContext &&
    (hostContext.isError || hostContext.data?.custom_domain !== true);
  const contextReady =
    !needsTenantContext ||
    (!!hostContext.data?.organization_id &&
      verifiedOrganizationId === String(hostContext.data.organization_id));

  useEffect(() => {
    if (tenantHost && !allowed) window.location.replace("/");
  }, [tenantHost, allowed]);

  if (tenantHost && !allowed) {
    return <main className="grid min-h-screen place-items-center p-8 text-sm text-muted-foreground">Opening your organisation website…</main>;
  }
  if (needsTenantContext && hostContext.isPending) {
    return <main className="grid min-h-screen place-items-center p-8 text-sm text-muted-foreground">Verifying your organisation access…</main>;
  }
  if (contextFailed) {
    return <main className="grid min-h-screen place-items-center p-8"><div className="max-w-md text-center"><h1 className="text-xl font-semibold">This workspace is unavailable</h1><p className="mt-2 text-sm text-muted-foreground">This domain is not connected to an active organisation workspace for your account.</p></div></main>;
  }
  if (needsTenantContext && !contextReady) {
    return <main className="grid min-h-screen place-items-center p-8 text-sm text-muted-foreground">Preparing your organisation workspace…</main>;
  }
  return <>{children}</>;
}

function PublicSiteTheme() {
  const pathname = useLocation({ select: (location) => location.pathname });
  const [hostname, setHostname] = useState("");
  useEffect(() => { setHostname(window.location.hostname.toLowerCase()); }, []);
  const protectedRoute = ["/superadmin","/admin","/app","/account","/files","/login","/staff-login"].some(path => pathname === path || pathname.startsWith(path + "/"));
  const enabled = !!hostname && isPlatformHostname(hostname) && !protectedRoute;
  const themeQuery = useQuery({ queryKey: ["public-site-appearance"], queryFn: () => import("@/lib/api").then(({apiRequest}) => apiRequest<{theme?: Record<string, unknown>}>("/public-site/appearance")), enabled, retry:false, staleTime: 0, refetchInterval: 3000, refetchOnWindowFocus: true });
  useEffect(() => {
    const root = document.documentElement;
    if (!enabled || !themeQuery.data?.theme) return;
    const t = themeQuery.data.theme as Record<string, string | number>;
    const vars: Record<string,string> = {"--primary":String(t.primary),"--ring":String(t.primary),"--secondary":String(t.secondary),"--accent":String(t.accent),"--background":String(t.background),"--card":String(t.surface),"--foreground":String(t.text),"--card-foreground":String(t.text),"--muted-foreground":String(t.muted_text),"--header-background":String(t.header_background),"--footer-background":String(t.footer_background),"--border":String(t.border),"--input":String(t.border),"--public-body-size":String(t.body_size)+"px","--public-heading-scale":String(t.heading_scale)};
    Object.entries(vars).forEach(([k,v])=>root.style.setProperty(k,v)); root.style.setProperty("--public-font",String(t.font_family)); root.style.setProperty("--public-heading-font",String(t.heading_font)); root.dataset.onecorePublicTheme="true";
    return () => { Object.keys(vars).forEach(k=>root.style.removeProperty(k)); root.style.removeProperty("--public-font"); root.style.removeProperty("--public-heading-font"); delete root.dataset.onecorePublicTheme; };
  }, [enabled,themeQuery.data]);
  return null;
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();

  return (
    <QueryClientProvider client={queryClient}>
      <AuthSessionBootstrap />
      <PublicSiteTheme />
      {/* Required: nested routes render here. Removing <Outlet /> breaks all child routes. */}
      <TenantHostGate><Outlet /></TenantHostGate>
      <OneCoreAIFloatingAssistant />
      <Toaster />
    </QueryClientProvider>
  );
}
