import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { isApiConfigured, publicApiRequest } from "@/lib/api";
import { COMPANY, offerings, type NavLink } from "@/lib/site";
import { PublicContactDetails } from "./PublicContactDetails";

const exploreLinks = [
  { label: "Industry solutions", to: "/solutions" },
  { label: "Technology services", to: "/services" },
  { label: "Products & platforms", to: "/products" },
  { label: "Pricing", to: "/pricing" },
  { label: "Documentation", to: "/documentation" },
  { label: "Support centre", to: "/support" },
];

const companyLinks = [
  { label: "About OneCore", to: "/about" },
  { label: "Insights", to: "/insights" },
  { label: "Careers", to: "/careers" },
  { label: "Trust & Security", to: "/trust" },
];

function FooterSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex w-full flex-col items-center justify-center text-center">
      <h3 className="text-sm font-bold uppercase tracking-[0.12em] text-orange-400">{title}</h3>
      <div className="mt-5 flex w-full flex-col items-center justify-center gap-3 text-center">
        {children}
      </div>
    </section>
  );
}

function FooterLinks({ links }: { links: { label: string; to: string; slug?: string }[] }) {
  return (
    <ul className="flex w-full flex-col items-center justify-center gap-3 text-center">
      {links.map((item) => (
        <li key={item.label} className="w-full text-center">
          {item.slug ? (
            <Link
              to="/products/$slug"
              params={{ slug: item.slug }}
              className="inline-block max-w-full text-center text-sm text-slate-300 transition-colors hover:text-white"
            >
              {item.label}
            </Link>
          ) : (
            <Link
              to={item.to as NavLink["to"]}
              className="inline-block max-w-full text-center text-sm text-slate-300 transition-colors hover:text-white"
            >
              {item.label}
            </Link>
          )}
        </li>
      ))}
    </ul>
  );
}

function FooterCopyright() {
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["onecore-public-contact"],
    queryFn: () => publicApiRequest<{ copyright_text?: string; copyright_year_mode?: "automatic" | "fixed"; copyright_year?: number | null; powered_by_text?: string }>("/public-site/profile"),
    enabled: configured,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
  const settings = query.data;
  const year = settings?.copyright_year_mode === "fixed" && settings.copyright_year
    ? settings.copyright_year : new Date().getFullYear();
  const statement = settings?.copyright_text || "All rights reserved.";
  const poweredBy = settings?.powered_by_text || "Powered by OneCore";
  return <><span>© {year} {COMPANY}. {statement}</span><span className="font-semibold tracking-wide">{poweredBy}</span></>;
}

export function SiteFooter({ minimal = false }: { minimal?: boolean }) {
  if (minimal) {
    return (
      <footer data-onecore-public-footer="true" className="border-t border-white/10 bg-[#1b2d3b]">
        <div className="container-page flex flex-col items-center gap-1 py-5 text-center text-xs text-slate-300">
          <FooterCopyright />
        </div>
      </footer>
    );
  }

  return (
    <footer data-onecore-public-footer="true" className="w-full bg-[#1b2d3b] text-white">
      <div className="mx-auto flex w-full max-w-5xl flex-col items-center justify-center gap-12 px-5 py-14 text-center">
        <section className="flex w-full flex-col items-center justify-center text-center">
          <div className="text-2xl font-bold tracking-tight text-white">
            One<span className="text-orange-400">Core</span>
          </div>
          <p className="mx-auto mt-5 w-full max-w-2xl text-center text-sm leading-7 text-slate-300">
            Enterprise software, industry solutions and ICT services that help organisations modernise
            operations, connect systems and make better decisions.
          </p>
        </section>

        <FooterSection title="Products & platforms">
          <FooterLinks links={offerings.map((item) => ({
            label: item.name,
            to: `/products/${item.slug}`,
            slug: item.slug,
          }))} />
        </FooterSection>

        <FooterSection title="Explore OneCore">
          <FooterLinks links={exploreLinks} />
        </FooterSection>

        <FooterSection title="Company">
          <FooterLinks links={companyLinks} />
        </FooterSection>

        <FooterSection title="Contact">
          <div className="flex w-full flex-col items-center justify-center text-center text-sm text-slate-300 [&>div]:!mx-auto [&>div]:!flex [&>div]:!w-full [&>div]:!flex-col [&>div]:!items-center [&_a]:!justify-center [&_li]:!flex-col [&_li]:!items-center [&_*]:!text-center">
            <PublicContactDetails compact />
          </div>
        </FooterSection>
      </div>
      <div className="border-t border-white/10">
        <div className="container-page flex flex-col items-center justify-center py-8 text-center text-xs text-slate-300">
          <FooterCopyright />
        </div>
      </div>
    </footer>
  );
}
