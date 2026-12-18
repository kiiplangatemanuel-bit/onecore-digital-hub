import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { COMPANY, offerings, type NavLink } from "@/lib/site";
import { PublicContactDetails } from "./PublicContactDetails";
import { isPlatformHostname, type TenantHostBrandResponse } from "@/lib/tenant-branding";

const quickLinks: NavLink[] = [
  { label: "About OneCore", to: "/about" },
  { label: "Our Products", to: "/products" },
  { label: "Our Solutions", to: "/solutions" },
  { label: "Technology Services", to: "/services" as NavLink["to"] },
  { label: "Careers", to: "/careers" },
  { label: "Trust & Security", to: "/trust" },
];

const solutionLinks: NavLink[] = [
  { label: "Industry solutions", to: "/solutions" },
  { label: "Technology services", to: "/services" as NavLink["to"] },
  { label: "Products & platforms", to: "/products" },
];

function FooterGroup({
  title,
  links,
}: {
  title: string;
  links: { label: string; to: string; slug?: string }[];
}) {
  return (
    <section className="flex w-full flex-col items-center justify-center text-center">
      <h3 className="text-base font-semibold text-white">{title}</h3>
      <ul className="mt-5 flex flex-col items-center gap-3">
        {links.map((link) => (
          <li key={link.to} className="max-w-full">
            {link.slug ? (
              <Link
                to="/products/$slug"
                params={{ slug: link.slug }}
                className="block max-w-[min(82vw,22rem)] truncate text-sm text-slate-300 transition-colors hover:text-white"
              >
                {link.label}
              </Link>
            ) : (
              <Link
                to={link.to as NavLink["to"]}
                className="block text-sm text-slate-300 transition-colors hover:text-white"
              >
                {link.label}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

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
      <footer className="bg-[#1b2d3b] border-t border-white/10">
        <div className="container-page flex flex-col items-center gap-1 py-5 text-center text-xs text-slate-300">
          <span>© {new Date().getFullYear()} {platformHost ? COMPANY : tenantName || "Client"}</span>
          <span className="font-semibold tracking-wide">Powered by OneCore</span>
        </div>
      </footer>
    );
  }

  return (
    <footer className="!bg-[#1b2d3b] bg-none text-white [&_*]:text-center">
      <div className="mx-auto flex w-full max-w-5xl flex-col items-center justify-center gap-12 px-5 py-14 text-center">
        <FooterGroup title="Quick Links" links={quickLinks} />
        <FooterGroup title="Our Solutions" links={solutionLinks} />
        <FooterGroup
          title="Our Products"
          links={offerings.slice(0, 6).map((item) => ({
            label: item.name,
            to: `/products/${item.slug}`,
            slug: item.slug,
          }))}
        />
        <section className="flex w-full flex-col items-center text-center">
          <h3 className="text-base font-semibold text-white">Contact Us</h3>
          <div className="mt-5 flex w-full justify-center text-center text-sm text-slate-300 [&>div]:!mx-auto [&>div]:!flex [&>div]:!w-full [&>div]:!flex-col [&>div]:!items-center [&_a]:!justify-center [&_li]:!flex-col [&_li]:!items-center">
            <PublicContactDetails compact />
          </div>
        </section>
      </div>
      <div className="border-t border-white/10">
        <div className="container-page flex flex-col items-center gap-5 py-8 text-center text-xs text-slate-300">
          <p>© {new Date().getFullYear()} {COMPANY}. All rights reserved.</p>
          <Link to="/careers" className="font-semibold text-slate-300 transition-colors hover:text-white">
            Careers
          </Link>
        </div>
      </div>
    </footer>
  );
}
