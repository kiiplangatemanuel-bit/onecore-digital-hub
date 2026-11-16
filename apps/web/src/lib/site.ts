/**
 * Central route + content registry for the public OneCore website.
 * Every public link (header, footer, search) is derived from here so routes stay in one place.
 * Private areas (customer workspace, administration) are intentionally NOT listed here.
 */
import type { LucideIcon } from "lucide-react";
import { Server, ShieldCheck, Smartphone, BarChart3, Landmark } from "lucide-react";
import type { FileRoutesByTo } from "@/routeTree.gen";

/** Static (non-parameterised) public paths known to the router. */
export type StaticPath = Exclude<keyof FileRoutesByTo, `${string}$${string}`>;

export const SITE_URL = "https://onecore-digital-hub.vercel.app";
export const COMPANY = "OneCore Technologies Ltd";

export type NavLink = { label: string; to: StaticPath; description?: string };

export const primaryNav: NavLink[] = [
  { label: "Home", to: "/" },
  { label: "Products", to: "/products" },
  { label: "Solutions", to: "/solutions" },
  { label: "Pricing", to: "/pricing" },
  { label: "Developers", to: "/developers" },
  { label: "Documentation", to: "/docs" },
  { label: "Support", to: "/support" },
];

export const companyNav: NavLink[] = [
  { label: "About OneCore", to: "/about", description: "Who we are and how we work" },
  { label: "Partners", to: "/partners", description: "Work with us on delivery and integrations" },
  { label: "Careers", to: "/careers", description: "Join the team" },
  { label: "Community", to: "/community", description: "Builders, clients and contributors" },
  { label: "Events", to: "/events", description: "Briefings, workshops and launches" },
  { label: "Trust and Security", to: "/trust", description: "How we protect your systems and data" },
  { label: "System Status", to: "/status", description: "Live platform availability" },
];

export type Offering = {
  slug: string;
  name: string;
  short: string;
  summary: string;
  icon: LucideIcon;
  capabilities: string[];
  outcomes: string[];
};

export const offerings: Offering[] = [
  {
    slug: "infrastructure",
    name: "Cloud & Infrastructure",
    short: "Deployment, hosting and infrastructure management",
    summary:
      "We deploy, host and run your applications on infrastructure that is monitored, backed up and managed by engineers who know your stack.",
    icon: Server,
    capabilities: [
      "Application deployment pipelines",
      "Managed hosting environments",
      "Infrastructure provisioning and configuration",
      "Monitoring, backups and recovery planning",
      "Capacity planning and cost management",
    ],
    outcomes: ["Predictable releases", "Fewer outages", "One accountable operations partner"],
  },
  {
    slug: "security",
    name: "Security",
    short: "Assessments, access controls and infrastructure protection",
    summary:
      "We find weaknesses before attackers do, tighten who can access what, and harden the infrastructure your business depends on.",
    icon: ShieldCheck,
    capabilities: [
      "Security assessments",
      "Access control design and review",
      "Infrastructure hardening and protection",
      "Identity and privileged access practices",
      "Remediation guidance and follow-up",
    ],
    outcomes: ["Clear view of risk", "Least-privilege access", "Hardened systems"],
  },
  {
    slug: "mobile",
    name: "Mobile Applications",
    short: "Android, iOS and cross-platform apps",
    summary:
      "We design and build mobile applications for Android, iOS and cross-platform, connected to the payments and data your customers expect.",
    icon: Smartphone,
    capabilities: [
      "Android applications",
      "iOS applications",
      "Cross-platform applications",
      "Backend and API integration",
      "Release management and app store publishing",
    ],
    outcomes: ["One team from design to release", "Apps that work on real networks", "Maintainable code"],
  },
  {
    slug: "data",
    name: "Data & Analytics",
    short: "Databases, reporting and business intelligence",
    summary:
      "We design databases that hold up under load and turn your operational data into reports and dashboards your leadership can act on.",
    icon: BarChart3,
    capabilities: [
      "Database design and administration",
      "Reporting pipelines",
      "Business intelligence dashboards",
      "Data migration and consolidation",
      "Data quality and governance",
    ],
    outcomes: ["Trusted numbers", "Faster decisions", "Less manual reporting"],
  },
  {
    slug: "fintech",
    name: "Financial Technology & Integrations",
    short: "Payments, statutory and accounting integrations",
    summary:
      "We connect businesses and institutions to the payment rails, tax and statutory systems they must work with — and reconcile the money automatically.",
    icon: Landmark,
    capabilities: [
      "M-Pesa integration and payment reconciliation",
      "Payment collection and settlement",
      "Accounting automation",
      "Multi-currency financial management",
      "Bank integrations",
      "KRA eTIMS integration",
      "SHA integration",
      "Payroll statutory deductions and remittances",
      "Financial reporting and reconciliation",
    ],
    outcomes: ["Automatic reconciliation", "Compliant statutory filings", "Real-time view of cash"],
  },
];

export function getOffering(slug: string) {
  return offerings.find((o) => o.slug === slug);
}

export type Solution = { title: string; audience: string; body: string; uses: string[] };

export const solutions: Solution[] = [
  {
    title: "Collect and reconcile payments",
    audience: "Retail, SACCOs, schools, service businesses",
    body: "Accept M-Pesa and bank payments, match every transaction to an invoice or account, and settle on schedule.",
    uses: ["fintech", "data"],
  },
  {
    title: "Stay compliant with KRA and SHA",
    audience: "Finance and payroll teams",
    body: "Issue eTIMS-compliant invoices, compute statutory deductions and remit them on time from one integrated workflow.",
    uses: ["fintech"],
  },
  {
    title: "Launch a customer mobile app",
    audience: "Businesses going mobile-first",
    body: "Ship an Android, iOS or cross-platform app wired to payments, accounts and your back-office systems.",
    uses: ["mobile", "fintech", "infrastructure"],
  },
  {
    title: "Run reliable production systems",
    audience: "Product and IT teams",
    body: "Move deployments, hosting and monitoring to a managed environment with a team accountable for uptime.",
    uses: ["infrastructure", "security"],
  },
  {
    title: "Reduce security risk",
    audience: "Regulated and growing organisations",
    body: "Assess your exposure, tighten access controls and harden infrastructure with a prioritised remediation plan.",
    uses: ["security"],
  },
  {
    title: "See the business clearly",
    audience: "Leadership and operations",
    body: "Consolidate data from finance, sales and operations into dashboards and reports that update themselves.",
    uses: ["data", "fintech"],
  },
];

/** Public pages indexed by on-site search. Private areas are never included. */
export type SearchEntry = { title: string; to: StaticPath | `/products/${string}`; slug?: string; description: string; keywords: string };

export const searchIndex: SearchEntry[] = [
  { title: "Home", to: "/", description: "OneCore Technologies overview", keywords: "onecore home company" },
  { title: "Products", to: "/products", description: "All OneCore services", keywords: "services products offerings" },
  { title: "Solutions", to: "/solutions", description: "Business problems we solve", keywords: "use cases industries solutions" },
  { title: "Pricing", to: "/pricing", description: "How engagements are priced", keywords: "price cost quote plans" },
  { title: "Developers", to: "/developers", description: "API resources and conventions", keywords: "api developers integration sdk webhooks" },
  { title: "Documentation", to: "/docs", description: "Guides and references", keywords: "docs guides reference documentation" },
  { title: "Support", to: "/support", description: "Help centre and support requests", keywords: "help support ticket contact" },
  { title: "About OneCore", to: "/about", description: "Who we are", keywords: "about company team mission" },
  { title: "Partners", to: "/partners", description: "Partner with OneCore", keywords: "partners resellers alliances" },
  { title: "Careers", to: "/careers", description: "Work at OneCore", keywords: "jobs careers hiring vacancies" },
  { title: "Community", to: "/community", description: "OneCore community", keywords: "community forum builders" },
  { title: "Events", to: "/events", description: "Briefings and workshops", keywords: "events webinars workshops" },
  { title: "Trust and Security", to: "/trust", description: "Security and data protection", keywords: "trust security privacy data protection compliance" },
  { title: "System Status", to: "/status", description: "Platform availability", keywords: "status uptime incidents outage" },
  { title: "Log in", to: "/login", description: "Sign in to your workspace", keywords: "login sign in account" },
  { title: "Create an account", to: "/register", description: "Register your organisation", keywords: "register sign up get started" },
  ...offerings.map((o) => ({
    title: o.name,
    to: `/products/${o.slug}` as const,
    slug: o.slug,
    description: o.short,
    keywords: o.capabilities.join(" ").toLowerCase(),
  })),
];

const normalize = (s: string) => s.toLowerCase().replace(/[^a-z0-9\s]/g, "");

export function searchSite(query: string): SearchEntry[] {
  const terms = normalize(query).split(/\s+/).filter(Boolean);
  if (terms.length === 0) return [];
  return searchIndex
    .map((e) => {
      const hay = normalize(`${e.title} ${e.description} ${e.keywords}`);
      const title = normalize(e.title);
      const score = terms.reduce((s, t) => s + (hay.includes(t) ? 1 : 0) + (title.includes(t) ? 2 : 0), 0);
      return { e, score };
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score)
    .map((r) => r.e);
}

/** Per-page head metadata with canonical URL on the single OneCore domain. */
export function pageHead(opts: { title: string; description: string; path: string; noindex?: boolean }) {
  const title = opts.path === "/" ? opts.title : `${opts.title} — OneCore Technologies`;
  const meta: Array<Record<string, string>> = [
    { title },
    { name: "description", content: opts.description },
    { property: "og:title", content: title },
    { property: "og:description", content: opts.description },
    { property: "og:type", content: "website" },
    { property: "og:url", content: `${SITE_URL}${opts.path}` },
    { name: "twitter:card", content: "summary_large_image" },
    { name: "twitter:title", content: title },
    { name: "twitter:description", content: opts.description },
  ];
  if (opts.noindex) meta.push({ name: "robots", content: "noindex, nofollow" });
  return { meta, links: [{ rel: "canonical", href: `${SITE_URL}${opts.path}` }] };
}
