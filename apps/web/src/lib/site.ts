export const COMPANY = "OneCore Technologies Ltd";

export type NavLink = {
  label: string;
  to:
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
    | "/status"
    | "/community"
    | "/careers"
    | "/search"
    | "/login"
    | "/register";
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

export const companyNav: NavLink[] = [
  {
    label: "About OneCore",
    to: "/about",
    description: "Our unified platform architecture and engineering mission.",
  },
  {
    label: "Partners",
    to: "/partners",
    description: "Reseller, implementation and technology partner ecosystem.",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Tenant isolation, MFA, audit trails and compliance controls.",
  },
  {
    label: "System Status",
    to: "/status",
    description: "Service health, maintenance schedule and incident transparency.",
  },
  {
    label: "Community",
    to: "/community",
    description: "Customer discussions, guides and upcoming events.",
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
  capabilities: string[];
};

export const offerings: Offering[] = [
  {
    slug: "business-os",
    name: "Business OS",
    category: "Core Operations",
    summary: "Accounting, CRM, billing, procurement, inventory and HR on one shared ledger.",
    description:
      "Run daily business operations with unified customer records, invoicing, tax compliance, payroll and general ledger posting.",
    capabilities: [
      "Chart of accounts, journals, statements and bank reconciliation",
      "CRM pipeline, quotes, sales orders and campaigns",
      "Inventory, warehouses, requisitions and purchase orders",
      "HR, attendance, leave, statutory payroll and payslips",
    ],
  },
  {
    slug: "pos-retail",
    name: "POS & Retail",
    category: "Commerce",
    summary: "Offline-capable point of sale, shift cash controls, stock sync and receipts.",
    description:
      "Connect retail tills, barcode scanners, receipt printers and M-Pesa settlements directly into inventory and accounting.",
    capabilities: [
      "Offline-ready till operations with idempotent sync",
      "Shift opening, cash counts, returns and loyalty",
      "M-Pesa STK Push, C2B and card terminal workflows",
      "Automatic stock movement and GL posting",
    ],
  },
  {
    slug: "education-os",
    name: "Education & Schools",
    category: "Industry Systems",
    summary: "Admissions, academics, examinations, attendance and student fee finance.",
    description:
      "Manage primary, secondary and higher-education institutions with curriculum, grading, fee structures and finance clearance.",
    capabilities: [
      "Applicant onboarding, placements and student lifecycle",
      "Academics, curriculum units, attendance and transcripts",
      "Examinations, assessments and grading workflows",
      "Student billing, M-Pesa fee collection and financial clearance",
    ],
  },
  {
    slug: "healthcare-os",
    name: "Healthcare, Pharmacy & Lab",
    category: "Industry Systems",
    summary: "Clinical encounters, admissions, pharmacy dispensing and laboratory custody.",
    description:
      "Deliver coordinated care with strict PHI privacy, prescription dispensing, lab specimen tracking and SHA/patient billing.",
    capabilities: [
      "Patient registration, encounters and ward admissions",
      "Pharmacy prescriptions, batch expiry and stock control",
      "Laboratory orders, specimen custody and validated results",
      "Clinical privacy controls and integrated billing",
    ],
  },
  {
    slug: "sacco-finance",
    name: "SACCO & Microfinance",
    category: "Financial Services",
    summary: "Member KYC, savings ledgers, loan origination, schedules and repayments.",
    description:
      "Operate regulated member savings, shares, loan underwriting, guarantors, collateral and automated GL accounting.",
    capabilities: [
      "Member KYC verification and share/deposit ledgers",
      "Loan products, applications, guarantors and collateral",
      "Disbursements, repayment schedules and delinquency tracking",
      "M-Pesa loan and savings reconciliation",
    ],
  },
  {
    slug: "onecore-connect",
    name: "OneCore Connect",
    category: "Platform & APIs",
    summary: "Governed API keys, webhooks, KRA eTIMS, M-Pesa, banks and messaging.",
    description:
      "Integrate external systems and statutory connectors through scoped credentials, signed webhooks and auditable delivery logs.",
    capabilities: [
      "Scoped API credentials with rotation and revocation",
      "Signed webhooks with retry and delivery logs",
      "KRA eTIMS, M-Pesa, bank statement and SHA adapters",
      "Email, SMS and WhatsApp communication templates",
    ],
  },
];

export function getOffering(slug: string): Offering | undefined {
  return offerings.find((item) => item.slug === slug);
}
