import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import { LogOut, Menu, Settings, LayoutDashboard } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ApiError, api, getAccessToken } from "@/lib/api";
import { companyNav, primaryNav } from "@/lib/site";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const linkBase = "rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground";

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const [sessionToken, setSessionToken] = useState<string | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const token = sessionToken;

  useEffect(() => {
    setSessionToken(getAccessToken());
    setAuthReady(true);
  }, []);
  const account = useQuery({
    queryKey: ["site-auth-user"],
    queryFn: api.me,
    enabled: Boolean(token),
    retry: false,
    staleTime: 30_000,
  });
  const authenticated = Boolean(token) && account.isSuccess;

  useEffect(() => {
    if (token && account.error instanceof ApiError && (account.error.status === 401 || account.error.status === 403)) { api.logout(); setSessionToken(null); }
  }, [token, account.error]);

  const dashboardPath = account.data?.platform_role?.toLowerCase().replace(/[\s-]+/g, "_").includes("super")
    || account.data?.platform_role?.toLowerCase().replace(/[\s-]+/g, "_").includes("platform_admin")
    ? "/superadmin"
    : "/app";

  function signOut() {
    api.logout();
    setSessionToken(null);
    setOpen(false);
    window.location.assign("/");
  }

  const accountLinks = (
    <>
      <a href={dashboardPath} onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted">
        <span className="inline-flex items-center gap-2"><LayoutDashboard className="size-4" /> Dashboard</span>
      </a>
      <a href="/app/customer-admin" onClick={() => setOpen(false)} className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted">
        <span className="inline-flex items-center gap-2"><Settings className="size-4" /> Settings</span>
      </a>
      <button type="button" onClick={signOut} className="flex w-full items-center gap-2 rounded-md px-3 py-2.5 text-left text-base font-medium text-destructive hover:bg-muted">
        <LogOut className="size-4" /> Log out
      </button>
    </>
  );

  return (
    <header className="sticky top-0 z-40 border-b bg-background/85 backdrop-blur-md">
      <div className="container-page flex h-16 items-center gap-4">
        <Logo />
        {authReady && !token && (
          <nav aria-label="Main" className="ml-6 hidden items-center xl:flex">
            {primaryNav.map((item) => (
              <Link key={item.to} to={item.to} className={linkBase}
                activeProps={{ className: "text-foreground" }} activeOptions={{ exact: item.to === "/" }}>
                {item.label}
              </Link>
            ))}
            <DropdownMenu>
              <DropdownMenuTrigger className={`${linkBase} inline-flex items-center gap-1 outline-none`}>
                Company
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-72 p-1.5">
                {companyNav.map((item) => (
                  <DropdownMenuItem key={item.to} asChild className="cursor-pointer flex-col items-start gap-0.5 px-3 py-2">
                    <Link to={item.to}>
                      <span className="text-sm font-medium text-foreground">{item.label}</span>
                      <span className="text-xs text-muted-foreground">{item.description}</span>
                    </Link>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          </nav>
        )}

        <div className="ml-auto flex items-center gap-1">
          {authReady && !token && <ThemeToggle />}
          {authenticated ? (
            <div className="hidden items-center gap-2 sm:flex">
              <Button variant="outline" asChild><a href={dashboardPath}>Dashboard</a></Button>
              <Button variant="ghost" asChild><a href="/app/customer-admin"><Settings className="mr-2 size-4" />Settings</a></Button>
              <Button variant="ghost" onClick={signOut}><LogOut className="mr-2 size-4" />Log out</Button>
            </div>
          ) : authReady && !token ? (
            <>
              <Button variant="ghost" asChild className="hidden sm:inline-flex"><Link to="/login">Login</Link></Button>
              <Button variant="hero" asChild className="hidden sm:inline-flex"><Link to="/register">Get Started</Link></Button>
            </>
          ) : (
            <span className="px-3 text-xs text-muted-foreground" role="status">Verifying session…</span>
          )}

          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="xl:hidden" aria-label="Open menu"><Menu /></Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-full max-w-sm overflow-y-auto">
              <SheetHeader><SheetTitle className="text-left"><Logo /></SheetTitle></SheetHeader>
              <nav aria-label="Mobile" className="mt-6 flex flex-col gap-1 px-4 pb-8">
                {authenticated ? accountLinks : authReady && !token ? (
                  <>
                    {primaryNav.map((item) => (
                      <Link key={item.to} to={item.to} onClick={() => setOpen(false)}
                        className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted"
                        activeProps={{ className: "bg-muted" }} activeOptions={{ exact: item.to === "/" }}>
                        {item.label}
                      </Link>
                    ))}
                    <p className="eyebrow mt-5 px-3 pb-1 text-muted-foreground">Company</p>
                    {companyNav.map((item) => (
                      <Link key={item.to} to={item.to} onClick={() => setOpen(false)}
                        className="rounded-md px-3 py-2.5 text-base font-medium hover:bg-muted" activeProps={{ className: "bg-muted" }}>
                        {item.label}
                      </Link>
                    ))}
                    <div className="mt-6 grid grid-cols-2 gap-2">
                      <Button variant="outline" asChild><Link to="/login" onClick={() => setOpen(false)}>Login</Link></Button>
                      <Button variant="hero" asChild><Link to="/register" onClick={() => setOpen(false)}>Get Started</Link></Button>
                    </div>
                  </>
                ) : <p className="px-3 py-2 text-sm text-muted-foreground">Verifying your account…</p>}
              </nav>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}
