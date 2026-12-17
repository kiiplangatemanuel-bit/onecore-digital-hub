export const COMPANY = "OneCore";
export const CANONICAL_ORIGIN = "https://onecore.co.ke";

export type PublicRoutePath =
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
  | "/register"
  | "/privacy"
  | "/terms";

export type NavLink = {
  label: string;
  to: PublicRoutePath;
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
    description: "Our unified platform architecture and engineering standards.",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Tenant isolation, MFA, audit trails and compliance controls.",
  },
  {
    label: "Partners",
    to: "/partners",
    description: "Implementation partners and developer ecosystem programmes.",
  },
  {
    label: "Community",
    to: "/community",
    description: "Customer stories, forums and operational playbooks.",
  },
  {
    label: "Events",
    to: "/events",
    description: "Product briefings, workshops and implementation clinics.",
  },
  {
    label: "Careers",
    to: "/careers",
    description: "Open engineering, product and customer delivery roles.",
  },
];

export type Offering = {
  slug: string;
  name: string;
  category: string;
  summary: string;
  highlights: string[];
};

export const offerings: Offering[] = [
  {
    slug: "finance-accounting",
    name: "Finance & Accounting",
    category: "Financial Core",
    summary:
      "Chart of accounts, double-entry journals, statements, bank reconciliation, KRA eTIMS tax compliance and multi-branch controls.",
    highlights: [
      "Automated GL posting from POS, payroll, procurement and SACCO modules",
      "Maker/checker journal approvals, reversals and immutable audit trails",
      "Trial balance, income statement, balance sheet and statutory remittances",
    ],
  },
  {
    slug: "commerce-pos",
    name: "Commerce & Point of Sale",
    category: "Retail & Hospitality",
    summary:
      "Multi-branch tills, shift cash controls, offline sync, M-Pesa STK/till reconciliation, inventory costing and procurement.",
    highlights: [
      "Real-time stock deduction across retail, pharmacy and restaurant branches",
      "M-Pesa payment intent verification and settlement matching",
      "Hardware peripheral bridge for thermal receipts and cash drawers",
    ],
  },
  {
    slug: "hr-payroll",
    name: "HR & Payroll",
    category: "People Operations",
    summary:
      "Employee lifecycle, attendance, leave ledger, Kenya 2026 statutory payroll calculations, payslips and bank payment batches.",
    highlights: [
      "PAYE, SHIF, NSSF, Housing Levy and custom deductions calculated automatically",
      "Maker/checker payroll approvals and encrypted payslip email delivery",
      "Recruitment interviews, onboarding checklists and department operations",
    ],
  },
  {
    slug: "sacco-finance",
    name: "SACCO & Microfinance",
    category: "Cooperative Finance",
    summary:
      "Member KYC, savings ledgers, loan origination, guarantor workflows, disbursement and M-Pesa repayment reconciliation.",
    highlights: [
      "Encrypted KYC storage with branch-isolated member access",
      "Configurable loan products, interest schedules and arrears tracking",
      "Direct general ledger mapping for every disbursement and repayment",
    ],
  },
  {
    slug: "education-suite",
    name: "Education Suite",
    category: "Schools & Universities",
    summary:
      "Admissions, student lifecycle, curriculum, attendance, examinations, transcripts and integrated student fee billing.",
    highlights: [
      "Academic calendars, unit registration, exam moderation and transcript integrity",
      "M-Pesa fee collection with automated student account clearance",
      "Parent, student and faculty portal workflows on one shared identity",
    ],
  },
  {
    slug: "healthcare-ops",
    name: "Hospital, Pharmacy & Lab",
    category: "Clinical Operations",
    summary:
      "Patient encounters, admissions, privacy-hardened clinical records, pharmacy dispensing and laboratory custody workflows.",
    highlights: [
      "Encrypted PHI with strict role and consent boundary enforcement",
      "Prescription-to-pharmacy batch dispensing and expiry alerts",
      "Encounter billing bridged to accounting and SHA/insurer claims",
    ],
  },
];

export function getOffering(slug: string): Offering | undefined {
  return offerings.find((item) => item.slug === slug);
}

export function pageHead(title: string, description?: string, path = "/") {
  if (typeof document === "undefined") return;
  const fullTitle = title.includes(COMPANY) ? title : `${title} — ${COMPANY}`;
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
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  canonical.href = `${CANONICAL_ORIGIN}${normalizedPath}`;
}
