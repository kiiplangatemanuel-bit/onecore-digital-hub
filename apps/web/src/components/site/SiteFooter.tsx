import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { COMPANY, offerings, type NavLink } from "@/lib/site";
import { Logo } from "./Logo";
import { PublicContactDetails } from "./PublicContactDetails";
import { isPlatformHostname, type TenantHostBrandResponse } from "@/lib/tenant-branding";

const quickLinks: NavLink[] = [
  { label: "Home", to: "/" },
  { label: "About OneCore", to: "/about" },
  { label: "Careers", to: "/careers" },
  { label: "Trust & Security", to: "/trust" },
  { label: "Contact", to: "/support" },
];

const solutionLinks: NavLink[] = [
  { label: "Industry solutions", to: "/solutions" },
  { label: "Technology services", to: "/services" as NavLink["to"] },
  { label: "Products & platforms", to: "/products" },
]; 

function Column({
  title,
  links,
}: {
  title: string;
  links: { label: string; to: string; slug?: string }[];
}) {
  return (
    <div className="flex w-full flex-col items-center text-center">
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
  { label: "About OneCore", to: "/about" },
  { label: "Careers", to: "/careers" },
  { label: "Trust & Security", to: "/trust" },
];

export function SiteFooter({ minimal = false }: { minimal?: boolean }) {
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
      <div className="container-page grid justify-items-center gap-9 py-12 text-center sm:grid-cols-2 lg:grid-cols-4">
        <Column title="Quick links" links={quickLinks} />
        <Column title="Solutions" links={solutionLinks} />
        <Column
          title="Products"
          links={offerings.slice(0, 6).map((o) => ({ label: o.name, to: `/products/${o.slug}`, slug: o.slug }))}
        />
        <div className="flex w-full flex-col items-center text-center">
          <h3 className="eyebrow text-ink-muted">Contact OneCore</h3>
          <div className="mt-4 flex w-full justify-center text-center [&>div]:flex [&>div]:flex-col [&>div]:items-center [&_a]:justify-center [&_li]:flex-col [&_li]:items-center">
            <PublicContactDetails compact />
          </div>
        </div>
      </div>
      <div className="border-t border-ink-border">
        <div className="container-page flex flex-col items-center gap-2 py-6 text-center text-xs text-ink-muted">
          <p>
            © {new Date().getFullYear()} {COMPANY}. All rights reserved.
          </p>
        </div>
      </div>
    </footer>
  );
}
