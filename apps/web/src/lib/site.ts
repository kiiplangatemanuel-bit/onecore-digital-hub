export const COMPANY = "OneCore Digital Hub";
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
  | "/careers"
  | "/partners"
  | "/trust"
  | "/community"
  | "/events"
  | "/login"
  | "/register";

export type NavLink = {
  label: string;
  to: PublicRoutePath;
  description?: string;
};

export const primaryNav: NavLink[] = [
  { label: "Products", to: "/products" },
  { label: "Solutions", to: "/solutions" },
  { label: "Pricing", to: "/pricing" },
  { label: "Support", to: "/support" },
];

export const companyNav: NavLink[] = [
  {
    label: "About OneCore",
    to: "/about",
    description: "Unified business, industry, finance and governance infrastructure.",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Multi-tenant isolation, MFA, encryption and audit controls.",
  },
  {
    label: "Partners",
    to: "/partners",
    description: "Implementation, hardware and technology partner programme.",
  },
  {
    label: "Community",
    to: "/community",
    description: "Release notes, practitioner discussions and product updates.",
  },
  {
    label: "Events",
    to: "/events",
    description: "Workshops, product briefings and customer training sessions.",
  },
  {
    label: "Careers",
    to: "/careers",
    description: "Open engineering, product and customer operations roles.",
  },
];

export type Offering = {
  slug: string;
  name: string;
  category: string;
  summary: string;
  description: string;
  capabilities: string[];
};

export const offerings: Offering[] = [
  {
    slug: "finance-accounting",
    name: "Finance & Accounting",
    category: "Core ERP",
    summary: "General ledger, journals, statements, bank reconciliation and KRA eTIMS tax.",
    description:
      "Multi-branch chart of accounts, maker-checker journal approvals, trial balance, automated bank statement reconciliation and statutory tax workflows.",
    capabilities: [
      "Chart of accounts & multi-branch ledgers",
      "Maker-checker journal approvals & reversals",
      "KRA eTIMS OSCU invoice signing & tax reports",
      "Bank & M-Pesa settlement reconciliation",
    ],
  },
  {
    slug: "commerce-pos",
    name: "POS & Inventory",
    category: "Retail & Supply",
    summary: "Point of sale, shifts, procurement, stock batches and supplier payables.",
    description:
      "Branch-scoped tills, offline-resilient POS checkout, goods receiving notes, landed cost allocation and real-time stock movements posted straight to accounting.",
    capabilities: [
      "Shift & cash drawer controls",
      "Procurement requisitions, POs & GRN inspection",
      "Batch expiry & landed cost accounting",
      "M-Pesa STK & card terminal integration",
    ],
  },
  {
    slug: "hr-payroll",
    name: "HR & Payroll",
    category: "Workforce",
    summary: "Employee lifecycle, attendance, leave ledger, statutory payroll and payslips.",
    description:
      "Recruitment interviews, onboarding tasks, attendance tracking, statutory payroll computation, maker-checker pay runs and encrypted payslip delivery.",
    capabilities: [
      "Recruitment, interviews & onboarding",
      "Attendance & leave entitlement ledger",
      "Kenya statutory deductions & remittances",
      "Maker-checker payroll batches & GL posting",
    ],
  },
  {
    slug: "sacco-finance",
    name: "SACCO & Microfinance",
    category: "Financial Services",
    summary: "Member KYC, savings ledgers, loan origination, schedules and repayments.",
    description:
      "Encrypted member KYC records, share capital and deposit ledgers, loan underwriting, disbursements, repayment schedules and M-Pesa collections.",
    capabilities: [
      "Member KYC & encrypted identity vault",
      "Savings, deposits & dividend accounting",
      "Loan origination, guarantors & approvals",
      "Automated repayment posting to GL",
    ],
  },
  {
    slug: "education-suite",
    name: "Education & Campus",
    category: "Institutions",
    summary: "Admissions, academics, examinations, transcripts and student fee billing.",
    description:
      "Unified school and university operations covering admissions, curriculum units, exam moderation, verified transcripts and fee clearance workflows.",
    capabilities: [
      "Admissions & student lifecycle records",
      "Curriculum, attendance & exam grading",
      "Fee structures, invoices & M-Pesa collections",
      "Finance clearance & transcript integrity",
    ],
  },
  {
    slug: "healthcare-ops",
    name: "Hospital, Pharmacy & Lab",
    category: "Healthcare",
    summary: "Patient encounters, clinical privacy, dispensing and laboratory custody.",
    description:
      "HIPAA-grade clinical privacy controls, patient admissions, pharmacy batch dispensing with expiry tracking, lab test custody and SHA/patient billing.",
    capabilities: [
      "Patient registration & encounter records",
      "Field-level clinical PHI encryption",
      "Pharmacy dispensing & batch traceability",
      "Laboratory orders, samples & validation",
    ],
  },
];

export function getOffering(slug: string): Offering | undefined {
  return offerings.find((item) => item.slug === slug);
}

export function pageHead(title: string, description: string, path = "/") {
  const fullTitle = title.includes("OneCore") ? title : `${title} — OneCore`;
  const canonicalUrl = `${CANONICAL_ORIGIN}${path.startsWith("/") ? path : `/${path}`}`;
  return {
    title: fullTitle,
    description,
    canonicalUrl,
  };
}
