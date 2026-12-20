import { type ReactNode } from "react";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";
import { useAuthSession } from "@/lib/api";
import { isPlatformHostname } from "@/lib/tenant-branding";
import { PublicTheme } from "./PublicTheme";

export function SiteLayout({ children }: { children: ReactNode }) {
  // Reactive in-memory session state switches the shared site shell cleanly
  // after login or HttpOnly cookie restoration without touching localStorage.
  const { isAuthenticated: authenticated } = useAuthSession();
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  return (
    <div className="flex min-h-screen flex-col">
      <PublicTheme />
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" className="min-w-0 flex-1">
        {children}
      </main>
      <SiteFooter minimal={authenticated || tenantHost} />
    </div>
  );
}
