/**
 * Central route + content registry for the public OneCore website.
 * Every public link (header, footer, search) is derived from here so routes stay in one place.
 * Private areas (customer workspace, administration) are intentionally NOT listed here.
 */
import type { LucideIcon } from "lucide-react";
import type { FileRoutesByTo } from "@/routeTree.gen";
import {
  Server,
  ShieldCheck,
  Smartphone,
  BarChart3,
  Landmark,
  Users,
  Boxes,
  ShoppingCart,
  GraduationCap,
  HeartPulse,
  Building2,
  BrainCircuit,
  HandCoins,
  BriefcaseBusiness,
  Truck,
  LibraryBig,
  Sprout,
  Factory,
  FileText,
} from "lucide-react";

/** Static (non-parameterised) public paths known to the router. */
export type StaticPath = Exclude<keyof FileRoutesByTo, `${string}$${string}`>;

export const SITE_URL = "https://onecore.co.ke";
export const CANONICAL_ORIGIN = SITE_URL;
export type PublicRoutePath = StaticPath;
export type PageHeadInput = { title: string; description: string; path: string; noindex?: boolean };
export const COMPANY = "OneCore Solutions Ltd";

export type NavLink = { label: string; to: StaticPath; description?: string };

export const primaryNav: NavLink[] = [
  { label: "Home", to: "/" },
  { label: "Solutions", to: "/solutions" },
  { label: "Services", to: "/services" as StaticPath },
  { label: "Products", to: "/products" },
  { label: "About", to: "/about" },
  { label: "Careers", to: "/careers" },
  { label: "Trust & Security", to: "/trust" },
];

export const companyNav: NavLink[] = [
  {
    label: "Careers",
    to: "/careers",
    description: "Explore opportunities to work with OneCore",
  },
  {
    label: "Trust & Security",
    to: "/trust",
    description: "Our approach to protecting systems and data",
  },
  {
    label: "Staff Portal",
    to: "/staffs/login",
    description: "Secure sign in for authorised OneCore staff",
  },
];

export const legalNav: NavLink[] = [
  { label: "Terms & Conditions", to: "/terms", description: "Read OneCore terms of service" },
  { label: "Privacy Policy", to: "/privacy", description: "Read how OneCore handles personal information" },
  { label: "Company policies", to: "/policies", description: "Browse current published company policies" },
];

export type Offering = {
  slug: string;
  name: string;
  short: string;
  summary: string;
  icon: LucideIcon;
  capabilities: string[];
  outcomes: string[];
  category?: string;
  description?: string;
  highlights?: string[];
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
    outcomes: [
      "One team from design to release",
      "Apps that work on real networks",
      "Maintainable code",
    ],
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
  {
    slug: "finance-accounting",
    name: "Finance & Accounting",
    short: "General ledger, billing, receivables, payables and financial control",
    summary:
      "Manage the full finance lifecycle with controlled journals, chart of accounts, invoicing, receivables, payables, budgeting, bank reconciliation, tax workflows and financial statements.",
    icon: Landmark,
    capabilities: [
      "Chart of accounts and fiscal periods",
      "General ledger journals and posting controls",
      "Accounts payable and supplier settlement",
      "Accounts receivable, invoicing and collections",
      "Budgets, cash flow and financial statements",
      "Bank reconciliation, tax and audit reporting",
    ],
    outcomes: [
      "One authoritative financial ledger",
      "Stronger financial controls",
      "Reconciled operational transactions",
    ],
  },
  {
    slug: "people-workforce",
    name: "People & Workforce",
    short: "HR, recruitment, employee self-service and payroll in one workflow",
    summary:
      "Manage the employee lifecycle from recruitment and onboarding through attendance, leave, performance, payroll approvals and payslips using shared employee records and finance posting.",
    icon: Users,
    capabilities: [
      "Recruitment and applicant tracking",
      "Employee records and secure onboarding",
      "Contracts, statutory documents and acknowledgements",
      "Attendance, shifts, leave and overtime",
      "Payroll preparation, approvals and payslips",
      "Employee and manager self-service",
    ],
    outcomes: [
      "One trusted employee record",
      "Controlled payroll approvals",
      "Connected workforce and finance operations",
    ],
  },
  {
    slug: "inventory-supply-chain",
    name: "Inventory & Supply Chain",
    short: "Procurement, suppliers, warehouses, stock and fulfilment",
    summary:
      "Connect purchasing, supplier management, goods receiving, warehouse stock, transfers, fulfilment and inventory valuation to sales and finance.",
    icon: Boxes,
    capabilities: [
      "Supplier and procurement management",
      "Purchase requisitions and approval workflows",
      "Purchase orders and goods receiving",
      "Multi-warehouse stock and transfers",
      "Lot, batch, serial and expiry tracking",
      "Reorder controls and stock valuation",
    ],
    outcomes: [
      "Traceable stock movement",
      "Fewer purchasing delays",
      "Reconciled inventory and finance",
    ],
  },
  {
    slug: "sales-customer-operations",
    name: "Sales & Customer Operations",
    short: "CRM, lead pipeline, quotations, orders and customer service",
    summary:
      "Manage prospects, accounts, opportunities, quotations, contracts, orders, service delivery and customer support from a shared customer record.",
    icon: ShoppingCart,
    capabilities: [
      "Lead capture, assignment and qualification",
      "Sales pipeline and opportunity forecasting",
      "Customer accounts and contact history",
      "Quotations, proposals and contract lifecycle",
      "Orders, renewals and recurring services",
      "Customer support and service requests",
    ],
    outcomes: [
      "A complete customer view",
      "Visible sales performance",
      "Connected sales-to-cash workflows",
    ],
  },
  {
    slug: "education-management",
    name: "Education Management",
    short: "Academic administration, examinations and student finance",
    summary:
      "Support both school operations and higher education: university admissions, student information, faculties, departments, programmes, academic years, semesters, unit registration, lecturer assignments, examinations, fee accounts and student self-service—alongside K–12 classes, guardians and assessments.",
    icon: GraduationCap,
    capabilities: [
      "School admissions, learner records and guardian services",
      "University applicant review, student numbers and student information records",
      "Faculties, departments, programmes, curricula, units and credit structures",
      "Academic years, semesters, registration windows and course enrolment",
      "Lecturer assignments, class lists, attendance, assessments and moderation",
      "Examination registration, eligibility, assessment marking, moderation and results publication",
      "Institution-specific grade bands, transcript issuance and graduation policy (phased delivery)",
      "Programme and semester fee structures, student billing and reconciled receipts",
      "Student-service requests, departmental clearance and graduation workflows (phased delivery)",
    ],
    outcomes: [
      "One academic record across the student lifecycle",
      "Connected academic, finance and student-service workflows",
      "Clearer registrar, lecturer and student operations",
    ],
  },
  {
    slug: "healthcare-management",
    name: "Healthcare Management",
    short: "Patient administration, clinical workflows and healthcare operations",
    summary:
      "Coordinate patient registration, appointments, triage, clinician-led encounters, admissions, wards and beds, clinical orders, pharmacy, laboratory, discharge, billing and privacy-aware reporting. Clinical data remains subject to patient-level access grants, consent and audit controls.",
    icon: HeartPulse,
    capabilities: [
      "Patient registration, appointments, triage and queues",
      "Consent-aware clinical encounters and encrypted notes",
      "Admissions, ward/bed operations and discharge workflows",
      "Clinical orders, care-team coordination and referrals",
      "Pharmacy prescriptions, dispensing, batch and expiry controls",
      "Laboratory orders, specimen custody and validated results",
      "Patient billing, reconciliation and access audit",
    ],
    outcomes: [
      "Coordinated care from registration to discharge",
      "Traceable clinical and diagnostic operations",
      "Patient-level privacy, consent and access governance",
    ],
  },
  {
    slug: "hospitality-property",
    name: "Hospitality & Property",
    short: "Property, accommodation, reservations and guest operations",
    summary:
      "Manage properties, units, tenants, leases, rent, maintenance, hotel rooms, reservations, housekeeping, restaurant orders and guest settlement.",
    icon: Building2,
    capabilities: [
      "Property, unit and tenant registers",
      "Leases, rent billing and collections",
      "Maintenance requests and inspections",
      "Room inventory and reservations",
      "Guest check-in, housekeeping and folios",
      "Restaurant, POS and settlement integration",
    ],
    outcomes: [
      "Unified property and guest records",
      "Faster service operations",
      "Connected billing and settlement",
    ],
  },
  {
    slug: "financial-institutions",
    name: "Financial Institutions",
    short: "SACCO, microfinance, lending, savings and member services",
    summary:
      "Support SACCO and microfinance operations across member onboarding, KYC, savings and share accounts, deposits, withdrawals, loan products and applications, guarantors, collateral, credit decisions, disbursement, repayment schedules, collections, member statements and portfolio oversight. Regulated calculations and live settlement require verified policy configuration and provider acceptance.",
    icon: HandCoins,
    capabilities: [
      "Member onboarding, identity checks and protected KYC review",
      "Savings, share capital, deposits and controlled withdrawals",
      "Loan products, applications, guarantors and collateral",
      "Credit assessment, independent approval and disbursement evidence",
      "Repayment schedules, receipts, allocations and arrears visibility",
      "Member statements, portfolio reporting and audit trails",
      "Planned extensions: dividends, group governance, restructuring and write-offs",
    ],
    outcomes: [
      "Traceable member and KYC lifecycle",
      "Controlled, auditable credit decisions",
      "Connected savings, lending and finance operations",
    ],
  },
  {
    slug: "platform-intelligence",
    name: "Platform & Intelligence",
    short: "Shared identity, automation, analytics, documents and integrations",
    summary:
      "Provide the shared capabilities that connect every OneCore solution category without creating separate apps, databases or identity systems.",
    icon: BrainCircuit,
    capabilities: [
      "Unified identity, roles and permissions",
      "Workflow approvals and notifications",
      "Documents, records and audit trails",
      "Business intelligence and governed reporting",
      "API integrations and developer services",
      "AI assistance with permission and approval controls",
    ],
    outcomes: ["One source of truth", "Consistent governance", "Connected business workflows"],
  },
  {
    slug: "corporate-management",
    name: "Corporate Management",
    short: "Enterprise CRM, contracts, projects and service delivery",
    summary:
      "Coordinate organisation-wide sales, customer relationships, contracts, project delivery, service operations, partner engagement and executive oversight.",
    icon: BriefcaseBusiness,
    capabilities: [
      "Global sales CRM and lead pipeline",
      "Customer relationship and contract management",
      "Project portfolio and delivery tracking",
      "Service delivery plans and work orders",
      "Partner and vendor relationship management",
      "Executive dashboards and operational reporting",
    ],
    outcomes: [
      "End-to-end customer lifecycle visibility",
      "Accountable service delivery",
      "Executive operational control",
    ],
  },
  {
    slug: "library-management",
    name: "Library Management",
    short: "Physical and digital library operations",
    summary: "Manage catalogues, members, circulation, acquisitions, serials, digital resources and library reporting for schools, colleges and universities.",
    icon: LibraryBig,
    capabilities: ["Cataloguing and classification", "Member and borrower management", "Loans, returns, reservations and fines", "Acquisitions and serials", "Digital resource access and reporting"],
    outcomes: ["Accurate collections", "Faster circulation", "Clear library usage reporting"],
  },
  {
    slug: "fleet-management",
    name: "Fleet & Transport Management",
    short: "Vehicles, drivers, fuel, maintenance and logistics",
    summary: "Coordinate fleet assets, drivers, trips, fuel, maintenance schedules, inspections, costs and delivery operations with optional third-party tracking integrations.",
    icon: Truck,
    capabilities: ["Vehicle and driver registers", "Trip and dispatch management", "Fuel and expense controls", "Maintenance and inspection schedules", "Fleet performance and cost reporting"],
    outcomes: ["Improved fleet visibility", "Controlled operating costs", "Better maintenance planning"],
  },
  {
    slug: "agriculture-dairy",
    name: "Agriculture & Dairy Management",
    short: "Farm production, farmer services and cooperative operations",
    summary: "Connect farm records, inputs, production, milk collection, quality checks, farmer accounts, deliveries, payments and agribusiness reporting.",
    icon: Sprout,
    capabilities: ["Farm and farmer registration", "Input and production records", "Milk collection and quality workflows", "Farmer statements and payment processing", "Traceability and production reporting"],
    outcomes: ["Traceable production", "Accurate farmer accounts", "Connected collection and payments"],
  },
  {
    slug: "manufacturing-management",
    name: "Manufacturing Management",
    short: "Production planning, materials, quality and finished goods",
    summary: "Plan production, manage bills of materials, issue raw materials, track work orders, record quality checks and reconcile finished goods with inventory and finance.",
    icon: Factory,
    capabilities: ["Production planning and work orders", "Bills of materials and material issues", "Batch and quality control", "Finished goods and warehouse integration", "Production costing and reporting"],
    outcomes: ["Better production visibility", "Controlled material usage", "Reliable costing and stock records"],
  },
  {
    slug: "document-management",
    name: "Document & Records Management",
    short: "Digital records, approvals, retention and secure retrieval",
    summary: "Digitise document intake, indexing, review, approval, retention and retrieval with role-based access and audit history.",
    icon: FileText,
    capabilities: ["Document capture and indexing", "Versioning and access permissions", "Review and approval workflows", "Retention and expiry controls", "Search, audit and retrieval"],
    outcomes: ["Less paper handling", "Traceable approvals", "Faster secure retrieval"],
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
  {
    title: "Run an integrated education institution",
    audience: "Schools, colleges and universities",
    body: "Connect admissions, student records, academic administration, attendance, assessments, fees and parent services.",
    uses: ["education-management", "finance-accounting", "people-workforce"],
  },
  {
    title: "Modernise healthcare delivery",
    audience: "Hospitals, clinics and laboratories",
    body: "Coordinate patient administration, clinical workflows, pharmacy, laboratory, billing and privacy-aware reporting.",
    uses: ["healthcare-management", "inventory-supply-chain", "finance-accounting"],
  },
  {
    title: "Operate a financial cooperative",
    audience: "SACCOs, microfinance institutions and lenders",
    body: "Manage member onboarding, KYC, savings, credit, approvals, repayments, statements and accounting in connected workflows.",
    uses: ["financial-institutions", "finance-accounting", "sales-customer-operations"],
  },
  {
    title: "Manage agriculture and production",
    audience: "Agribusiness, dairy, manufacturing and distributors",
    body: "Connect supplier intake, production batches, quality checks, traceability, inventory, dispatch and financial settlement.",
    uses: ["inventory-supply-chain", "finance-accounting", "sales-customer-operations"],
  },
  {
    title: "Run property and hospitality operations",
    audience: "Property managers, hotels and restaurants",
    body: "Bring leases, rent, reservations, rooms, housekeeping, orders, stock and customer settlement into one operational view.",
    uses: ["hospitality-property", "inventory-supply-chain", "finance-accounting"],
  },
  {
    title: "Manage enterprise customers and delivery",
    audience: "Corporate groups and service organisations",
    body: "Connect lead generation, sales pipeline, customer contracts, project delivery, service requests and executive reporting.",
    uses: ["corporate-management", "sales-customer-operations", "platform-intelligence"],
  },
  {
    title: "Digitise libraries and learning resources",
    audience: "Schools, colleges, universities and public libraries",
    body: "Manage catalogues, circulation, memberships, acquisitions and digital collections with accurate usage records.",
    uses: ["library-management", "education-management", "document-management"],
  },
  {
    title: "Manage fleet and transport operations",
    audience: "Logistics companies, institutions and public agencies",
    body: "Coordinate vehicles, drivers, trips, fuel, maintenance and fleet costs, with optional third-party tracking integrations.",
    uses: ["fleet-management", "inventory-supply-chain", "finance-accounting"],
  },
  {
    title: "Digitise public services and records",
    audience: "County governments and public institutions",
    body: "Support revenue, permits, citizen requests, inspections, document workflows and accountable service delivery.",
    uses: ["platform-intelligence", "document-management", "finance-accounting"],
  },
  {
    title: "Manage manufacturing operations",
    audience: "Manufacturers, processors and distributors",
    body: "Connect production plans, work orders, raw materials, quality checks, inventory and production costing.",
    uses: ["manufacturing-management", "inventory-supply-chain", "finance-accounting"],
  },
];

/** Public pages indexed by on-site search. Private areas are never included. */
export type SearchEntry = {
  title: string;
  to: StaticPath | `/products/${string}`;
  slug?: string;
  description: string;
  keywords: string;
};

export const searchIndex: SearchEntry[] = [
  {
    title: "Home",
    to: "/",
    description: "OneCore Solutions Ltd company overview",
    keywords: "onecore home company",
  },
  {
    title: "Products",
    to: "/products",
    description: "OneCore enterprise software products and platforms",
    keywords: "products software platforms enterprise systems",
  },
  {
    title: "Services",
    to: "/services" as StaticPath,
    description: "Professional technology and ICT services",
    keywords: "software development web mobile cloud cybersecurity consultancy integration data analytics support",
  },
  {
    title: "Solutions",
    to: "/solutions",
    description: "Business problems we solve",
    keywords: "use cases industries solutions",
  },
  {
    title: "Pricing",
    to: "/pricing",
    description: "How engagements are priced",
    keywords: "price cost quote plans",
  },
  {
    title: "Developers",
    to: "/developers",
    description: "API resources and conventions",
    keywords: "api developers integration sdk webhooks",
  },
  {
    title: "Documentation",
    to: "/docs",
    description: "Guides and references",
    keywords: "docs guides reference documentation",
  },
  {
    title: "Support",
    to: "/support",
    description: "Help centre and support requests",
    keywords: "help support ticket contact",
  },
  {
    title: "About OneCore",
    to: "/about",
    description: "Who we are",
    keywords: "about company team mission",
  },
  {
    title: "Partners",
    to: "/partners",
    description: "Partner with OneCore",
    keywords: "partners resellers alliances",
  },
  {
    title: "Careers",
    to: "/careers",
    description: "Work at OneCore",
    keywords: "jobs careers hiring vacancies",
  },
  {
    title: "Community",
    to: "/community",
    description: "OneCore community",
    keywords: "community forum builders",
  },
  {
    title: "Events",
    to: "/events",
    description: "Briefings and workshops",
    keywords: "events webinars workshops",
  },
  {
    title: "Trust and Security",
    to: "/trust",
    description: "Security and data protection",
    keywords: "trust security privacy data protection compliance",
  },
  {
    title: "System Status",
    to: "/status",
    description: "Platform availability",
    keywords: "status uptime incidents outage",
  },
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
      const score = terms.reduce(
        (s, t) => s + (hay.includes(t) ? 1 : 0) + (title.includes(t) ? 2 : 0),
        0,
      );
      return { e, score };
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score)
    .map((r) => r.e);
}

/** Per-page head metadata with canonical URL on the single OneCore domain. */
export function pageHead(opts: PageHeadInput): {
  title: string;
  meta: Array<Record<string, string>>;
  links: Array<{ rel: string; href: string }>;
};
export function pageHead(title: string, description: string, path?: string, noindex?: boolean): {
  title: string;
  meta: Array<Record<string, string>>;
  links: Array<{ rel: string; href: string }>;
};
export function pageHead(
  input: PageHeadInput | string,
  description?: string,
  path?: string,
  noindex = false,
) {
  const opts: PageHeadInput = typeof input === "string"
    ? { title: input, description: description ?? "", path: path ?? "/", noindex }
    : input;
  const title = opts.path === "/" ? opts.title : `${opts.title} — OneCore Solutions Ltd`;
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
  return { title, meta, links: [{ rel: "canonical", href: `${SITE_URL}${opts.path}` }] };
}
