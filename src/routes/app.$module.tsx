import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw, Plus, Database, ShieldCheck, Play, Upload, Download, KeyRound, Users, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, apiUpload, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Action = { label: string; method?: string; path: string; body?: string };
type Resource = { id: string; label: string; endpoint: string | ((org: string) => string); createPath?: string; payload?: string; actions?: Action[] };
type ModuleConfig = { title: string; description: string; resources: Resource[] };

const json = (value: unknown) => JSON.stringify(value, null, 2);
const resource = (id: string, label: string, endpoint: string, createPath?: string, payload?: unknown, actions: Action[] = []): Resource =>
  ({ id, label, endpoint, createPath, payload: payload ? json(payload) : "{}", actions });
const modules: Record<string, ModuleConfig> = {
  billing: { title: "Billing & Subscriptions", description: "Manage subscriptions, invoice approvals, receivables, payables and payment records.", resources: [
    resource("invoices","Invoices","/accounting/invoices","/accounting/invoices",{invoice_type:"receivable",contact_id:1,invoice_number:"INV-2026-001",issue_date:"2026-11-13",due_date:"2026-12-13",currency:"KES",control_account_id:1,lines:[{description:"Service",quantity:"1",unit_price:"1000",account_id:1,tax_rate:"0"}]},[
      {label:"Submit for approval",path:"/accounting/invoices/{id}/submit-for-approval"},
      {label:"Post invoice",path:"/accounting/invoices/{id}/post"},
      {label:"Cancel invoice",path:"/accounting/invoices/{id}/cancel"},
      {label:"Record payment",path:"/accounting/invoices/{id}/payments",body:json({payment_account_id:1,amount:"1000.00",payment_date:"2026-11-13",reference:"BANK-REF",idempotency_key:"replace-with-unique-key"})},
      {label:"Approval decision",path:"/accounting/invoices/{id}/approval-decision",body:json({decision:"approved",note:"Reviewed"})}
    ]),
    resource("aging","Receivables & Payables Aging","/accounting/aging"),
    resource("plans","Available Subscription Plans","/subscription-plans"),
    resource("subscription","Current & Previous Subscriptions","/subscriptions/current","/subscriptions",{plan_id:1,auto_renew:false}),
    resource("subscription-payments","Subscription Payment Records","/subscriptions/payments","",{},[
      {label:"Submit payment reference",path:"/subscriptions/{id}/payments",body:json({method:"mpesa",external_reference:"REPLACE-MPESA-RECEIPT",idempotency_key:"replace-with-unique-key"})}
    ])
  ]},
  finance: { title:"Finance & Accounting", description:"Use your chart of accounts, journals, financial statements, bank reconciliation and multi-currency controls.", resources:[
    resource("accounts","Chart of Accounts","/accounting/accounts","/accounting/accounts",{code:"1000",name:"Cash at Bank",account_type:"asset"}),
    resource("journals","Journal Entries","/accounting/journals","/accounting/journals",{entry_date:"2026-11-13",reference:"JV-001",memo:"Opening journal",lines:[{account_id:1,description:"Debit",debit:"1000.00",credit:"0"},{account_id:2,description:"Credit",debit:"0",credit:"1000.00"}]}),
    resource("trial-balance","Trial Balance","/accounting/trial-balance"),
    resource("statements","Financial Statements","/accounting/financial-statements"),
    resource("cash-flow","Cash Flow","/accounting/cash-flow?start_date=2026-01-01&end_date=2026-12-31"),
    resource("fx-rates","FX Rates","/accounting/fx/rates","/accounting/fx/rates",{base_currency:"KES",quote_currency:"USD",rate:"129.50",source:"Treasury"}),
    resource("fx-postings","FX Postings","/accounting/fx/postings","/accounting/fx/postings",{transaction_date:"2026-11-13",source_currency:"USD",target_currency:"KES",source_amount:"100",rate:"129.50",reference:"FX-001"}),
    resource("fx-revaluations","FX Revaluations","/accounting/fx/revaluations","/accounting/fx/revaluations",{as_of_date:"2026-11-13"}),
    resource("bank-statements","Bank Statements","/accounting/bank-statements","/accounting/bank-statements",{bank_account_id:1,statement_reference:"BANK-001",start_date:"2026-11-01",end_date:"2026-11-30",opening_balance:"0",closing_balance:"0",lines:[]},[{label:"Reconcile statement",path:"/accounting/bank-statements/{id}/reconcile"}]),
    resource("fiscal-periods","Fiscal Periods","/accounting/fiscal-periods","/accounting/fiscal-periods",{name:"FY2026",start_date:"2026-01-01",end_date:"2026-12-31"})
  ]},
  hr: { title:"HR & Payroll", description:"Employee administration, leave, attendance, payroll runs, statutory batches and payment controls.", resources:[
    resource("employees","Employees","/hr/employees","/hr/employees",{employee_number:"EMP-001",first_name:"First",last_name:"Last",email:"employee@example.com",phone:"+254700000000",employment_type:"full_time",hire_date:"2026-01-01"}),
    resource("leave","Leave Requests","/hr/leave-requests","",{},[{label:"Approve or reject leave",path:"/hr/leave-requests/{id}/decision",body:json({decision:"approved",review_note:"Approved"})}]),
    resource("attendance","Attendance","/hr/attendance","/hr/attendance",{employee_id:1,work_date:"2026-11-13",clock_in:"08:00",clock_out:"17:00"},[{label:"Approve or reject attendance",path:"/hr/attendance/{id}/decision",body:json({decision:"approved",review_note:"Reviewed"})}]),
    resource("rule-sets","Payroll Rule Sets","/payroll/rule-sets","/payroll/rule-sets",{name:"2026 approved payroll rules",effective_from:"2026-01-01",source_references:[]},[
      {label:"Submit rule set",path:"/payroll/rule-sets/{id}/submit"},{label:"Approve rule set",path:"/payroll/rule-sets/{id}/approve"}
    ]),
    resource("payroll-runs","Payroll Runs","/payroll/runs","/payroll/runs",{period_start:"2026-11-01",period_end:"2026-11-30",payment_date:"2026-11-30",rule_set_id:1},[
      {label:"Submit payroll",path:"/payroll/runs/{id}/submit"},{label:"Approve payroll",path:"/payroll/runs/{id}/approve"},
      {label:"Mark paid",path:"/payroll/runs/{id}/mark-paid",body:json({payment_reference:"BANK-REF",payment_date:"2026-11-30"})},
      {label:"Post to accounting",path:"/payroll/runs/{id}/post-to-accounting"}
    ]),
    resource("payment-batches","Payroll Payment Batches","/payroll/payment-batches","/payroll/payment-batches",{payroll_run_id:1,payment_date:"2026-11-30",currency:"KES"},[
      {label:"Submit batch",path:"/payroll/payment-batches/{id}/submit"},{label:"Approve batch",path:"/payroll/payment-batches/{id}/approve"},
      {label:"Cancel batch",path:"/payroll/payment-batches/{id}/cancel"}
    ]),
    resource("statutory","Statutory Remittance Batches","/payroll/statutory-batches","/payroll/statutory-batches",{period_start:"2026-11-01",period_end:"2026-11-30",scheme:"SHA"},[
      {label:"Submit batch",path:"/payroll/statutory-batches/{id}/submit"},{label:"Approve batch",path:"/payroll/statutory-batches/{id}/approve"},
      {label:"Record confirmed payment",path:"/payroll/statutory-batches/{id}/record-payment",body:json({payment_reference:"BANK-REF",payment_date:"2026-11-30",amount:"1000.00"})}
    ])
  ]},
  crm: { title:"CRM & Sales", description:"Manage contacts, leads, activities, quotes, orders, campaigns and sales forecasts.", resources:[
    resource("contacts","Contacts","/crm/contacts","/crm/contacts",{full_name:"Customer Name",email:"customer@example.com",phone:"+254700000000",company:"Customer Company",notes:""}),
    resource("leads","Leads & Pipeline","/crm/leads","/crm/leads",{title:"New opportunity",source:"website",stage:"new",estimated_value:"10000",currency:"KES",next_step:"Contact prospect"},[
      {label:"Update lead stage",method:"PATCH",path:"/crm/leads/{id}/stage",body:json({stage:"qualified"})}
    ]),
    resource("activities","Activities","/crm/activities","/crm/activities",{activity_type:"call",subject:"Follow up",notes:"Discuss proposal"}),
    resource("quotes","Quotes","/crm/quotes","/crm/quotes",{contact_id:1,currency:"KES",valid_until:"2026-12-13",lines:[{description:"Service",quantity:"1",unit_price:"1000"}]},[
      {label:"Issue quote",path:"/crm/quotes/{id}/issue"},{label:"Accept quote",path:"/crm/quotes/{id}/accept"},
      {label:"Convert to order",path:"/crm/quotes/{id}/convert-to-order"}
    ]),
    resource("orders","Sales Orders","/crm/orders"),
    resource("campaigns","Campaigns","/crm/campaigns","/crm/campaigns",{name:"Campaign",channel:"email",subject:"Campaign subject",body:"Campaign message"}),
    resource("forecast","Sales Forecast","/crm/forecast")
  ]},
  inventory: { title:"Inventory Management", description:"Manage products, stock movements, warehouses, transfers, reservations, stocktakes and replenishment.", resources:[
    resource("products","Products","/inventory/products","/inventory/products",{sku:"SKU-001",name:"Product",description:"",unit:"unit",sale_price:"100",cost_price:"70",tax_rate:"0"},[{label:"Update cost price",method:"PATCH",path:"/inventory/products/{id}/cost-price",body:json({cost_price:"70.00",reason:"Supplier invoice update"})},{label:"Update tax rate",method:"PATCH",path:"/inventory/products/{id}/tax-rate",body:json({tax_rate:"16.0000"})}]),
    resource("stock","Stock Balances","/inventory/stock"),
    resource("movements","Stock Movements","/inventory/movements","/inventory/movements",{product_id:1,movement_type:"adjustment",quantity:"1",reference:"ADJ-001",notes:"Count adjustment"}),
    resource("warehouses","Warehouses","/inventory/warehouses","/inventory/warehouses",{code:"MAIN",name:"Main Warehouse",branch_id:null}),
    resource("transfers","Stock Transfers","/inventory/transfers","/inventory/transfers",{source_warehouse_id:1,destination_warehouse_id:2,lines:[{product_id:1,quantity:"1"}]},[
      {label:"Dispatch transfer",path:"/inventory/transfers/{id}/dispatch",body:json({reference:"TR-001"})},
      {label:"Receive transfer",path:"/inventory/transfers/{id}/receive"}
    ]),
    resource("reservations","Reservations","/inventory/reservations","/inventory/reservations",{product_id:1,warehouse_id:1,quantity:"1",reference:"RES-001"},[
      {label:"Consume reservation",path:"/inventory/reservations/{id}/consume"},{label:"Release reservation",path:"/inventory/reservations/{id}/release"}
    ]),
    resource("batches","Inventory Batches","/inventory/batches","/inventory/batches",{product_id:1,warehouse_id:1,batch_number:"BATCH-001",quantity_received:"10",unit_cost:"70",received_at:"2026-11-13"}),
    resource("stocktakes","Stocktakes","/inventory/stocktakes","/inventory/stocktakes",{warehouse_id:1,stocktake_date:"2026-11-13",lines:[{product_id:1,counted_quantity:"10"}]},[
      {label:"Approve stocktake",path:"/inventory/stocktakes/{id}/approve"}
    ]),
    resource("replenishment","Replenishment","/inventory/replenishment"),
    resource("valuation","Inventory Valuation","/inventory/valuation"),
    resource("alerts","Inventory Alerts","/inventory/alerts")
  ]},
  pos: { title:"Point of Sale", description:"Operate retail shifts, catalogue, customers, device approvals, settlement and reconciliation.", resources:[
    resource("catalog","POS Catalogue","/pos/catalog"),
    resource("current","Current Shift","/pos/shifts/current","/pos/shifts/open",{branch_id:"REPLACE-WITH-BRANCH-ID",opening_cash:"0"},[{label:"Close shift",path:"/pos/shifts/{id}/close",body:json({closing_cash:"0.00",cash_count:{"1":0},note:"Shift closed"})},{label:"Review shift",path:"/pos/shifts/{id}/review",body:json({decision:"approved",note:"Reconciled"})}]),
    resource("report","POS Operations Report","/pos/operations/report"),
    resource("devices","POS Devices","/pos/devices","/pos/devices",{branch_id:"",device_name:"POS Terminal",device_type:"terminal"},[
      {label:"Approve device",path:"/pos/devices/{id}/approve"},{label:"Revoke device",path:"/pos/devices/{id}/revoke"}
    ]),
    resource("customers","POS Customers","/pos/customers","/pos/customers",{full_name:"Customer",phone:"+254700000000",email:"customer@example.com"}),
    resource("sync","Offline Sync Monitor","/pos/sync/monitor"),
    resource("conflicts","Offline Conflicts","/pos/conflicts")
  ]},
  procurement: { title:"Procurement", description:"Supplier management, requisitions, purchase orders, goods receiving, settlements and reconciliation.", resources:[
    resource("suppliers","Suppliers","/procurement/suppliers","/procurement/suppliers",{name:"Supplier",email:"supplier@example.com",phone:"+254700000000",tax_pin:""}),
    resource("orders","Purchase Orders","/procurement/orders","/procurement/orders",{supplier_id:1,currency:"KES",notes:"",lines:[{product_id:1,description:"Goods",quantity:"1",unit_price:"1000"}]},[
      {label:"Approve order",path:"/procurement/orders/{id}/approve"},{label:"Cancel order",path:"/procurement/orders/{id}/cancel"},
      {label:"Create goods receipt",path:"/procurement/orders/{id}/goods-receipts",body:json({received_at:"2026-11-13",lines:[{purchase_order_line_id:1,quantity_received:"1"}]})}
    ]),
    resource("requisitions","Requisitions","/procurement/requisitions","/procurement/requisitions",{purpose:"Office supplies",required_by:"2026-12-01",lines:[{description:"Supplies",quantity:"1",unit:"unit"}]},[
      {label:"Submit requisition",path:"/procurement/requisitions/{id}/submit"},{label:"Approve requisition",path:"/procurement/requisitions/{id}/approve"},
      {label:"Reject requisition",path:"/procurement/requisitions/{id}/reject",body:json({reason:"Rejected"})}
    ]),
    resource("receipts","Goods Receipts","/procurement/goods-receipts"),
    resource("settlements","Supplier Settlements","/procurement/supplier-settlements","/procurement/supplier-settlements",{supplier_id:1,amount:"1000",currency:"KES",payment_method:"bank",reference:"PAY-001"}),
    resource("delegations","Approval Delegations","/procurement/approval-delegations","/procurement/approval-delegations",{delegate_user_id:1,starts_at:"2026-11-13T00:00:00Z",ends_at:"2026-11-20T00:00:00Z",scope:"purchase_order"}),
    resource("reconciliation","Procurement Reconciliation","/procurement/accounting-reconciliation")
  ]},
  documents: { title:"Files & Document Management", description:"Private organization folders and files with malware scanning, controlled downloads and expiring share links.", resources:[
    resource("files","Files & Folders","/files","/files/folders",{name:"New folder",parent_id:null},[
      {label:"Download file",method:"GET",path:"/files/{id}/download"},{label:"List file versions",method:"GET",path:"/files/{id}/versions"},{label:"Rename or move",method:"PATCH",path:"/files/{id}",body:json({name:"renamed-document.pdf",parent_id:null})},{label:"Create expiring share",path:"/files/{id}/shares",body:json({expires_in_hours:24,max_downloads:1})},
      {label:"Delete file or folder",method:"DELETE",path:"/files/{id}"}
    ]),
    resource("shares","Active & Revoked Shares","/files/shares","",{},[
      {label:"Revoke share",path:"/files/shares/{id}/revoke"}
    ])
  ]},
  reports: { title:"Reports & Analytics", description:"Live tenant reports, financial statements, forecasts, operational summaries and audit history.", resources:[
    resource("audit","Audit History","/operations/audit?limit=200"),
    resource("statements","Financial Statements","/accounting/financial-statements"),
    resource("aging","Invoice Aging","/accounting/aging"),
    resource("cashflow","Cash Flow","/accounting/cash-flow?start_date=2026-01-01&end_date=2026-12-31"),
    resource("inventory","Inventory Valuation","/inventory/valuation"),
    resource("pos","POS Operations","/pos/operations/report"),
    resource("campaign-roi","Campaign ROI","/crm/campaigns/roi"),
    resource("forecast","Advanced Sales Forecast","/crm/forecast/advanced"),
    resource("supplier-performance","Supplier Performance","/procurement/supplier-performance")
  ]},
  developer: { title:"Developer API Keys", description:"Issue and revoke organization API credentials. Secret values are shown once at creation and are never retrievable later.", resources:[
    {id:"keys",label:"API Keys",endpoint:(org)=>`/developer/api-keys?organization_id=${encodeURIComponent(org)}`,createPath:"/developer/api-keys",payload:json({organization_id:Number(getActiveOrganizationId()),name:"Integration key",environment:"sandbox",scopes:["organization:read"],expires_in_days:90}),actions:[
      {label:"Revoke API key",path:"/developer/api-keys/{id}/revoke"},{label:"View usage",path:"/developer/api-keys/{id}/usage"}
    ]}
  ]},
  "customer-admin": { title:"Customer Administration", description:"Manage organization members, role assignments, branch access, invitations and organization configuration.", resources:[
    resource("members","Organization Members","/members","",{},[
      {label:"Update member role and access",method:"PATCH",path:"/members/{id}",body:json({role:"viewer",branch_scope:"*",is_active:true})}
    ]),
    resource("invitations","Invitations","/invitations","/invitations",{email:"new.member@example.com",role:"staff",branch_scope:"*",expires_in_days:7},[
      {label:"Revoke invitation",method:"DELETE",path:"/invitations/{id}"}
    ]),
    resource("branches","Branches","/branches","/branches",{code:"BR-01",name:"New Branch",address:""}),
    resource("domains","Organization Domains","/domains","/domains",{hostname:"portal.example.com"},[
      {label:"Verify DNS",path:"/domains/{id}/verify"},{label:"Set as primary",path:"/domains/{id}/primary"}
    ])
  ]},
  support: { title:"Support Centre", description:"Create and track support requests for your organization.", resources:[
    resource("tickets","Support Tickets","/support/tickets","/support/tickets",{subject:"Support request",category:"general",message:"Describe your issue"})
  ]}
};

export const Route = createFileRoute("/app/$module")({
  head: ({ params }) => pageHead({ title: "OneCore workspace module", description: "Authenticated OneCore business operations.", path: "/app/" + params.module, noindex: true }),
  component: ModulePage,
});

function rowsFrom(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value as Record<string, unknown>[];
  if (value && typeof value === "object") {
    const obj = value as Record<string, unknown>;
    for (const key of ["items","results","records","data","rows","entries"]) if (Array.isArray(obj[key])) return obj[key] as Record<string, unknown>[];
    return [obj];
  }
  return [];
}

function ModulePage() {
  const { module } = Route.useParams();
  const config = modules[module];
  const token = getAccessToken();
  const org = getActiveOrganizationId() ?? "";
  const qc = useQueryClient();
  const [selected, setSelected] = useState("");
  const [payload, setPayload] = useState(config?.resources[0]?.payload ?? "{}");
  const [targetId, setTargetId] = useState("");
  const [selectedAction, setSelectedAction] = useState(config?.resources[0]?.actions?.[0]?.label ?? "");
  const [actionPayload, setActionPayload] = useState(config?.resources[0]?.actions?.[0]?.body ?? "{}");
  const [file, setFile] = useState<File | null>(null);
  const [versionFile, setVersionFile] = useState<File | null>(null);
  const [versionTargetId, setVersionTargetId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [classification, setClassification] = useState("internal");
  const [resultText, setResultText] = useState("");
  const current = config?.resources.find(x => x.id === (selected || config.resources[0]?.id)) ?? config?.resources[0];
  const endpoint = module === "documents" && current?.id === "files" ? "/files" + (folderId ? "?parent_id=" + encodeURIComponent(folderId) : "") : current ? (typeof current.endpoint === "function" ? current.endpoint(org) : current.endpoint) : "";
  const query = useQuery({
    queryKey: ["workspace-module", module, current?.id, org, folderId],
    queryFn: () => apiRequest<unknown>(endpoint),
    enabled: !!token && !!current && !!org,
    retry: false,
  });
  const rows = useMemo(() => rowsFrom(query.data), [query.data]);
  const columns = useMemo(() => rows.length ? Object.keys(rows[0]).filter(k => !["data","metadata"].includes(k)).slice(0,10) : [], [rows]);
  const actions = current?.actions ?? [];
  const action = actions.find(x => x.label === selectedAction) ?? actions[0];

  async function refresh() { await qc.invalidateQueries({queryKey:["workspace-module",module]}); }
  async function createRecord(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!current?.createPath) return;
    try {
      const body = JSON.parse(payload);
      if (module === "developer") body.organization_id = Number(org);
      const result = await apiRequest<unknown>(current.createPath,{method:"POST",body});
      setResultText(json(result)); toast.success("Saved to the OneCore database"); await refresh();
    } catch (error) { toast.error(error instanceof SyntaxError ? "The JSON payload is invalid" : describeApiError(error)); }
  }
  async function runAction(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!action || !targetId.trim()) return;
    try {
      const path = action.path.replace("{id}",encodeURIComponent(targetId.trim()));
      const body = action.body === undefined ? undefined : JSON.parse(actionPayload);
      const result = await apiRequest<unknown>(path,{method:action.method ?? "POST",...(body === undefined ? {} : {body})});
      setResultText(json(result)); toast.success("OneCore operation completed"); await refresh();
    } catch (error) { toast.error(error instanceof SyntaxError ? "The action JSON is invalid" : describeApiError(error)); }
  }
  async function uploadFile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    try {
      const result = await apiUpload<unknown>("/files/upload" + (targetId.trim() ? "?parent_id="+encodeURIComponent(targetId.trim()) : ""),file,{classification});
      setResultText(json(result)); toast.success("File uploaded and scanned"); setFile(null); await refresh();
    } catch (error) { toast.error(describeApiError(error)); }
  }
  async function uploadVersion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!versionFile || !versionTargetId.trim()) return;
    try { const result=await apiUpload<unknown>("/files/"+encodeURIComponent(versionTargetId.trim())+"/versions",versionFile); setResultText(json(result)); toast.success("New file version uploaded and scanned"); setVersionFile(null); await refresh(); }
    catch(error) { toast.error(describeApiError(error)); }
  }
  async function downloadFile() {
    if (!targetId.trim()) { toast.error("Enter the file ID first"); return; }
    try {
      const result=await apiRequest<{url:string}>("/files/"+encodeURIComponent(targetId.trim())+"/download");
      window.open(result.url,"_blank","noopener,noreferrer");
    } catch(error) { toast.error(describeApiError(error)); }
  }

  if (!config) return <SiteLayout><Section><EmptyNotice title="Module not found" body="Choose a module from your workspace." action={<Link to="/app" className="text-primary underline">Back to workspace</Link>} /></Section></SiteLayout>;
  return <SiteLayout>
    <PageHero eyebrow="Customer workspace" title={config.title} intro={config.description}>
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4" /> Back to workspace</Link>
    </PageHero>
    <Section>
      {!token ? <EmptyNotice title="Sign in required" body="This module requires an authenticated OneCore account." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /> :
      !org ? <EmptyNotice title="Select an organization" body="Choose an active organization in your workspace before using tenant-scoped services." action={<Link to="/app" className="text-primary underline">Open workspace</Link>} /> :
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground"><Database className="size-4" /> Live OneCore API · selected organization</div>
          <Button variant="outline" onClick={()=>query.refetch()} disabled={query.isFetching}><RefreshCw className={query.isFetching?"mr-2 size-4 animate-spin":"mr-2 size-4"}/> Refresh data</Button>
        </div>
        <div className="grid gap-5 lg:grid-cols-[240px_minmax(0,1fr)]">
          <nav aria-label="Module resources" className="space-y-1 rounded-xl border bg-card p-3">
            {config.resources.map(item=><button key={item.id} onClick={()=>{setSelected(item.id);setPayload(item.payload ?? "{}");setSelectedAction(item.actions?.[0]?.label ?? "");setActionPayload(item.actions?.[0]?.body ?? "{}");setResultText("");}} className={"w-full rounded-lg px-3 py-2 text-left text-sm "+((current?.id===item.id)?"bg-primary text-primary-foreground":"hover:bg-muted")}>{item.label}</button>)}
          </nav>
          <div className="min-w-0 space-y-5">
            <div className="rounded-xl border bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-lg font-semibold">{current?.label}</h2><p className="mt-1 break-all text-xs text-muted-foreground">GET /api/v1{endpoint}</p></div><span className="rounded-full bg-muted px-3 py-1 text-xs">Live records</span></div>
              {query.isPending ? <p className="mt-5 text-sm text-muted-foreground">Loading live records…</p> :
               query.isError ? <div role="alert" className="mt-5 rounded-lg border border-destructive/30 p-4"><p className="font-semibold">The API request failed</p><p className="mt-2 text-sm text-muted-foreground">{describeApiError(query.error)}</p><p className="mt-2 text-xs text-muted-foreground">Check your organization role, module entitlement and API configuration. No sample records are substituted.</p></div> :
               rows.length===0 ? <p className="mt-5 rounded-lg bg-muted/40 p-5 text-sm text-muted-foreground">The OneCore API returned no records for this organization.</p> :
               <div className="mt-5 overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead className="bg-muted/60"><tr>{columns.map(col=><th key={col} className="px-3 py-3 font-semibold capitalize">{col.replaceAll("_"," ")}</th>)}</tr></thead><tbody>{rows.slice(0,250).map((row,i)=><tr key={String(row.id ?? i)} className="border-t">{columns.map(col=><td key={col} className="max-w-[260px] truncate px-3 py-3">{row[col]==null?"—":typeof row[col]==="object"?JSON.stringify(row[col]):String(row[col])}</td>)}</tr>)}</tbody></table></div>}
            </div>
            {current?.createPath && <div className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2"><Plus className="size-5 text-primary"/><h3 className="font-semibold">Create record</h3></div>
              <p className="mt-1 text-xs text-muted-foreground">POST /api/v1{current.createPath} · The backend validates the request and applies tenant permissions.</p>
              <form onSubmit={createRecord} className="mt-4 space-y-3"><textarea aria-label="Create payload JSON" spellCheck={false} rows={10} value={payload} onChange={e=>setPayload(e.target.value)} className="w-full rounded-lg border bg-background p-3 font-mono text-xs"/><Button type="submit">Save record</Button></form>
            </div>}
            {actions.length>0 && <div className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2"><Play className="size-5 text-primary"/><h3 className="font-semibold">Workflow actions</h3></div>
              <form onSubmit={runAction} className="mt-4 space-y-3">
                <label className="block text-sm">Action<select value={selectedAction || action?.label || ""} onChange={e=>{setSelectedAction(e.target.value);setActionPayload(actions.find(x=>x.label===e.target.value)?.body ?? "{}");}} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{actions.map(x=><option key={x.label}>{x.label}</option>)}</select></label>
                <label className="block text-sm">Record ID<input required value={targetId} onChange={e=>setTargetId(e.target.value)} placeholder="Enter the record ID" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
                {action?.body!==undefined && <label className="block text-sm">Request JSON<textarea rows={6} spellCheck={false} value={actionPayload} onChange={e=>setActionPayload(e.target.value)} className="mt-1 w-full rounded-lg border bg-background p-3 font-mono text-xs"/></label>}
                <Button type="submit">Run workflow action</Button>
              </form>
            </div>}
            {module==="documents" && current?.id==="files" && <div className="rounded-xl border bg-card p-5"><h3 className="font-semibold">Folder navigation</h3><div className="mt-3 flex gap-2"><input value={folderId} onChange={e=>setFolderId(e.target.value)} placeholder="Folder ID (blank for root)" className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3"/><Button variant="outline" onClick={()=>query.refetch()}>Open folder</Button></div></div>}
            {module==="documents" && <div className="rounded-xl border bg-card p-5">
              <div className="flex items-center gap-2"><Upload className="size-5 text-primary"/><h3 className="font-semibold">Upload a private document</h3></div>
              <p className="mt-1 text-xs text-muted-foreground">Uploads are rejected unless private object storage and the malware scanner are configured on the backend.</p>
              <form onSubmit={uploadFile} className="mt-4 space-y-3"><input required type="file" onChange={e=>setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm"/><label className="block text-sm">Classification<select value={classification} onChange={e=>setClassification(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="internal">Internal</option><option value="confidential">Confidential</option><option value="restricted">Restricted</option></select></label><label className="block text-sm">Parent folder ID (optional)<input value={targetId} onChange={e=>setTargetId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><Button type="submit" disabled={!file}><Upload className="mr-2 size-4"/> Upload and scan</Button></form>
              <Button variant="outline" className="mt-3" onClick={downloadFile}><Download className="mr-2 size-4"/> Download by file ID</Button>
              <form onSubmit={uploadVersion} className="mt-5 space-y-3 border-t pt-4"><h3 className="font-semibold">Upload a new version</h3><label className="block text-sm">Existing file ID<input required value={versionTargetId} onChange={e=>setVersionTargetId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><input required type="file" onChange={e=>setVersionFile(e.target.files?.[0] ?? null)} className="block w-full text-sm"/><Button type="submit" disabled={!versionFile}><Upload className="mr-2 size-4"/> Upload new version</Button></form>
            </div>}
            {module==="developer" && <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><KeyRound className="size-5 text-primary"/><h3 className="font-semibold">API credential security</h3></div><p className="mt-2 text-sm text-muted-foreground">Production keys require organization-admin privileges. The secret is returned once by the API and stored only as a hash. Copy the secret from the result immediately and store it in your server-side secret manager, never in browser code.</p></div>}
            {module==="customer-admin" && <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><Users className="size-5 text-primary"/><h3 className="font-semibold">Access administration</h3></div><p className="mt-2 text-sm text-muted-foreground">Only organization administrators can change member roles, branch scopes and invitations. The backend prevents removing the last active organization administrator.</p></div>}
            {resultText && <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><FileText className="size-4 text-primary"/><h3 className="font-semibold">API response</h3></div><pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-muted p-3 text-xs">{resultText}</pre><Button variant="outline" size="sm" className="mt-3" onClick={()=>{navigator.clipboard.writeText(resultText);toast.success("Response copied");}}>Copy response</Button></div>}
            <p className="flex items-center gap-2 text-xs text-muted-foreground"><ShieldCheck className="size-4"/> Tenant access, permissions, approvals and audit logging are enforced by the OneCore backend.</p>
          </div>
        </div>
      </div>}
    </Section>
  </SiteLayout>;
}
