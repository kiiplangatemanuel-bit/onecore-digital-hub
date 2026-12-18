import { Link, useLocation } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { COMPANY, offerings, type NavLink } from "@/lib/site";
import { Logo } from "./Logo";
import { PublicContactDetails } from "./PublicContactDetails";
import { isPlatformHostname, type TenantHostBrandResponse } from "@/lib/tenant-branding";

const companyLinks: NavLink[] = [
  { label: "About OneCore", to: "/about" },
  { label: "Insights", to: "/news" },
  { label: "Careers", to: "/careers" },
  { label: "Trust & Security", to: "/trust" },
];

const platform: NavLink[] = [
  { label: "Industry solutions", to: "/solutions" },
  { label: "Technology services", to: "/services" as NavLink["to"] },
  { label: "Products & platforms", to: "/products" },
  { label: "Pricing", to: "/pricing" },
  { label: "Documentation", to: "/docs" },
  { label: "Support centre", to: "/support" },
];

function Column({
  title,
  links,
}: {
  title: string;
  links: { label: string; to: string; slug?: string }[];
}) {
  return (
    <div>
      <h3 className="eyebrow text-ink-muted">{title}</h3>
      <ul className="mt-4 space-y-2.5">
        {links.map((l) => (
          <li key={l.to}>
            {l.slug ? (
              <Link
                to="/products/$slug"
                params={{ slug: l.slug }}
                className="text-sm text-ink-foreground/80 transition-colors hover:text-ink-foreground"
              >
                {l.label}
              </Link>
            ) : (
              <Link
                to={l.to as NavLink["to"]}
                className="text-sm text-ink-foreground/80 transition-colors hover:text-ink-foreground"
              >
                {l.label}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

const companyLinks: NavLink[] = [
  { label: "About us", to: "/about" },
  { label: "Careers", to: "/careers" },
  { label: "Trust and Security", to: "/trust" },
];

export function SiteFooter({ minimal = false }: { minimal?: boolean }) {
  const { pathname } = useLocation();
  const isHomepage = pathname === "/";
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const platformHost = isPlatformHostname(hostname);
  const tenantBrandQuery = useQuery({
    queryKey: ["tenant-public-brand", hostname],
    queryFn: () =>
      apiRequest<TenantHostBrandResponse>(
        "/website/resolve-host?host=" + encodeURIComponent(hostname),
      ),
    enabled: minimal && !!hostname && !platformHost,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const tenantName = tenantBrandQuery.data?.custom_domain
    ? tenantBrandQuery.data.brand?.name
    : undefined;

  if (minimal) {
    return (
      <footer className="surface-ink border-t border-ink-border">
        <div className="container-page flex flex-col items-center gap-1 py-5 text-center text-xs text-ink-muted">
          <span>© {new Date().getFullYear()} {platformHost ? COMPANY : tenantName || "Client"}</span>
          <span className="font-semibold tracking-wide">Powered by OneCore</span>
        </div>
      </footer>
    );
  }

  return (
    <footer className="surface-ink">
      <div className="container-page grid gap-10 py-16 md:grid-cols-2 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <Logo tone="ink" />
          <p className="mt-4 max-w-xs text-sm text-ink-muted">
            Enterprise software, industry solutions and ICT services that help organisations
            modernise operations, connect systems and make better decisions.
          </p>
        </div>
        <Column
          title="Products & platforms"
          links={offerings.map((o) => ({ label: o.name, to: `/products/${o.slug}`, slug: o.slug }))}
        />
        <Column title="Explore OneCore" links={platform} />
        <Column title="Company" links={companyLinks} />
        <div>
          <h3 className="eyebrow text-ink-muted">Contact</h3>
          <div className="mt-4">
            <PublicContactDetails compact />
          </div>
        </div>
      </div>
      <div className="border-t border-ink-border">
        <div className="container-page flex flex-col gap-2 py-6 text-xs text-ink-muted sm:flex-row sm:justify-between">
          <p>
            © {new Date().getFullYear()} {COMPANY}. All rights reserved.
          </p>
          {!isHomepage ? <p>onecore.co.ke</p> : null}
        </div>
      </div>
    </footer>
  );
}
