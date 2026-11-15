import type { ReactNode } from "react";
import { useRouterState } from "@tanstack/react-router";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";

export function SiteLayout({ children }: { children: ReactNode }) {
  const pathname=useRouterState({select:state=>state.location.pathname});
  const workspaceRoute=pathname==="/app"||pathname.startsWith("/app/")||pathname==="/superadmin"||pathname.startsWith("/superadmin/");
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground">
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" className="flex-1">{children}</main>
      {!workspaceRoute&&<SiteFooter />}
    </div>
  );
}
