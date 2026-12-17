export const COMPANY = "OneCore Technologies Ltd";
export const CANONICAL_ORIGIN = "https://onecore.co.ke";

export type NavPath =
  | "/"
  | "/products"
  | "/solutions"
  | "/pricing"
  | "/developers"
  | "/docs"
  | "/support"
  | "/about"
  | "/partners"
  | "/trust"
  | "/community"
  | "/events"
  | "/careers"
  | "/status"
  | "/search"
  | "/login"
  | "/register";

export type NavLink = {
  label: string;
  to: NavPath;
  description?: string;
};

export const primaryNav: NavLink[] = [
  { label: "Products", to: "/products" },
  { label: "Solutions", to: "/solutions" },
  { label: "Pricing", to: "/pricing" },
  { label: "Developers", to: "/developers" },
  { label: "Docs", to: "/docs" },
  { label: "Support", to: "/support" },
];

export const companyNav: (NavLink & { description: string })[] = [
  {
    label: "About",
    to: "/about",
    description: "Our unified platform architecture and mission.",
  },
  {
    label: "Partners",
    to: "/partners",
    description: "Implementation, channel and technology partner programme.",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Tenant isolation, MFA, encryption and audit controls.",
  },
  {
    label: "System Status",
    to: "/status",
    description: "Live service availability and maintenance notices.",
  },
  {
    label: "Community",
    to: "/community",
    description: "Practitioner forums, guides and customer stories.",
  },
  {
    label: "Events",
    to: "/events",
    description: "Workshops, product briefings and release webinars.",
  },
  {
    label: "Careers",
    to: "/careers",
    description: "Open engineering, product and operations roles.",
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
    category: "Core Operations",
    summary:
      "General ledger, invoicing, bank reconciliation, statutory tax and financial statements.",
    description:
      "Double-entry general ledger, multi-currency journals, maker-checker invoice approvals, automated bank statement matching, fixed assets, budgets and KRA eTIMS tax compliance.",
    features: [
      "Chart of accounts & automated sub-ledger posting",
      "Bank statement reconciliation & FX revaluation",
      "KRA eTIMS statutory compliance & audit trail",
    ],
  },
  {
    slug: "crm-sales",
    name: "CRM & Revenue",
    category: "Growth",
    summary: "Contacts, pipeline stages, quotes, sales orders, campaigns and forecasting.",
    description:
      "Unify customer lifecycle management with quotes, sales orders, consent-aware campaign delivery, attribution and direct conversion into accounting invoices.",
    features: [
      "Lead-to-order pipeline & quote management",
      "Consent-tracked email & messaging campaigns",
      "Revenue forecasting & invoice attribution",
    ],
  },
  {
    slug: "hr-payroll",
    name: "HR & Payroll",
    category: "Workforce",
    summary: "Employee lifecycle, attendance, statutory payroll calculations and payslips.",
    description:
      "Manage recruitment, onboarding, leave ledgers, attendance, statutory payroll deductions, maker-checker payroll approvals, payment batches and encrypted payslip delivery.",
    features: [
      "Kenya statutory payroll & remittance schedules",
      "Leave entitlement ledger & self-service payslips",
      "Maker-checker payroll runs & GL posting",
    ],
  },
  {
    slug: "inventory-procurement",
    name: "Inventory & Procurement",
    category: "Supply Chain",
    summary: "Warehouses, stock batches, requisitions, purchase orders and goods receiving.",
    description:
      "Track multi-branch stock levels, batch expiry, landed cost allocations, approval-driven requisitions, RFQs, purchase orders, GRNs and supplier payables.",
    features: [
      "Multi-warehouse & batch expiry traceability",
      "Requisitions, RFQs & 3-way PO/GRN matching",
      "Automated inventory cost accounting",
    ],
  },
  {
    slug: "pos-retail",
    name: "Point of Sale",
    category: "Commerce",
    summary: "Shifts, tills, offline-resilient checkout, loyalty, M-Pesa and card terminals.",
    description:
      "Run multi-branch retail and hospitality checkout with shift cash controls, M-Pesa STK Push and reconciliation, card terminal bridge integration and instant stock sync.",
    features: [
      "Shift cash reconciliation & return controls",
      "M-Pesa STK Push & settlement matching",
      "Hardware peripheral bridge & offline resilience",
    ],
  },
  {
    slug: "industry-suites",
    name: "Industry Suites",
    category: "Vertical Operations",
    summary: "Schools, hospitals, pharmacy, lab, SACCOs, property, hotels and restaurants.",
    description:
      "Purpose-built operational modules sharing the same identity, permissions, documents and accounting core across education, healthcare, microfinance, hospitality and real estate.",
    features: [
      "Education academics, exams, fees & transcripts",
      "Hospital clinical workflows, pharmacy & lab custody",
      "SACCO KYC, savings ledger & loan lifecycle",
    ],
  },
];

export function getOffering(slug: string): Offering | undefined {
  return offerings.find((item) => item.slug === slug);
}

export function pageHead({
  title,
  description,
  path = "/",
}: {
  title: string;
  description: string;
  path?: string;
}) {
  const canonicalPath = path.startsWith("/") ? path : `/${path}`;
  return {
    title: title.includes("OneCore") ? title : `${title} — OneCore`,
    description,
    canonicalUrl: `${CANONICAL_ORIGIN}${canonicalPath}`,
  };
}
