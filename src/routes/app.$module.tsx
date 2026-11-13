import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw, Plus, Database, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type RowAction = "lead-stage" | "activity-complete" | "invoice" | "credit-refund" | "leave-decision" | "attendance-decision" | "payroll-run" | "transfer" | "stocktake" | "requisition" | "school-admission" | "school-assessment" | "lab-order" | "api-key" | "programme-transition" | "invitation-revoke" | "member-update";
type ModuleConfig = { title: string; description: string; endpoint: string | ((organizationId: string) => string); columns: string[]; create?: "contact" | "product" | "programme-resource" | "invitation" | "api-key"; createLabel?: string; rowAction?: RowAction; programmeDomain?: string; programmeKind?: string; transitions?: Record<string, string[]> };
const modules: Record<string, ModuleConfig> = {
  crm: { title: "CRM & Sales", description: "Live contacts, leads, quotes, orders and sales pipeline records.", endpoint: "/crm/contacts", columns: ["id","full_name","email","phone","company"], create: "contact" },
  inventory: { title: "Inventory", description: "Live product catalogue and stock ledger data.", endpoint: "/inventory/products", columns: ["id","sku","name","unit","sale_price","cost_price","tax_rate"], create: "product" },
  billing: { title: "Billing & Invoices", description: "Receivables, payables, invoice balances and approval states.", endpoint: "/accounting/invoices", columns: ["id","invoice_number","invoice_type","issue_date","due_date","currency","total","amount_paid","balance","status","approval_status"], rowAction: "invoice" },
  finance: { title: "Finance & Accounting", description: "Chart of accounts, journals and trial balance.", endpoint: "/accounting/accounts", columns: ["id","code","name","account_type","currency","is_active"] },
  hr: { title: "HR & Payroll", description: "Employee records, payroll runs and attendance.", endpoint: "/hr/employees", columns: ["id","employee_number","full_name","email","department","employment_status"] },
  procurement: { title: "Procurement", description: "Suppliers, requisitions, purchase orders and receiving.", endpoint: "/procurement/orders", columns: ["id","order_number","supplier_id","status","currency","total","created_at"] },
  pos: { title: "Point of Sale", description: "Current POS shift and product catalogue from the live service.", endpoint: "/pos/shifts/current", columns: ["id","status","opened_at","cashier_id","branch_id"] },
  reports: { title: "Reports & Audit", description: "Tenant-scoped audit history for your selected organization.", endpoint: "/operations/audit?limit=100", columns: ["id","action","resource_type","resource_id","detail","created_at"] },
  support: { title: "Support", description: "Support requests associated with your account.", endpoint: "/support/tickets", columns: ["ticket_number","subject","status","priority","created_at","updated_at"] },
  "crm-leads": { title: "CRM Leads", description: "Sales opportunities and current pipeline stages.", endpoint: "/crm/leads", columns: ["id","title","stage","estimated_value","currency","assigned_to","next_step","expected_close_date"], rowAction: "lead-stage" },
  "crm-activities": { title: "CRM Activities", description: "Customer and lead follow-ups from the CRM activity ledger.", endpoint: "/crm/activities", columns: ["id","activity_type","subject","contact_id","lead_id","due_at","completed_at"], rowAction: "activity-complete" },
  "crm-campaigns": { title: "Campaign Workspace", description: "Communication templates from the CRM automation service.", endpoint: "/crm/templates", columns: ["id","name","channel","subject","status","created_at"] },
  "finance-fx": { title: "Foreign Exchange", description: "Configured FX rates from finance operations.", endpoint: "/accounting/fx/rates", columns: ["id","base_currency","quote_currency","rate","effective_at","source"] },
  "hr-leave": { title: "Leave Management", description: "Employee leave requests and approval states.", endpoint: "/hr/leave-requests", columns: ["id","employee_id","leave_type","start_date","end_date","status","reason"], rowAction: "leave-decision" },
  "payroll-runs": { title: "Payroll Runs", description: "Payroll run lifecycle and totals.", endpoint: "/payroll/runs", columns: ["id","period_start","period_end","status","gross_total","net_total","created_at"], rowAction: "payroll-run" },
  "inventory-warehouses": { title: "Warehouses", description: "Warehouse locations from inventory operations.", endpoint: "/inventory/warehouses", columns: ["id","name","code","branch_id","is_active"] },
  "inventory-transfers": { title: "Stock Transfers", description: "Warehouse transfer requests and fulfillment states.", endpoint: "/inventory/transfers", columns: ["id","transfer_number","source_warehouse_id","destination_warehouse_id","status","tracking_reference"], rowAction: "transfer" },
  "procurement-suppliers": { title: "Suppliers", description: "Supplier records connected to procurement.", endpoint: "/procurement/suppliers", columns: ["id","name","email","phone","tax_pin","status"] },
  "procurement-receipts": { title: "Goods Receipts", description: "Goods receipt and inspection records.", endpoint: "/procurement/goods-receipts", columns: ["id","receipt_number","purchase_order_id","status","received_at","created_at"] },
  "procurement-settlements": { title: "Supplier Settlements", description: "Supplier settlement and verification lifecycle.", endpoint: "/procurement/supplier-settlements", columns: ["id","supplier_id","amount","currency","status","created_at"] },
  school: { title: "School Management", description: "Live school operations summary for the active organization.", endpoint: "/school/dashboard", columns: ["learners","active_learners","classes","assessments","published_report_cards","fee_charges","fee_outstanding","fee_collections"] },
  healthcare: { title: "Hospital Operations", description: "Ward resources with healthcare permissions enforced by the API.", endpoint: "/healthcare/wards", columns: ["id","name","code","branch_id","status","capacity"] },
  pharmacy: { title: "Pharmacy", description: "Active medicine catalogue from the pharmacy service.", endpoint: "/pharmacy/medicines", columns: ["id","name","code","generic_name","form","strength","status"] },
  laboratory: { title: "Laboratory", description: "Configured laboratory tests from the laboratory service.", endpoint: "/lab/tests", columns: ["id","name","code","category","sample_type","is_active"] },
  sacco: { title: "SACCO & Microfinance", description: "Member records from the tenant-scoped SACCO service.", endpoint: "/sacco/members", columns: ["id","member_number","full_name","status","branch_id","created_at"] },
  "billing-refunds": { title: "Refunds", description: "Posted invoice refunds and their accounting references.", endpoint: "/accounting/refunds", columns: ["id","invoice_id","credit_note_id","amount","refund_date","reference","journal_id"] },
  "billing-credit-notes": { title: "Credit Notes", description: "Posted credit notes and controlled cash refund operations.", endpoint: "/accounting/credit-notes", columns: ["id","invoice_id","credit_note_number","issue_date","reason","subtotal","tax_total","total","currency","status","journal_id"], rowAction: "credit-refund" },
  "finance-journals": { title: "Posted Journals", description: "Posted general-ledger journals and audit references.", endpoint: "/accounting/journals", columns: ["id","journal_number","reference","memo","entry_date","status"] },
  "finance-trial-balance": { title: "Trial Balance", description: "Live debit and credit totals by account.", endpoint: "/accounting/trial-balance", columns: ["account_id","code","name","account_type","debits","credits"] },
  "finance-bank-statements": { title: "Bank Reconciliation", description: "Imported bank statements and matching progress.", endpoint: "/accounting/bank-statements", columns: ["id","statement_reference","bank_account_id","start_date","end_date","opening_balance","closing_balance","line_count","matched_count","status"] },
  "hr-attendance": { title: "Attendance Approvals", description: "Employee time records and approval decisions.", endpoint: "/hr/attendance", columns: ["id","employee_id","work_date","clock_in","clock_out","worked_minutes","overtime_minutes","status","decision_note"], rowAction: "attendance-decision" },
  "payroll-payment-batches": { title: "Payroll Payments", description: "Payroll payment batches and recorded settlements.", endpoint: "/payroll/payment-batches", columns: ["id","status","currency","total_amount","created_at"] },
  "payroll-statutory": { title: "Statutory Remittances", description: "KRA, NSSF, SHA and statutory remittance batches.", endpoint: "/payroll/statutory-batches", columns: ["id","period_start","period_end","currency","status","totals","payment_reference"] },
  "inventory-stock": { title: "Stock Ledger", description: "Live on-hand balances by product and branch.", endpoint: "/inventory/stock", columns: ["product_id","sku","name","branch_id","quantity"] },
  "inventory-reservations": { title: "Stock Reservations", description: "Reserved stock quantities and fulfilment status.", endpoint: "/inventory/reservations", columns: ["id","warehouse_id","product_id","source_type","source_reference","quantity","status","expires_at"] },
  "inventory-stocktakes": { title: "Stocktakes", description: "Stock counts, variance checks and maker-checker approval.", endpoint: "/inventory/stocktakes", columns: ["id","warehouse_id","status","note","created_by","approved_by","created_at"], rowAction: "stocktake" },
  "inventory-valuation": { title: "Inventory Valuation", description: "Current stock valuation from ledger and batch costs.", endpoint: "/inventory/valuation", columns: ["product_id","sku","quantity","unit_cost","inventory_value","batched_quantity","unbatched_quantity","method"] },
  "procurement-requisitions": { title: "Purchase Requisitions", description: "Submit and approve tenant-scoped purchase requests.", endpoint: "/procurement/requisitions", columns: ["id","requisition_number","branch_id","status","justification","requested_by","reviewed_by"], rowAction: "requisition" },
  "procurement-reconciliation": { title: "Supplier Reconciliation", description: "Supplier invoices, AP links, settlements and blockers.", endpoint: "/procurement/accounting-reconciliation", columns: ["procurement_invoice_id","supplier_invoice_number","source_status","accounting_invoice_id","expected_net","settled_amount","reconciliation_status"] },
  "pos-report": { title: "POS Operations", description: "Sales totals, cash shifts, terminals and unsettled tenders.", endpoint: "/pos/operations/report", columns: ["sales_count","sales_total","unsettled_tenders","shifts"] },
  "school-classes": { title: "School Classes", description: "Live class and stream records.", endpoint: "/school/classes", columns: ["id","name","stream","academic_year","branch_id"] },
  "school-learners": { title: "Learners & Admissions", description: "Learner admissions and enrolment lifecycle.", endpoint: "/school/learners", columns: ["id","admission_number","first_name","last_name","class_id","branch_id","status"], rowAction: "school-admission" },
  "school-assessments": { title: "Assessments", description: "Assessment schedules, marks and publication status.", endpoint: "/school/assessments", columns: ["id","class_id","subject_id","title","academic_year","term","maximum_score","status"], rowAction: "school-assessment" },
  "pharmacy-batches": { title: "Medicine Batches", description: "Medicine lots, expiry, quarantine and recall status.", endpoint: "/pharmacy/batches", columns: ["id","medicine_id","sku","medicine_name","branch_id","batch_number","expiry_date","remaining_quantity","status"] },
  "pharmacy-prescriptions": { title: "Prescriptions", description: "Prescription lifecycle and dispensing status.", endpoint: "/pharmacy/prescriptions", columns: ["id","patient_id","prescription_number","status","valid_until"] },
  "lab-orders": { title: "Laboratory Orders", description: "Laboratory orders and processing workflow.", endpoint: "/lab/orders", columns: ["id","patient_id","branch_id","status","encounter_id","created_at"], rowAction: "lab-order" },
  "lab-critical-alerts": { title: "Critical Lab Alerts", description: "Critical results requiring acknowledgement.", endpoint: "/lab/critical-alerts", columns: ["id","patient_id","order_id","status","created_at"] },
  "sacco-loan-products": { title: "Loan Products", description: "Configured SACCO loan products.", endpoint: "/sacco/loan-products", columns: ["id","code","name","currency","interest_rate","status"] },
  "sacco-loan-applications": { title: "Loan Applications", description: "Credit applications and approval lifecycle.", endpoint: "/sacco/loan-applications", columns: ["id","application_number","member_id","loan_product_id","requested_amount","status","created_at"] },
  "developer-api-keys": { title: "Developer API Keys", description: "Organization-scoped API credentials and revocation.", endpoint: (organizationId) => `/developer/api-keys?organization_id=${encodeURIComponent(organizationId)}`, columns: ["id","name","key_prefix","environment","scopes","expires_at","last_used_at","revoked_at","usage_count"], rowAction: "api-key", create: "api-key", createLabel: "Issue API key" },
  "subscription-plans": { title: "Subscription Plans", description: "Active subscription plans from the dedicated billing service.", endpoint: "/subscription-plans", columns: ["id","code","name","description","amount","currency","interval","entitlements","is_active"] },
  subscriptions: { title: "Subscriptions", description: "Current organization subscription and payment references.", endpoint: "/subscriptions/current", columns: ["id","plan_id","amount","currency","billing_interval","status","starts_at","ends_at","auto_renew"] },
  "customer-invitations": { title: "Customer Administration", description: "Organization member invitations with backend-validated role and branch scope.", endpoint: "/invitations", columns: ["id","email","role","branch_scope","expires_at","accepted_at","revoked_at"], create: "invitation", createLabel: "Invite member", rowAction: "invitation-revoke" },
  "customer-members": { title: "Organization Members", description: "Organization administrator controls for membership role, branch scope and access state.", endpoint: "/members", columns: ["id","user_id","email","full_name","role","branch_scope","is_active","user_is_active"], rowAction: "member-update" },
  "pos-sales": { title: "POS Sales", description: "Live POS sale records and their tender/payment states.", endpoint: "/pos/sales", columns: ["id","branch_id","shift_id","cashier_user_id","client_transaction_id","subtotal_amount","discount_amount","tax_amount","total_amount","currency","status","payments","created_at"] },
  "procurement-supplier-statements": { title: "Supplier Statements", description: "Imported supplier statements and reconciliation status.", endpoint: "/procurement/supplier-statements", columns: ["id","supplier_id","supplier","statement_reference","start_date","end_date","opening_balance","closing_balance","status","created_at"] },
};

export const Route = createFileRoute("/app/$module")({
  head: ({ params }) => pageHead({ title: "Workspace module", description: "OneCore customer workspace module.", path: "/app/" + params.module, noindex: true }),
  component: ModulePage,
});

function ModulePage() {
  const { module } = Route.useParams();
  const config = modules[module];
  const token = getAccessToken();
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [company, setCompany] = useState("");
  const [sku, setSku] = useState("");
  const [price, setPrice] = useState("");
  const [selectedStages, setSelectedStages] = useState<Record<string, string>>({});
  const [actionPending, setActionPending] = useState<string | null>(null);
  const [financialAccountIds, setFinancialAccountIds] = useState<Record<string, string>>({});
  const [financialAmounts, setFinancialAmounts] = useState<Record<string, string>>({});
  const [financialReferences, setFinancialReferences] = useState<Record<string, string>>({});
  const [resourceKey, setResourceKey] = useState("");
  const [resourceConfig, setResourceConfig] = useState("{}");
  const [resourceMetadata, setResourceMetadata] = useState("{}");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("staff");
  const [inviteBranchScope, setInviteBranchScope] = useState("*");
  const [invitationToken, setInvitationToken] = useState("");
  const [apiKeyEnvironment, setApiKeyEnvironment] = useState("sandbox");
  const [apiKeyExpiry, setApiKeyExpiry] = useState("90");
  const [oneTimeSecret, setOneTimeSecret] = useState("");
  const [transitionReasons, setTransitionReasons] = useState<Record<string, string>>({});
  const [memberRoles, setMemberRoles] = useState<Record<string, string>>({});
  const [memberScopes, setMemberScopes] = useState<Record<string, string>>({});
  const [memberActive, setMemberActive] = useState<Record<string, boolean>>({});
  const organizationId = getActiveOrganizationId() ?? "";
  const query = useQuery({
    queryKey: ["workspace-module", module],
    queryFn: () => apiRequest<unknown>(typeof config.endpoint === "function" ? config.endpoint(organizationId) : config.endpoint),
    enabled: !!token && !!config && (module !== "developer-api-keys" || !!organizationId),
    retry: false,
  });
  const rows = useMemo(() => {
    const value = query.data;
    if (Array.isArray(value)) return value as Record<string, unknown>[];
    if (value && typeof value === "object" && Array.isArray((value as { items?: unknown }).items)) return (value as { items: Record<string, unknown>[] }).items;
    if (value && typeof value === "object" && Array.isArray((value as { accounts?: unknown }).accounts)) return (value as { accounts: Record<string, unknown>[] }).accounts;
    if (value && typeof value === "object" && Array.isArray((value as { supplier_invoices?: unknown }).supplier_invoices)) return (value as { supplier_invoices: Record<string, unknown>[] }).supplier_invoices;
    if (value && typeof value === "object" && Array.isArray((value as { entries?: unknown }).entries)) return (value as { entries: Record<string, unknown>[] }).entries;
    if (value && typeof value === "object") return [value as Record<string, unknown>];
    return [];
  }, [query.data]);

  async function runRowAction(row: Record<string, unknown>, action: string) {
    if (!config?.rowAction || row.id == null) return;
    const id = String(row.id);
    setActionPending(id + ":" + action);
    try {
      const encoded = encodeURIComponent(id);
      switch (config.rowAction) {
        case "lead-stage": {
          const stage = selectedStages[id] ?? String(row.stage ?? "new");
          await apiRequest(`/crm/leads/${encoded}/stage`, { method: "PATCH", body: { stage, next_step: String(row.next_step ?? "") } });
          break;
        }
        case "activity-complete":
          await apiRequest(`/crm/activities/${encoded}/complete`, { method: "POST" });
          break;
        case "invoice":
          if (action === "submit") await apiRequest(`/accounting/invoices/${encoded}/submit-for-approval`, { method: "POST" });
          else if (action === "approve" || action === "reject") await apiRequest(`/accounting/invoices/${encoded}/approval-decision`, { method: "POST", body: { decision: action === "approve" ? "approved" : "rejected", note: "" } });
          else if (action === "post") await apiRequest(`/accounting/invoices/${encoded}/post`, { method: "POST" });
          else if (action === "cancel") await apiRequest(`/accounting/invoices/${encoded}/cancel`, { method: "POST" });
          break;
        case "credit-refund":
          await apiRequest(`/accounting/credit-notes/${encoded}/refund`, { method: "POST", body: { payment_account_id: Number(financialAccountIds[id]), amount: Number(financialAmounts[id]), refund_date: new Date().toISOString().slice(0, 10), reference: financialReferences[id] ?? "", idempotency_key: `oc-refund-${crypto.randomUUID()}` } });
          break;
        case "leave-decision":
          await apiRequest(`/hr/leave-requests/${encoded}/decision`, { method: "POST", body: { decision: action, note: "" } });
          break;
        case "attendance-decision":
          await apiRequest(`/hr/attendance/${encoded}/decision`, { method: "POST", body: { decision: action, note: "" } });
          break;
        case "payroll-run":
          await apiRequest(`/payroll/runs/${encoded}/${action}`, { method: "POST" });
          break;
        case "transfer":
          await apiRequest(`/inventory/transfers/${encoded}/${action}`, { method: "POST", ...(action === "dispatch" ? { body: { tracking_reference: "" } } : {}) });
          break;
        case "stocktake":
          await apiRequest(`/inventory/stocktakes/${encoded}/approve`, { method: "POST" });
          break;
        case "requisition":
          await apiRequest(`/procurement/requisitions/${encoded}/${action}`, { method: "POST" });
          break;
        case "school-admission":
          await apiRequest(`/school/learners/${encoded}/admit`, { method: "POST" });
          break;
        case "school-assessment":
          await apiRequest(`/school/assessments/${encoded}/publish`, { method: "POST" });
          break;
        case "lab-order":
          await apiRequest(`/lab/orders/${encoded}/start-processing`, { method: "POST" });
          break;
        case "api-key":
          await apiRequest(`/developer/api-keys/${encoded}/revoke`, { method: "POST" });
          break;
        case "programme-transition": {
          const reason = (transitionReasons[id] ?? "").trim();
          if (reason.length < 3) { toast.error("Enter a reason of at least three characters for this lifecycle change."); return; }
          await apiRequest(`/platform/programme/${config.programmeDomain}/${config.programmeKind}/${encoded}/transition`, { method: "POST", body: { status: action, reason } });
          break;
        }
        case "invitation-revoke":
          await apiRequest(`/invitations/${encoded}`, { method: "DELETE" });
          break;
        case "member-update": {
          const current = memberActive[id] ?? Boolean(row.is_active);
          await apiRequest(`/members/${encoded}`, { method: "PATCH", body: { role: memberRoles[id] ?? String(row.role), branch_scope: memberScopes[id] ?? String(row.branch_scope ?? "*"), is_active: current } });
          break;
        }
      }
      toast.success("Workflow action completed");
      await qc.invalidateQueries({ queryKey: ["workspace-module", module] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setActionPending(null);
    }
  }

  function actionsFor(row: Record<string, unknown>): { action: string; label: string }[] {
    switch (config?.rowAction) {
      case "lead-stage": return [{ action: "update", label: "Update stage" }];
      case "activity-complete": return row.completed_at ? [] : [{ action: "complete", label: "Complete" }];
      case "credit-refund": return [];
      case "invoice":
        if (row.status === "draft" && row.approval_status === "pending") return [{ action: "approve", label: "Approve" }, { action: "reject", label: "Reject" }];
        if (row.status === "draft" && row.approval_status === "approved") return [{ action: "post", label: "Post invoice" }];
        if (row.status === "draft" && !row.approval_status) return [{ action: "submit", label: "Submit for approval" }];
        if (row.status === "draft" && row.approval_status === "rejected") return [{ action: "submit", label: "Resubmit" }];
        return [];
      case "leave-decision":
      case "attendance-decision": return row.status === "pending" || row.status === "pending_approval" ? [{ action: "approved", label: "Approve" }, { action: "rejected", label: "Reject" }] : [];
      case "payroll-run": return row.status === "draft" ? [{ action: "submit", label: "Submit" }] : row.status === "pending_approval" ? [{ action: "approve", label: "Approve" }] : [];
      case "transfer": return row.status === "draft" ? [{ action: "dispatch", label: "Dispatch" }] : row.status === "in_transit" ? [{ action: "receive", label: "Receive" }] : [];
      case "stocktake": return row.status === "pending_approval" ? [{ action: "approve", label: "Approve count" }] : [];
      case "requisition": return row.status === "draft" ? [{ action: "submit", label: "Submit" }] : row.status === "submitted" ? [{ action: "approve", label: "Approve" }] : [];
      case "school-admission": return row.status === "applicant" ? [{ action: "admit", label: "Admit learner" }] : [];
      case "school-assessment": return row.status === "draft" ? [{ action: "publish", label: "Publish" }] : [];
      case "lab-order": return row.status === "ordered" ? [{ action: "start-processing", label: "Start processing" }] : [];
      case "api-key": return row.revoked_at ? [] : [{ action: "revoke", label: "Revoke key" }];
      case "programme-transition": return (config?.transitions?.[String(row.status)] ?? []).map(status => ({ action: status, label: `Move to ${status}` }));
      case "invitation-revoke": return row.revoked_at || row.accepted_at ? [] : [{ action: "revoke", label: "Revoke invitation" }];
      case "member-update": return [{ action: "update", label: "Save access" }];
      default: return [];
    }
  }

  async function runInvoicePayment(row: Record<string, unknown>) {
    const id = String(row.id);
    const accountId = Number(financialAccountIds[id]);
    const amount = Number(financialAmounts[id]);
    if (!Number.isInteger(accountId) || accountId <= 0 || !Number.isFinite(amount) || amount <= 0) {
      toast.error("Enter a valid payment account ID and payment amount.");
      return;
    }
    setActionPending(id + ":payment");
    try {
      await apiRequest(`/accounting/invoices/${encodeURIComponent(id)}/payments`, {
        method: "POST",
        body: { payment_account_id: accountId, amount, payment_date: new Date().toISOString().slice(0, 10), reference: financialReferences[id] ?? "", idempotency_key: `oc-payment-${crypto.randomUUID()}` },
      });
      toast.success("Invoice payment recorded and posted to the ledger.");
      await qc.invalidateQueries({ queryKey: ["workspace-module", module] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setActionPending(null);
    }
  }

  async function createRecord(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      if (config.create === "contact") {
        await apiRequest("/crm/contacts", { method: "POST", body: { full_name: name.trim(), email: email.trim() || null, company: company.trim() || null } });
      } else if (config.create === "product") {
        await apiRequest("/inventory/products", { method: "POST", body: { sku: sku.trim(), name: name.trim(), unit: "unit", sale_price: Number(price), cost_price: 0, tax_rate: 0, description: "" } });
      } else if (config.create === "programme-resource" && config.programmeDomain && config.programmeKind) {
        const parsedConfig = JSON.parse(resourceConfig) as Record<string, unknown>;
        const parsedMetadata = JSON.parse(resourceMetadata) as Record<string, unknown>;
        await apiRequest(`/platform/programme/${config.programmeDomain}/${config.programmeKind}`, { method: "POST", body: { key: resourceKey.trim(), name: name.trim(), config: parsedConfig, metadata: parsedMetadata } });
      } else if (config.create === "invitation") {
        const result = await apiRequest<{ invitation_token?: string }>("/invitations", { method: "POST", body: { email: inviteEmail.trim(), role: inviteRole, branch_scope: inviteBranchScope.trim() } });
        setInvitationToken(result.invitation_token ?? "");
      } else if (config.create === "api-key") {
        const result = await apiRequest<{ secret?: string }>("/developer/api-keys", { method: "POST", body: { organization_id: Number(organizationId), name: name.trim(), environment: apiKeyEnvironment, scopes: ["organization:read"], expires_in_days: Number(apiKeyExpiry) } });
        setOneTimeSecret(result.secret ?? "");
      }
      toast.success(config.create === "invitation" ? "Invitation created" : config.create === "api-key" ? "API key issued" : "Record created");
      setFormOpen(false); setName(""); setEmail(""); setCompany(""); setSku(""); setPrice(""); setResourceKey(""); setResourceConfig("{}"); setResourceMetadata("{}"); setInviteEmail(""); setInviteRole("staff"); setInviteBranchScope("*");
      await qc.invalidateQueries({ queryKey: ["workspace-module", module] });
    } catch (error) { toast.error(error instanceof SyntaxError ? "Configuration and metadata must be valid JSON objects." : describeApiError(error)); }
  }

  if (!config) return <SiteLayout><Section><EmptyNotice title="Module not found" body="Choose a module from your workspace." action={<Link to="/app" className="text-primary underline">Back to workspace</Link>} /></Section></SiteLayout>;
  return <SiteLayout>
    <PageHero eyebrow="Customer workspace" title={config.title} intro={config.description}>
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4" /> Back to workspace</Link>
    </PageHero>
    <Section>
      {!token ? <EmptyNotice title="Sign in required" body="This module requires an authenticated OneCore account." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /> :
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground"><Database className="size-4" /> Live OneCore API · tenant-scoped</div>
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => query.refetch()} disabled={query.isFetching}><RefreshCw className={query.isFetching ? "mr-2 size-4 animate-spin" : "mr-2 size-4"} /> Refresh</Button>
            {config.create && <Button onClick={() => setFormOpen(!formOpen)}><Plus className="mr-2 size-4" /> {config.createLabel ?? "Add record"}</Button>}
          </div>
        </div>
        {formOpen && <form onSubmit={createRecord} className="grid gap-3 rounded-xl border bg-card p-5 md:grid-cols-2">
          {config.create === "invitation" ? <>
            <label className="text-sm">Member email<input required type="email" value={inviteEmail} onChange={e=>setInviteEmail(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="text-sm">Organization role<select value={inviteRole} onChange={e=>setInviteRole(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="staff">Staff</option><option value="viewer">Viewer</option><option value="manager">Manager</option><option value="branch_admin">Branch admin</option><option value="accountant">Accountant</option><option value="hr_admin">HR admin</option><option value="hr_manager">HR manager</option><option value="payroll_manager">Payroll manager</option><option value="payroll_approver">Payroll approver</option><option value="payroll_payment">Payroll payment</option><option value="payroll_accounting">Payroll accounting</option><option value="sacco_officer">SACCO officer</option><option value="sacco_manager">SACCO manager</option><option value="sacco_kyc_approver">SACCO KYC approver</option><option value="sacco_treasurer">SACCO treasurer</option><option value="sacco_auditor">SACCO auditor</option><option value="org_admin">Organization admin</option></select></label>
            <label className="text-sm md:col-span-2">Branch scope<input value={inviteBranchScope} onChange={e=>setInviteBranchScope(e.target.value)} placeholder="* or comma-separated branch IDs" className="mt-1 h-10 w-full rounded-md border bg-background px-3" /><span className="text-xs text-muted-foreground">The backend validates that every branch belongs to this organization. Use * for all branches.</span></label>
          </> : config.create === "api-key" ? <>
            <label className="text-sm md:col-span-2">Key name<input required minLength={2} value={name} onChange={e=>setName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="text-sm">Environment<select value={apiKeyEnvironment} onChange={e=>setApiKeyEnvironment(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="sandbox">Sandbox</option><option value="production">Production</option></select></label>
            <label className="text-sm">Expiry (days)<input required type="number" min="1" max="365" value={apiKeyExpiry} onChange={e=>setApiKeyExpiry(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
          </> : config.create === "programme-resource" ? <>
            <label className="text-sm">Unique key<input required minLength={2} value={resourceKey} onChange={e=>setResourceKey(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="text-sm">Name<input required minLength={2} value={name} onChange={e=>setName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="text-sm md:col-span-2">Configuration JSON<textarea required rows={5} value={resourceConfig} onChange={e=>setResourceConfig(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs" /></label>
            <label className="text-sm md:col-span-2">Metadata JSON<textarea required rows={3} value={resourceMetadata} onChange={e=>setResourceMetadata(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs" /></label>
          </> : <>
            <label className="text-sm">Name<input required value={name} onChange={e=>setName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            {config.create === "contact" ? <>
              <label className="text-sm">Email<input type="email" value={email} onChange={e=>setEmail(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
              <label className="text-sm">Company<input value={company} onChange={e=>setCompany(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            </> : <>
              <label className="text-sm">SKU<input required value={sku} onChange={e=>setSku(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
              <label className="text-sm">Sale price<input required type="number" min="0" step="0.01" value={price} onChange={e=>setPrice(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            </>}
          </>}
          <div className="flex items-end gap-2"><Button type="submit">Save to OneCore</Button><Button type="button" variant="outline" onClick={()=>setFormOpen(false)}>Cancel</Button></div>
        </form>}
        {invitationToken && module === "customer-invitations" && <div className="rounded-xl border border-primary/30 bg-card p-4"><p className="font-semibold">Invitation token — shown once</p><p className="mt-1 text-sm text-muted-foreground">The backend returned this token once. Deliver it to the invited user through your approved secure channel; it is not emailed automatically by this screen.</p><code className="mt-3 block break-all rounded bg-muted p-3 text-xs">{invitationToken}</code><Button size="sm" variant="outline" className="mt-3" onClick={()=>setInvitationToken("")}>Dismiss token</Button></div>}
        {oneTimeSecret && module === "developer-api-keys" && <div className="rounded-xl border border-primary/30 bg-card p-4"><p className="font-semibold">API key secret — shown once</p><p className="mt-1 text-sm text-muted-foreground">Copy and store this key in your secret manager now. OneCore stores only its hash and cannot reveal it again.</p><code className="mt-3 block break-all rounded bg-muted p-3 text-xs">{oneTimeSecret}</code><Button size="sm" variant="outline" className="mt-3" onClick={()=>setOneTimeSecret("")}>Dismiss secret</Button></div>}
        {query.isPending ? <div className="rounded-xl border bg-card p-8 text-sm text-muted-foreground">Loading records from OneCore…</div> :
         query.isError ? <div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><p className="font-semibold">The API did not return this module.</p><p className="mt-2 text-sm text-muted-foreground">{describeApiError(query.error)}</p></div> :
         rows.length === 0 ? <EmptyNotice title="No records yet" body="The connected OneCore API returned no records for this organization. New records will appear here after they are created." /> :
         <div className="overflow-x-auto rounded-xl border bg-card"><table className="w-full min-w-[720px] text-left text-sm"><thead className="bg-muted/60"><tr>{config.columns.map(col=><th key={col} className="px-4 py-3 font-semibold capitalize">{col.replaceAll("_"," ")}</th>)}{config.rowAction && <th className="px-4 py-3 font-semibold">Workflow</th>}</tr></thead><tbody>{rows.map((row,i)=><tr key={String(row.id ?? i)} className="border-t">{config.columns.map(col=><td key={col} className="max-w-[280px] truncate px-4 py-3">{row[col] == null ? "—" : typeof row[col] === "object" ? JSON.stringify(row[col]) : String(row[col])}</td>)}{config.rowAction && <td className="px-4 py-3"><div className="flex flex-col items-start gap-2">{config.rowAction === "lead-stage" ? <select aria-label={`Stage for lead ${row.id}`} className="h-9 rounded-md border bg-background px-2" value={selectedStages[String(row.id)] ?? String(row.stage ?? "new")} onChange={e=>setSelectedStages(current=>({...current,[String(row.id)]:e.target.value}))}><option value="new">New</option><option value="qualified">Qualified</option><option value="proposal">Proposal</option><option value="negotiation">Negotiation</option><option value="won">Won</option><option value="lost">Lost</option></select> : null}{config.rowAction === "programme-transition" ? <input aria-label={`Reason for ${row.name}`} placeholder="Reason for transition (min 3 chars)" value={transitionReasons[String(row.id)] ?? ""} onChange={e=>setTransitionReasons(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs" /> : null}{config.rowAction === "member-update" ? <div className="grid min-w-[190px] gap-1"><select aria-label={`Role for ${row.email}`} value={memberRoles[String(row.id)] ?? String(row.role)} onChange={e=>setMemberRoles(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"><option value="org_admin">Organization admin</option><option value="branch_admin">Branch admin</option><option value="manager">Manager</option><option value="accountant">Accountant</option><option value="staff">Staff</option><option value="viewer">Viewer</option><option value="hr_admin">HR admin</option><option value="hr_manager">HR manager</option><option value="payroll_manager">Payroll manager</option><option value="payroll_approver">Payroll approver</option><option value="payroll_payment">Payroll payment</option><option value="payroll_accounting">Payroll accounting</option><option value="sacco_officer">SACCO officer</option><option value="sacco_manager">SACCO manager</option><option value="sacco_kyc_approver">SACCO KYC approver</option><option value="sacco_treasurer">SACCO treasurer</option><option value="sacco_auditor">SACCO auditor</option></select><input aria-label={`Branch scope for ${row.email}`} value={memberScopes[String(row.id)] ?? String(row.branch_scope ?? "*")} onChange={e=>setMemberScopes(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs" placeholder="* or branch IDs"/><label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={memberActive[String(row.id)] ?? Boolean(row.is_active)} onChange={e=>setMemberActive(v=>({...v,[String(row.id)]:e.target.checked}))}/> Active membership</label></div> : null}{actionsFor(row).map(item => <Button key={item.action} size="sm" variant="outline" disabled={actionPending === String(row.id + ":" + item.action)} onClick={()=>void runRowAction(row,item.action)}>{actionPending === String(row.id + ":" + item.action) ? "Saving…" : item.label}</Button>)}{config.rowAction === "invoice" && ["posted","partially_paid"].includes(String(row.status)) && Number(row.balance) > 0 ? <div className="grid min-w-[230px] gap-1"><input aria-label="Payment account ID" type="number" min="1" placeholder="Payment account ID" value={financialAccountIds[String(row.id)] ?? ""} onChange={e=>setFinancialAccountIds(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"/><input aria-label="Payment amount" type="number" min="0.01" max={String(row.balance)} step="0.01" placeholder={`Amount (balance ${row.balance})`} value={financialAmounts[String(row.id)] ?? ""} onChange={e=>setFinancialAmounts(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"/><input aria-label="Payment reference" placeholder="Payment reference" value={financialReferences[String(row.id)] ?? ""} onChange={e=>setFinancialReferences(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"/><Button size="sm" disabled={actionPending === String(row.id + ":payment")} onClick={()=>void runInvoicePayment(row)}>{actionPending === String(row.id + ":payment") ? "Saving…" : "Record payment"}</Button></div> : null}{config.rowAction === "credit-refund" && row.status === "posted" ? <div className="grid min-w-[230px] gap-1"><input aria-label="Refund payment account ID" type="number" min="1" placeholder="Cash/bank account ID" value={financialAccountIds[String(row.id)] ?? ""} onChange={e=>setFinancialAccountIds(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"/><input aria-label="Refund amount" type="number" min="0.01" max={String(row.total)} step="0.01" placeholder={`Refund amount (max ${row.total})`} value={financialAmounts[String(row.id)] ?? ""} onChange={e=>setFinancialAmounts(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"/><input aria-label="Refund reference" placeholder="Refund reference" value={financialReferences[String(row.id)] ?? ""} onChange={e=>setFinancialReferences(v=>({...v,[String(row.id)]:e.target.value}))} className="h-8 rounded-md border bg-background px-2 text-xs"/><Button size="sm" disabled={actionPending === String(row.id + ":refund")} onClick={()=>void runRowAction(row,"refund")}>{actionPending === String(row.id + ":refund") ? "Saving…" : "Post refund"}</Button></div> : null}</div></td>}</tr>)}</tbody></table></div>}
        <p className="flex items-center gap-2 text-xs text-muted-foreground"><ShieldCheck className="size-4" /> Data is requested from the selected organization context. Access is enforced by the OneCore API.</p>
      </div>}
    </Section>
  </SiteLayout>;
}
