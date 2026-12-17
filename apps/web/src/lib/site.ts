export const COMPANY = "OneCore Technologies Ltd";
export const CANONICAL_ORIGIN = "https://onecore.co.ke";

export type PublicRoute =
  | "/"
  | "/products"
  | "/solutions"
  | "/pricing"
  | "/search"
  | "/support"
  | "/status"
  | "/developers"
  | "/docs"
  | "/partners"
  | "/trust"
  | "/community"
  | "/events"
  | "/careers"
  | "/about"
  | "/login"
  | "/register"
  | "/forgot-password";

export type NavLink = {
  label: string;
  to: PublicRoute;
  description?: string;
};

export const primaryNav: NavLink[] = [
  { label: "Products", to: "/products" },
  { label: "Solutions", to: "/solutions" },
  { label: "Pricing", to: "/pricing" },
  { label: "Developers", to: "/developers" },
  { label: "Support", to: "/support" },
];

export const companyNav: NavLink[] = [
  {
    label: "About OneCore",
    to: "/about",
    description: "Company identity, mission and architectural principles.",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Tenant isolation, MFA, encryption and audit controls.",
  },
  {
    label: "System Status",
    to: "/status",
    description: "Service health, uptime and maintenance notices.",
  },
  {
    label: "Partners",
    to: "/partners",
    description: "Implementation, hardware and technology partners.",
  },
  {
    label: "Community",
    to: "/community",
    description: "User community, releases and ecosystem stories.",
  },
  {
    label: "Events",
    to: "/events",
    description: "Product briefings, workshops and customer forums.",
  },
  {
    label: "Careers",
    to: "/careers",
    description: "Join the engineering and operations team.",
  },
];

export type Offering = {
  slug: string;
  name: string;
  category: string;
  summary: string;
  description: string;
  features: string[];
};

export const offerings: Offering[] = [
  {
    slug: "finance-accounting",
    name: "Finance & Accounting",
    category: "Core Business OS",
    summary: "Chart of accounts, journals, statements, bank reconciliation, FX and KRA eTIMS.",
    description:
      "Complete double-entry general ledger connected directly to POS, procurement, payroll, billing and M-Pesa settlements.",
    features: [
      "Automated subledger-to-GL posting",
      "Bank statement import & reconciliation",
      "KRA eTIMS tax & statutory compliance",
      "Multi-currency FX & fiscal period locks",
    ],
  },
  {
    slug: "sales-customer-operations",
    name: "CRM, POS & Commerce",
    category: "Revenue Operations",
    summary: "Customer lifecycle, quotes, sales orders, retail POS, loyalty and online billing.",
    description:
      "Unify field sales, quotations, omnichannel checkout, shift cash controls and customer communications.",
    features: [
      "Quotes, orders & automated invoicing",
      "Offline-capable POS & peripheral bridge",
      "M-Pesa STK push & till reconciliation",
      "Consented customer campaigns",
    ],
  },
  {
    slug: "inventory-procurement",
    name: "Inventory & Procurement",
    category: "Supply Chain",
    summary: "Requisitions, RFQs, purchase orders, goods receiving, warehouses and landed costs.",
    description:
      "Track multi-branch stock balances, batch expiry, supplier invoices and automated cost allocations.",
    features: [
      "Multi-warehouse stock & batch expiry",
      "Approval-gated requisitions & POs",
      "Goods receipt inspection & GRN",
      "Landed cost & supplier payables bridge",
    ],
  },
  {
    slug: "hr-payroll",
    name: "HR & Payroll",
    category: "Workforce",
    summary: "Employee lifecycle, leave, attendance, Kenya statutory payroll and payslip delivery.",
    description:
      "Manage recruitment, onboarding, attendance and maker-checker payroll runs with statutory remittances.",
    features: [
      "PAYE, SHIF, NSSF & Housing Levy rules",
      "Maker-checker payroll approvals",
      "Encrypted payslip email delivery",
      "Leave ledger & attendance tracking",
    ],
  },
  {
    slug: "education-management",
    name: "Education & Campus",
    category: "Industry OS",
    summary: "Admissions, academics, examinations, transcripts, student fees and clearance.",
    description:
      "End-to-end campus operations for schools, colleges and universities integrated with finance and M-Pesa.",
    features: [
      "Student lifecycle & curriculum units",
      "Examinations & transcript integrity",
      "Fee structures & M-Pesa fee intents",
      "Finance clearance & academic progression",
    ],
  },
  {
    slug: "healthcare-operations",
    name: "Hospital, Pharmacy & Lab",
    category: "Industry OS",
    summary: "Patient encounters, admissions, dispensing, lab custody, PHI privacy and SHA.",
    description:
      "Clinical, pharmacy and laboratory operations built with strict privacy controls and patient billing.",
    features: [
      "Encrypted PHI & encounter audit trails",
      "Pharmacy batch dispensing & expiry",
      "Lab orders & specimen chain of custody",
      "SHA & patient invoice settlement",
    ],
  },
  {
    slug: "sacco-microfinance",
    name: "SACCO & Microfinance",
    category: "Financial Services",
    summary: "Member KYC, savings ledgers, loan origination, guarantor workflows and repayments.",
    description:
      "Governed member savings and credit operations with M-Pesa collections and general ledger posting.",
    features: [
      "Encrypted KYC & member registries",
      "Loan origination, collateral & guarantors",
      "Installment schedules & repayments",
      "Automated SACCO-to-GL reconciliation",
    ],
  },
];

export function getOffering(slug: string): Offering | undefined {
  return offerings.find((item) => item.slug === slug);
}

export function pageHead(options: { title: string; description: string; path: string }) {
  const canonicalUrl = `${CANONICAL_ORIGIN}${options.path.startsWith("/") ? options.path : `/${options.path}`}`;
  return {
    title: `${options.title} — OneCore`,
    description: options.description,
    canonicalUrl,
  };
}
