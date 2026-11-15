import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { SiteHeader } from "./SiteHeader";
import { SiteFooter } from "./SiteFooter";
import { api, getAccessToken } from "@/lib/api";

export function SiteLayout({ children }: { children: ReactNode }) {
  const [token,setToken] = useState<string|null>(null);
  useEffect(() => { setToken(getAccessToken()); },[]);
  const user = useQuery({queryKey:["current-user"],queryFn:api.me,enabled:!!token,retry:false,staleTime:30_000});
  const authenticated = !!token && user.isSuccess;
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground">Skip to content</a>
      <SiteHeader/>
      <main id="main" className="flex-1">{children}</main>
      {!authenticated && <SiteFooter/>}
    </div>
  );
}
