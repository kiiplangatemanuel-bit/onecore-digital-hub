import { type ReactNode } from "react";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";
import { getAccessToken } from "@/lib/api";
import { isPlatformHostname } from "@/lib/tenant-branding";

export function SiteLayout({ children }: { children: ReactNode }) {
  // A stored session token switches the shared site shell into workspace mode
  // immediately, avoiding a public-footer flash while /auth/me is being checked.
  const authenticated = !!getAccessToken();
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground">Skip to content</a>
      <SiteHeader/>
      <main id="main" className="flex-1">{children}</main>
      <SiteFooter minimal={authenticated || tenantHost}/>
    </div>
  );
}
