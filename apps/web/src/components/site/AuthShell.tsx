import type { ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import hero from "@/assets/hero-infrastructure.jpg";
import { MaintenanceNoticeBanner } from "./MaintenanceNoticeBanner";

export function AuthShell({ title, subtitle, children, footer, brand }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode; brand?: { name: string; logo_url?: string; primary_color?: string } }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col px-5 py-6 md:px-10">
        <div className="flex items-center justify-between">
          {brand?.logo_url && /^https?:\/\//i.test(brand.logo_url) ? <img src={brand.logo_url} alt={brand.name} className="max-h-12 max-w-40 object-contain"/> : brand ? <span className="text-lg font-semibold" style={{color:brand.primary_color||"#173b67"}}>{brand.name}</span> : <Logo />}
          <ThemeToggle />
        </div>
        <div className="mt-4 -mx-5 md:-mx-10">
          <MaintenanceNoticeBanner />
        </div>
        <main id="main" className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="text-3xl font-semibold">{title}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>
          <div className="mt-8">{children}</div>
          <div className="mt-8 text-sm text-muted-foreground">{footer}</div>
          {brand && <p className="mt-4 text-xs text-muted-foreground">Powered by OneCore Technologies Ltd</p>}
        </main>
        <p className="text-xs text-muted-foreground">
          <Link to="/" className="hover:text-foreground">← Back to {brand ? "organisation website" : "onecore.co.ke"}</Link>
        </p>
      </div>
      <div className="surface-ink relative hidden overflow-hidden lg:block">
        <img src={hero} alt="" width={1600} height={1104} className="absolute inset-0 h-full w-full object-cover opacity-70" />
        <div className="absolute inset-0 bg-gradient-to-t from-ink via-ink/40 to-transparent" />
        <div className="absolute bottom-0 p-12">
          <p className="eyebrow text-primary">OneCore workspace</p>
          <p className="mt-3 max-w-md font-display text-3xl font-semibold leading-tight">Services, billing, team access and support — in one place.</p>
        </div>
      </div>
    </div>
  );
}
