import { useEffect, useState, type ReactNode } from "react";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";
import { getAccessToken, subscribeAuthChange } from "@/lib/api";

export function SiteLayout({ children }: { children: ReactNode }) {
  const [authenticated, setAuthenticated] = useState(() => !!getAccessToken());
  useEffect(() => {
    setAuthenticated(!!getAccessToken());
    return subscribeAuthChange(() => setAuthenticated(!!getAccessToken()));
  }, []);
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" className="flex-1">
        {children}
      </main>
      <SiteFooter minimal={authenticated} />
    </div>
  );
}
