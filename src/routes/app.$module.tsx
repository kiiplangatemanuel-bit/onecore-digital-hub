import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw, Plus, Database, ShieldCheck, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type ModuleConfig = { title: string; description: string; endpoint: string; columns: string[]; create?: "contact" | "product"; rowAction?: "lead-stage" | "activity-complete" };
const modules: Record<string, ModuleConfig> = {
  crm: { title: "CRM & Sales", description: "Live contacts, leads, quotes, orders and sales pipeline records.", endpoint: "/crm/contacts", columns: ["id","full_name","email","phone","company"], create: "contact" },
  inventory: { title: "Inventory", description: "Live product catalogue and stock ledger data.", endpoint: "/inventory/products", columns: ["id","sku","name","unit","sale_price","cost_price","tax_rate"], create: "product" },
  billing: { title: "Billing & Invoices", description: "Receivables, payables, invoice balances and approval states.", endpoint: "/accounting/invoices", columns: ["id","invoice_number","invoice_type","issue_date","due_date","currency","total","amount_paid","balance","status","approval_status"] },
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
  "hr-leave": { title: "Leave Management", description: "Employee leave requests and approval states.", endpoint: "/hr/leave-requests", columns: ["id","employee_id","leave_type","start_date","end_date","status","reason"] },
  "payroll-runs": { title: "Payroll Runs", description: "Payroll run lifecycle and totals.", endpoint: "/payroll/runs", columns: ["id","period_start","period_end","status","gross_total","net_total","created_at"] },
  "inventory-warehouses": { title: "Warehouses", description: "Warehouse locations from inventory operations.", endpoint: "/inventory/warehouses", columns: ["id","name","code","branch_id","is_active"] },
  "inventory-transfers": { title: "Stock Transfers", description: "Warehouse transfer requests and fulfillment states.", endpoint: "/inventory/transfers", columns: ["id","transfer_number","source_warehouse_id","destination_warehouse_id","status","created_at"] },
  "procurement-suppliers": { title: "Suppliers", description: "Supplier records connected to procurement.", endpoint: "/procurement/suppliers", columns: ["id","name","email","phone","tax_pin","status"] },
  "procurement-receipts": { title: "Goods Receipts", description: "Goods receipt and inspection records.", endpoint: "/procurement/goods-receipts", columns: ["id","receipt_number","purchase_order_id","status","received_at","created_at"] },
  "procurement-settlements": { title: "Supplier Settlements", description: "Supplier settlement and verification lifecycle.", endpoint: "/procurement/supplier-settlements", columns: ["id","supplier_id","amount","currency","status","created_at"] },
  school: { title: "School Management", description: "Live school operations summary for the active organization.", endpoint: "/school/dashboard", columns: ["learners","active_learners","classes","assessments","published_report_cards","fee_charges","fee_outstanding","fee_collections"] },
  healthcare: { title: "Hospital Operations", description: "Ward resources with healthcare permissions enforced by the API.", endpoint: "/healthcare/wards", columns: ["id","name","code","branch_id","status","capacity"] },
  pharmacy: { title: "Pharmacy", description: "Active medicine catalogue from the pharmacy service.", endpoint: "/pharmacy/medicines", columns: ["id","name","code","generic_name","form","strength","status"] },
  laboratory: { title: "Laboratory", description: "Configured laboratory tests from the laboratory service.", endpoint: "/lab/tests", columns: ["id","name","code","category","sample_type","is_active"] },
  sacco: { title: "SACCO & Microfinance", description: "Member records from the tenant-scoped SACCO service.", endpoint: "/sacco/members", columns: ["id","member_number","full_name","status","branch_id","created_at"] },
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
  const query = useQuery({
    queryKey: ["workspace-module", module],
    queryFn: () => apiRequest<unknown>(config.endpoint),
    enabled: !!token && !!config,
    retry: false,
  });
  const rows = useMemo(() => {
    const value = query.data;
    if (Array.isArray(value)) return value as Record<string, unknown>[];
    if (value && typeof value === "object" && Array.isArray((value as { items?: unknown }).items)) return (value as { items: Record<string, unknown>[] }).items;
    if (value && typeof value === "object") return [value as Record<string, unknown>];
    return [];
  }, [query.data]);

  async function runRowAction(row: Record<string, unknown>) {
    if (!config?.rowAction || row.id == null) return;
    const id = String(row.id);
    setActionPending(id);
    try {
      if (config.rowAction === "lead-stage") {
        const stage = selectedStages[id] ?? String(row.stage ?? "new");
        const nextStep = String(row.next_step ?? "");
        await apiRequest(`/crm/leads/${encodeURIComponent(id)}/stage`, {
          method: "PATCH",
          body: { stage, next_step: nextStep },
        });
      } else {
        await apiRequest(`/crm/activities/${encodeURIComponent(id)}/complete`, { method: "POST" });
      }
      toast.success(config.rowAction === "lead-stage" ? "Lead stage updated" : "Activity marked complete");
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
      }
      toast.success("Record created");
      setFormOpen(false); setName(""); setEmail(""); setCompany(""); setSku(""); setPrice("");
      await qc.invalidateQueries({ queryKey: ["workspace-module", module] });
    } catch (error) { toast.error(describeApiError(error)); }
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
            {config.create && <Button onClick={() => setFormOpen(!formOpen)}><Plus className="mr-2 size-4" /> Add record</Button>}
          </div>
        </div>
        {formOpen && <form onSubmit={createRecord} className="grid gap-3 rounded-xl border bg-card p-5 md:grid-cols-2">
          <label className="text-sm">Name<input required value={name} onChange={e=>setName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
          {config.create === "contact" ? <>
            <label className="text-sm">Email<input type="email" value={email} onChange={e=>setEmail(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="text-sm">Company<input value={company} onChange={e=>setCompany(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
          </> : <>
            <label className="text-sm">SKU<input required value={sku} onChange={e=>setSku(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="text-sm">Sale price<input required type="number" min="0" step="0.01" value={price} onChange={e=>setPrice(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
          </>}
          <div className="flex items-end gap-2"><Button type="submit">Save to OneCore</Button><Button type="button" variant="outline" onClick={()=>setFormOpen(false)}>Cancel</Button></div>
        </form>}
        {query.isPending ? <div className="rounded-xl border bg-card p-8 text-sm text-muted-foreground">Loading records from OneCore…</div> :
         query.isError ? <div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><p className="font-semibold">The API did not return this module.</p><p className="mt-2 text-sm text-muted-foreground">{describeApiError(query.error)}</p></div> :
         rows.length === 0 ? <EmptyNotice title="No records yet" body="The connected OneCore API returned no records for this organization. New records will appear here after they are created." /> :
         <div className="overflow-x-auto rounded-xl border bg-card"><table className="w-full min-w-[720px] text-left text-sm"><thead className="bg-muted/60"><tr>{config.columns.map(col=><th key={col} className="px-4 py-3 font-semibold capitalize">{col.replaceAll("_"," ")}</th>)}{config.rowAction && <th className="px-4 py-3 font-semibold">Workflow</th>}</tr></thead><tbody>{rows.map((row,i)=><tr key={String(row.id ?? i)} className="border-t">{config.columns.map(col=><td key={col} className="max-w-[280px] truncate px-4 py-3">{row[col] == null ? "—" : typeof row[col] === "object" ? JSON.stringify(row[col]) : String(row[col])}</td>)}{config.rowAction && <td className="px-4 py-3"><div className="flex items-center gap-2">{config.rowAction === "lead-stage" ? <select aria-label={`Stage for lead ${row.id}`} className="h-9 rounded-md border bg-background px-2" value={selectedStages[String(row.id)] ?? String(row.stage ?? "new")} onChange={e=>setSelectedStages(current=>({...current,[String(row.id)]:e.target.value}))}><option value="new">New</option><option value="qualified">Qualified</option><option value="proposal">Proposal</option><option value="negotiation">Negotiation</option><option value="won">Won</option><option value="lost">Lost</option></select> : null}<Button size="sm" variant="outline" disabled={actionPending === String(row.id) || (config.rowAction === "activity-complete" && !!row.completed_at)} onClick={()=>void runRowAction(row)}>{actionPending === String(row.id) ? "Saving…" : config.rowAction === "lead-stage" ? "Update stage" : <><CheckCircle2 className="mr-1 size-4" /> Complete</>}</Button></div></td>}</tr>)}</tbody></table></div>}
        <p className="flex items-center gap-2 text-xs text-muted-foreground"><ShieldCheck className="size-4" /> Data is requested from the selected organization context. Access is enforced by the OneCore API.</p>
      </div>}
    </Section>
  </SiteLayout>;
}
