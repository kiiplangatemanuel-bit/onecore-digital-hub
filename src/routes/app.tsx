import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Target as TargetIcon, LogOut, Building2, UserRound, LifeBuoy, BriefcaseBusiness, Boxes, Wallet, Users, ShoppingCart, BarChart3, Receipt, Headset, Sparkles, Megaphone, CalendarDays, Landmark, Warehouse, ClipboardList, GraduationCap, Hospital, Pill, Microscope, HandCoins, ArrowLeftRight, FileClock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { api, describeApiError, getAccessToken, getActiveOrganizationId, setActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/app")({
  head: () => pageHead({ title: "Workspace", description: "Your secure OneCore customer workspace.", path: "/app", noindex: true }),
  component: Workspace,
});

const workspaceModules = [
  { slug:"crm", title:"CRM & Sales", description:"Contacts, leads, quotes and sales pipeline.", icon:Users },
  { slug:"billing", title:"Billing & Invoices", description:"Receivables, payables, balances and approvals.", icon:Receipt },
  { slug:"finance", title:"Finance & Accounting", description:"Accounts, journals and financial controls.", icon:Wallet },
  { slug:"finance-operations", title:"Finance Operations", description:"Journal posting, statements, budgets and FX settlement.", icon:Landmark },
  { slug:"hr", title:"HR & Payroll", description:"Employees, attendance, payroll and statutory runs.", icon:BriefcaseBusiness },
  { slug:"hr-operations", title:"HR Operations", description:"Employee lifecycle, leave requests and attendance approvals.", icon:UserRound },
  { slug:"payroll-operations", title:"Payroll Operations", description:"Payroll preparation, payslips, statutory batches and payment reconciliation.", icon:FileClock },
  { slug:"inventory", title:"Inventory", description:"Products, stock and inventory operations.", icon:Boxes },
  { slug:"procurement", title:"Procurement", description:"Suppliers, requisitions and purchase orders.", icon:ShoppingCart },
  { slug:"pos", title:"Point of Sale", description:"Current shifts and retail catalogue.", icon:Wallet },
  { slug:"reports", title:"Reports & Audit", description:"Organization-scoped activity and audit records.", icon:BarChart3 },
  { slug:"support", title:"Support", description:"Your account's support requests.", icon:Headset },
  { slug:"ai", title:"OneCore AI", description:"Organization-aware AI chat, document analysis, writing and multilingual assistance.", icon:Sparkles },
  { slug:"crm-leads", title:"CRM Leads", description:"Track live sales opportunities and pipeline stages.", icon:TargetIcon },
  { slug:"crm-activities", title:"CRM Activities", description:"Review customer and lead follow-ups.", icon:CalendarDays },
  { slug:"crm-campaigns", title:"Campaign Workspace", description:"Communication templates and audience segments.", icon:Megaphone },
  { slug:"finance-fx", title:"Foreign Exchange", description:"Configured organization FX rates.", icon:Landmark },
  { slug:"hr-leave", title:"Leave Management", description:"Employee leave requests and approval status.", icon:FileClock },
  { slug:"payroll-runs", title:"Payroll Runs", description:"Payroll periods, totals and approval lifecycle.", icon:BriefcaseBusiness },
  { slug:"inventory-warehouses", title:"Warehouses", description:"Organization warehouse locations.", icon:Warehouse },
  { slug:"inventory-transfers", title:"Stock Transfers", description:"Warehouse transfer requests and fulfillment.", icon:ArrowLeftRight },
  { slug:"procurement-suppliers", title:"Suppliers", description:"Supplier records connected to procurement.", icon:ClipboardList },
  { slug:"procurement-receipts", title:"Goods Receipts", description:"Goods receipt and inspection records.", icon:Receipt },
  { slug:"procurement-settlements", title:"Supplier Settlements", description:"Supplier settlement and verification status.", icon:Wallet },
  { slug:"school", title:"School Management", description:"Learner, class, assessment and fee operations.", icon:GraduationCap },
  { slug:"healthcare", title:"Hospital Operations", description:"Ward resources with healthcare access controls.", icon:Hospital },
  { slug:"pharmacy", title:"Pharmacy", description:"Medicine catalogue and pharmacy stock workflows.", icon:Pill },
  { slug:"laboratory", title:"Laboratory", description:"Laboratory test catalogue and order workflows.", icon:Microscope },
  { slug:"sacco", title:"SACCO & Microfinance", description:"Member records, KYC and savings ledger workflows.", icon:HandCoins },
  { slug:"billing-refunds", title:"Refunds", description:"Posted invoice refunds and their accounting references.", icon:Receipt },
  { slug:"billing-credit-notes", title:"Credit Notes", description:"Posted credit notes and controlled cash refund operations.", icon:Receipt },
  { slug:"finance-journals", title:"Posted Journals", description:"Posted general-ledger journals and audit references.", icon:Landmark },
  { slug:"finance-trial-balance", title:"Trial Balance", description:"Live debit and credit totals by account.", icon:BarChart3 },
  { slug:"finance-bank-statements", title:"Bank Reconciliation", description:"Imported bank statements and matching progress.", icon:Wallet },
  { slug:"hr-attendance", title:"Attendance Approvals", description:"Employee time records and approval decisions.", icon:CalendarDays },
  { slug:"payroll-payment-batches", title:"Payroll Payments", description:"Payroll payment batches and recorded settlements.", icon:Wallet },
  { slug:"payroll-statutory", title:"Statutory Remittances", description:"KRA, NSSF, SHA and statutory remittance batches.", icon:Receipt },
  { slug:"inventory-stock", title:"Stock Ledger", description:"Live on-hand balances by product and branch.", icon:Boxes },
  { slug:"inventory-reservations", title:"Stock Reservations", description:"Reserved stock quantities and fulfilment status.", icon:ClipboardList },
  { slug:"inventory-stocktakes", title:"Stocktakes", description:"Stock counts, variance checks and maker-checker approval.", icon:ClipboardList },
  { slug:"inventory-valuation", title:"Inventory Valuation", description:"Current stock valuation from ledger and batch costs.", icon:Landmark },
  { slug:"procurement-requisitions", title:"Purchase Requisitions", description:"Submit and approve tenant-scoped purchase requests.", icon:ClipboardList },
  { slug:"procurement-reconciliation", title:"Supplier Reconciliation", description:"Supplier invoices, AP links, settlements and blockers.", icon:BarChart3 },
  { slug:"pos-report", title:"POS Operations", description:"Sales totals, cash shifts, terminals and unsettled tenders.", icon:ShoppingCart },
  { slug:"school-classes", title:"School Classes", description:"Live class and stream records.", icon:GraduationCap },
  { slug:"school-learners", title:"Learners & Admissions", description:"Learner admissions and enrolment lifecycle.", icon:GraduationCap },
  { slug:"school-assessments", title:"Assessments", description:"Assessment schedules, marks and publication status.", icon:ClipboardList },
  { slug:"pharmacy-batches", title:"Medicine Batches", description:"Medicine lots, expiry, quarantine and recall status.", icon:Pill },
  { slug:"pharmacy-prescriptions", title:"Prescriptions", description:"Prescription lifecycle and dispensing status.", icon:Pill },
  { slug:"lab-orders", title:"Laboratory Orders", description:"Laboratory orders and processing workflow.", icon:Microscope },
  { slug:"lab-critical-alerts", title:"Critical Lab Alerts", description:"Critical results requiring acknowledgement.", icon:Microscope },
  { slug:"sacco-loan-products", title:"Loan Products", description:"Configured SACCO loan products.", icon:HandCoins },
  { slug:"sacco-loan-applications", title:"Loan Applications", description:"Credit applications and approval lifecycle.", icon:HandCoins },
  { slug:"developer-api-keys", title:"Developer API Keys", description:"Organization-scoped API credentials, issuance and revocation.", icon:Sparkles },
  { slug:"subscription-plans", title:"Subscription Plans", description:"Tenant-scoped plan configuration and publishing lifecycle.", icon:Receipt },
  { slug:"subscriptions", title:"Subscriptions", description:"Tenant-scoped trial, active, grace, suspension and cancellation lifecycle.", icon:Receipt },
  { slug:"customer-invitations", title:"Customer Administration", description:"Invite organization members with role and branch scope controls.", icon:Users },
  { slug:"customer-members", title:"Organization Members", description:"Manage member roles, branch scopes and active access.", icon:Users },
  { slug:"files", title:"Files & Documents", description:"Private organization files, folders, versions and controlled sharing.", icon:Receipt },
  { slug:"pos-sales", title:"POS Sales", description:"Live sales, tender records and transaction status.", icon:ShoppingCart },
  { slug:"procurement-supplier-statements", title:"Supplier Statements", description:"Supplier statement imports and reconciliation status.", icon:ClipboardList },
];

function Workspace() {
  const token = getAccessToken();
  const [activeOrg, setActiveOrg] = useState(getActiveOrganizationId() ?? "");
  const user = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations, enabled: !!token, retry: false });
  useEffect(() => {
    if (!activeOrg && organizations.data?.length) {
      const first = String(organizations.data[0].id);
      setActiveOrg(first); setActiveOrganizationId(first);
    }
  }, [activeOrg, organizations.data]);
  const signOut = () => { api.logout(); window.location.assign("/login"); };

  return <SiteLayout>
    <PageHero eyebrow="Customer workspace" title="Your OneCore workspace" intro="Manage your organization and connected business services from one secure workspace." />
    <Section>
      {!token ? <EmptyNotice title="Sign in to continue" body="Your workspace is private. Sign in with your OneCore account to view your organization and services." action={<a className="font-semibold text-primary underline" href="/login">Go to sign in</a>} /> :
      user.isPending ? <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading your secure account…</div> :
      user.isError ? <EmptyNotice title="Your session could not be verified" body={describeApiError(user.error)} action={<Button onClick={signOut} variant="outline">Return to sign in</Button>} /> :
      <div className="space-y-7">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-6">
          <div className="flex items-center gap-3"><UserRound className="size-8 text-primary" /><div><h2 className="font-semibold">{user.data.full_name || user.data.email}</h2><p className="text-sm text-muted-foreground">{user.data.email} · {user.data.platform_role}</p></div></div>
          <Button variant="outline" onClick={signOut}><LogOut className="mr-2 size-4" /> Sign out</Button>
        </div>
        <div className="rounded-xl border bg-card p-6">
          <div className="flex items-center gap-2"><Building2 className="size-5 text-primary" /><h2 className="text-lg font-semibold">Your organizations</h2></div>
          {organizations.isPending ? <p className="mt-4 text-sm text-muted-foreground">Loading organizations…</p> :
           organizations.isError ? <p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(organizations.error)}</p> :
           organizations.data.length===0 ? <p className="mt-4 text-sm text-muted-foreground">No active organization memberships were found.</p> :
           <><label className="mt-4 block text-sm font-medium" htmlFor="active-organization">Active organization</label><select id="active-organization" className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm" value={activeOrg} onChange={e=>{setActiveOrg(e.target.value);setActiveOrganizationId(e.target.value);}}><option value="" disabled>Select an organization</option>{organizations.data.map(org=><option key={org.id} value={String(org.id)}>{org.name} — {org.role}</option>)}</select><p className="mt-2 text-xs text-muted-foreground">The selected organization is sent as X-Organization-ID on tenant-scoped API requests.</p></>}
        </div>
        <div><div className="mb-4 flex items-end justify-between gap-3"><div><p className="eyebrow text-primary">Business operations</p><h2 className="mt-2 text-2xl font-semibold">Your connected modules</h2><p className="mt-1 text-sm text-muted-foreground">Each module loads records from the live OneCore API for your selected organization.</p></div></div>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{workspaceModules.map(item=>{const Icon=item.icon;return <a key={item.slug} href={"/app/"+item.slug} className="group rounded-xl border bg-card p-5 transition-colors hover:border-primary/60 hover:bg-muted/30"><div className="flex items-center gap-3"><span className="rounded-lg bg-primary/10 p-2 text-primary"><Icon className="size-5"/></span><h3 className="font-semibold">{item.title}</h3></div><p className="mt-3 text-sm text-muted-foreground">{item.description}</p><span className="mt-5 inline-block text-sm font-semibold text-primary">Open module →</span></a>;})}</div>
        </div>
        <div className="rounded-xl border bg-card p-6"><div className="flex items-center gap-2"><LifeBuoy className="size-5 text-primary"/><h2 className="text-lg font-semibold">Support centre</h2></div><p className="mt-2 text-sm text-muted-foreground">Get help and track your OneCore support requests.</p><a href="/support" className="mt-3 inline-block text-sm font-semibold text-primary underline">Visit support centre</a></div>
      </div>}
    </Section>
  </SiteLayout>;
}
