export const COMPANY = "OneCore";
export const CANONICAL_ORIGIN = "https://onecore.co.ke";

export type NavLink = {
  label: string;
  to:
    | "/"
    | "/products"
    | "/solutions"
    | "/pricing"
    | "/docs"
    | "/search"
    | "/support"
    | "/about"
    | "/trust"
    | "/partners"
    | "/community"
    | "/events"
    | "/careers"
    | "/login"
    | "/register";
  description?: string;
};

export const primaryNav: NavLink[] = [
  { label: "Products", to: "/products" },
  { label: "Solutions", to: "/solutions" },
  { label: "Pricing", to: "/pricing" },
  { label: "Docs", to: "/docs" },
  { label: "Support", to: "/support" },
];

export const companyNav: NavLink[] = [
  {
    label: "About OneCore",
    to: "/about",
    description: "Company principles, engineering governance and platform mission.",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Tenant isolation, MFA, audit immutability and compliance posture.",
  },
  {
    label: "Partners",
    to: "/partners",
    description: "Implementation, integration, referral and technology partners.",
  },
  {
    label: "Community",
    to: "/community",
    description: "User community, release notes and product discussions.",
  },
  {
    label: "Events",
    to: "/events",
    description: "Workshops, executive briefings and technical webinars.",
  },
  {
    label: "Careers",
    to: "/careers",
    description: "Open engineering, operations and delivery roles.",
  },
];

export type Offering = {
  slug: string;
  name: string;
  category: string;
  summary: string;
  description: string;
  highlights: string[];
  modules: string[];
};

export const offerings: Offering[] = [
  {
    slug: "finance-accounting",
    name: "Finance & Accounting",
    category: "Core ERP",
    summary: "General ledger, statements, tax, reconciliations and multi-branch controls.",
    description:
      "Complete double-entry general ledger, chart of accounts, budgets, fixed assets, bank reconciliation, KRA eTIMS tax compliance and automated posting from operations.",
    highlights: [
      "Double-entry general ledger with maker-checker approvals",
      "Bank statement matching, M-Pesa settlement reconciliation and FX revaluation",
      "Automated posting from approved institutional and business workflows",
    ],
    modules: ["finance", "billing", "reports"],
  },
  {
    slug: "commerce-pos",
    name: "Commerce, POS & Inventory",
    category: "Retail & Supply Chain",
    summary: "Multi-warehouse stock, procurement workflows, tills, shifts and fiscal receipts.",
    description:
      "Unified point of sale, offline-ready shift cash controls, supplier requisitions, purchase orders, goods receiving, landed costs and batch inventory traceability.",
    highlights: [
      "Multi-warehouse stock transfers, reservations and expiry alerts",
      "Shift-based POS tills with card terminal and M-Pesa payment intents",
      "Three-way procurement matching from requisition to supplier payable",
    ],
    modules: ["pos", "inventory", "procurement", "crm"],
  },
  {
    slug: "hr-payroll",
    name: "HR & Payroll",
    category: "People & Workforce",
    summary: "Workforce lifecycle, attendance, statutory payroll and bank payment batches.",
    description:
      "End-to-end employee records, recruitment, onboarding, attendance, leave entitlement ledgers, statutory deductions, payslips and approved payroll disbursement.",
    highlights: [
      "2026 Kenya statutory payroll rules and automated remittance schedules",
      "Maker-checker payroll review and encrypted payslip email delivery",
      "Direct general ledger posting for salaries, taxes and deductions",
    ],
    modules: ["hr", "workflows", "documents"],
  },
  {
    slug: "sacco-finance",
    name: "SACCO & Microfinance",
    category: "Financial Institutions",
    summary: "Member KYC, savings ledgers, loan origination, disbursements and collections.",
    description:
      "Purpose-built cooperative and microfinance core covering encrypted KYC, share capital, deposits, loan underwriting, repayment schedules and M-Pesa collections.",
    highlights: [
      "Member KYC verification and branch-isolated savings ledgers",
      "Configurable loan products, guarantor checks and approval workflows",
      "Automated loan disbursement and repayment posting to the general ledger",
    ],
    modules: ["sacco", "finance", "documents"],
  },
  {
    slug: "education-suite",
    name: "OneCore Education",
    category: "Education",
    summary: "Connected school, college and university administration across admissions, learner records, academics, examinations and student finance.",
    description:
      "A configurable education management platform for schools, colleges, TVET institutions and universities. Institution-specific workflows are enabled only after configuration and acceptance validation.",
    highlights: [
      "Admissions, learner lifecycle, attendance and parent/student workflows",
      "University examination grading, transcript integrity and finance clearance",
      "Fee structures with M-Pesa collection intents and automated receipts",
    ],
    modules: ["school", "education", "finance"],
  },
  {
    slug: "healthcare-ops",
    name: "Hospital, Pharmacy & Lab",
    category: "Healthcare",
    summary: "Encounters, clinical workflows, pharmacy dispensing, lab custody and billing.",
    description:
      "Privacy-hardened hospital, pharmacy and laboratory operations with encrypted clinical records, specimen chain of custody, batch dispensing and patient billing.",
    highlights: [
      "Patient encounters, admissions and encrypted PHI access controls",
      "Pharmacy batch dispensing with stock decrement and expiry tracking",
      "Laboratory test orders, sample custody and validated diagnostic results",
    ],
    modules: ["hospital", "pharmacy", "laboratory"],
  },
];

// Public launch portfolio: Education is the only industry-specific product promoted
// until it completes its release acceptance. Shared operational capabilities remain discoverable.
export const publicOfferings = offerings
  .filter((item) =>
    ["education-suite", "finance-accounting", "commerce-pos", "hr-payroll"].includes(item.slug),
  )
  .sort(
    (a, b) =>
      ["education-suite", "finance-accounting", "commerce-pos", "hr-payroll"].indexOf(a.slug) -
      ["education-suite", "finance-accounting", "commerce-pos", "hr-payroll"].indexOf(b.slug),
  );

export function getOffering(slug: string): Offering | undefined {
  return publicOfferings.find((item) => item.slug === slug);
}

export const publicSearchEntries = [
  ...primaryNav.map((item) => ({
    title: item.label,
    description: "OneCore platform section",
    to: item.to,
  })),
  ...companyNav.map((item) => ({
    title: item.label,
    description: item.description ?? "OneCore company information",
    to: item.to,
  })),
  ...publicOfferings.map((item) => ({
    title: item.name,
    description: item.summary,
    to: `/products/${item.slug}`,
  })),
];

export function pageHead(title: string, description?: string, path = "/") {
  const fullTitle = title.includes("OneCore") ? title : `${title} — OneCore`;
  const canonicalUrl = `${CANONICAL_ORIGIN}${path.startsWith("/") ? path : `/${path}`}`;
  if (typeof document !== "undefined") {
    document.title = fullTitle;
    if (description) {
      let meta = document.querySelector('meta[name="description"]') as HTMLMetaElement | null;
      if (!meta) {
        meta = document.createElement("meta");
        meta.name = "description";
        document.head.appendChild(meta);
      }
      meta.content = description;
    }
    let canonical = document.querySelector('link[rel="canonical"]') as HTMLLinkElement | null;
    if (!canonical) {
      canonical = document.createElement("link");
      canonical.rel = "canonical";
      document.head.appendChild(canonical);
    }
    canonical.href = canonicalUrl;
  }
  return { title: fullTitle, description, canonicalUrl };
}
