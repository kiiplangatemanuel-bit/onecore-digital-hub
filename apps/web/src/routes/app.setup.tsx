import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Building2, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type SetupState = {
  completed: boolean;
  onboarding_readiness?: {
    ready: boolean; state: string; missing_gates: string[]; missing_categories: string[];
    categories: Array<{key:string;name:string;included:boolean;ready:boolean;state:string}>;
  };
  provisioned_default_branch_id?: string | null;
  fiscal_period?: { id: number; code: string; start_date: string; end_date: string } | null;
  settings: { financial_year_start_month?: number; financial_year_start_day?: number };
  organization: { currency: string; timezone: string; mfa_required: boolean };
  branches: Array<{id:string;code:string;name:string;address:string}>;
  departments: Array<{id:number;name:string;code:string}>;
};
type SetupPayload = {
  branch_id: string | null; branch_code:string; branch_name:string; branch_address:string; currency:string; timezone:string;
  financial_year_start_month:number; financial_year_start_day:number; departments:string[]; mfa_required:boolean;
};

export const Route = createFileRoute("/app/setup")({
  head: () => pageHead({ title: "First-time organization setup", description: "Configure your OneCore organization workspace.", path: "/app/setup", noindex: true }),
  component: OrganizationSetup,
});

function OrganizationSetup() {
  const token=getAccessToken();
  const orgId=getActiveOrganizationId();
  const client=useQueryClient();
  const setup=useQuery({queryKey:["organization-first-login-setup",orgId],queryFn:()=>apiRequest<SetupState>("/workspace/setup"),enabled:!!token&&!!orgId,retry:false});
  const [form,setForm]=useState<SetupPayload>({
    branch_id:null,branch_code:"HQ",branch_name:"Head Office",branch_address:"",currency:"KES",timezone:"Africa/Nairobi",
    financial_year_start_month:1,financial_year_start_day:1,departments:["Administration","Finance","Operations"],
    mfa_required:false,
  });
  const [departmentText,setDepartmentText]=useState("Administration\nFinance\nOperations");
  useEffect(()=>{
    if(!setup.data)return;
    const settings=setup.data.settings??{};
    const preferredBranchId=settings.default_branch_id??setup.data.provisioned_default_branch_id??setup.data.branches[0]?.id??null;
    const preferredBranch=setup.data.branches.find(item=>item.id===preferredBranchId);
    setForm(current=>({
      ...current,
      branch_id:preferredBranch?.id??null,
      branch_code:preferredBranch?.code??current.branch_code,
      branch_name:preferredBranch?.name??current.branch_name,
      branch_address:preferredBranch?.address??current.branch_address,
      currency:setup.data?.organization.currency??current.currency,
      timezone:setup.data?.organization.timezone??current.timezone,
      financial_year_start_month:Number(settings.financial_year_start_month??1),
      financial_year_start_day:Number(settings.financial_year_start_day??1),
      mfa_required:Boolean(setup.data?.organization.mfa_required),
    }));
    if(setup.data.departments.length)setDepartmentText(setup.data.departments.map(item=>item.name).join("\n"));
  },[setup.data]);
  const save=useMutation({
    mutationFn:(payload:SetupPayload)=>apiRequest("/workspace/setup",{method:"PUT",body:payload}),
    onSuccess:async()=>{toast.success("Organization first-time setup saved");await client.invalidateQueries({queryKey:["organization-first-login-setup",orgId]});await client.invalidateQueries({queryKey:["workspace-access",orgId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  if(!token)return <SiteLayout><Section><EmptyNotice title="Sign in required" body="Sign in with your organization administrator account to configure the workspace." action={<Link to="/login" className="text-primary underline">Organization sign in</Link>}/></Section></SiteLayout>;
  if(!orgId)return <SiteLayout><Section><EmptyNotice title="Choose an organization" body="Select your organization in the workspace before continuing." action={<Link to="/app" className="text-primary underline">Open workspace</Link>}/></Section></SiteLayout>;
  const onSubmit=(event:FormEvent)=>{event.preventDefault();const departments=departmentText.split(/[\n,]/).map(item=>item.trim()).filter(Boolean);const unique=[...new Set(departments.map(item=>item.toLowerCase()))];if(unique.length!==departments.length){toast.error("Department names must be unique.");return;}save.mutate({...form,branch_id:form.branch_id||null,departments});};
  return <SiteLayout><PageHero eyebrow="Organization onboarding" title="Set up your OneCore workspace" intro="Complete these initial settings once. Your organization, branch, departments and security preferences will be saved through the existing OneCore API."/><Section>
    <div className="mb-5 flex flex-wrap gap-3"><Link to="/app" className="text-sm font-semibold text-primary underline">← Workspace</Link><span className="text-sm text-muted-foreground">Organization ID: {orgId}</span></div>
    {setup.isPending?<p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Loading your organization setup…</p>:setup.isError?<div role="alert" className="rounded-xl border border-destructive/40 p-4 text-sm text-destructive">{describeApiError(setup.error)} <Button size="sm" variant="outline" onClick={()=>void setup.refetch()}>Retry</Button></div>:<>
      {setup.data?.completed&&<div className="mb-5 flex items-center gap-3 rounded-xl border border-success/40 bg-success/5 p-4"><CheckCircle2 className="size-5 text-success"/><div><p className="font-semibold">Initial setup completed</p><p className="text-sm text-muted-foreground">Provisioning, subscription entitlements and required first-login settings have passed their readiness checks.</p></div></div>}
      {setup.data?.onboarding_readiness&&!setup.data.onboarding_readiness.ready&&<section className="mb-5 rounded-xl border border-warning/40 bg-warning/5 p-4"><h2 className="font-semibold">Organisation readiness checks need attention</h2><p className="mt-1 text-sm text-muted-foreground">OneCore will not mark setup complete until the required subscription, provisioning, owner access and setup checks pass.</p>{setup.data.onboarding_readiness.missing_gates.length>0&&<ul className="mt-3 list-disc pl-5 text-sm">{setup.data.onboarding_readiness.missing_gates.map(item=><li key={item}>{item.replaceAll("_"," ")}</li>)}</ul>}{setup.data.onboarding_readiness.missing_categories.length>0&&<p className="mt-2 text-sm">Missing category entitlements: {setup.data.onboarding_readiness.missing_categories.join(", ")}</p>}</section>}
      {setup.data?.onboarding_readiness&&<section className="mb-5 rounded-xl border p-4"><h2 className="font-semibold">Nine BOS solution categories</h2><div className="mt-3 grid gap-2 sm:grid-cols-2">{setup.data.onboarding_readiness.categories.map(item=><div key={item.key} className="flex items-center justify-between gap-3 text-sm"><span>{item.name}</span><span className="text-muted-foreground">{item.state.replaceAll("_"," ")}</span></div>)}</div><p className="mt-2 text-xs text-muted-foreground">Only categories included in your purchased contract are required for activation. Other categories remain available for later subscription changes.</p></section>}
      {setup.data?.fiscal_period&&<div className="mb-5 rounded-xl border p-4 text-sm"><p className="font-semibold">Active accounting financial year · {setup.data.fiscal_period.code}</p><p className="mt-1 text-muted-foreground">{setup.data.fiscal_period.start_date} to {setup.data.fiscal_period.end_date}</p></div>}
      <form onSubmit={onSubmit} className="grid gap-5 lg:grid-cols-2">
        <section className="space-y-4 rounded-2xl border bg-card p-5"><h2 className="flex items-center gap-2 font-semibold"><Building2 className="size-5 text-primary"/> 1. Main branch</h2><p className="text-sm text-muted-foreground">Use the branch created during organisation provisioning, or select another active branch. A new branch is created only when no existing branch is selected.</p>
          {setup.data?.branches.length ? <label className="block text-sm">Default operating branch<select value={form.branch_id??""} onChange={e=>{const selected=setup.data?.branches.find(item=>item.id===e.target.value);setForm({...form,branch_id:selected?.id??null,branch_code:selected?.code??form.branch_code,branch_name:selected?.name??form.branch_name,branch_address:selected?.address??form.branch_address});}} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{setup.data.branches.map(item=><option key={item.id} value={item.id}>{item.name} · {item.code}</option>)}</select></label> : null}
          <label className="block text-sm">Branch code<input required minLength={2} maxLength={40} pattern="[A-Za-z0-9_-]+" value={form.branch_code} onChange={e=>setForm({...form,branch_code:e.target.value.toUpperCase()})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm">Branch name<input required minLength={2} maxLength={180} value={form.branch_name} onChange={e=>setForm({...form,branch_name:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm">Address<input maxLength={500} value={form.branch_address} onChange={e=>setForm({...form,branch_address:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        </section>
        <section className="space-y-4 rounded-2xl border bg-card p-5"><h2 className="font-semibold">2. Regional and financial settings</h2>
          <label className="block text-sm">Base currency (ISO-4217)<input required pattern="[A-Z]{3}" value={form.currency} onChange={e=>setForm({...form,currency:e.target.value.toUpperCase()})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm">Timezone (IANA)<input required value={form.timezone} onChange={e=>setForm({...form,timezone:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <div className="grid grid-cols-2 gap-3"><label className="block text-sm">Financial year start month<select value={form.financial_year_start_month} onChange={e=>setForm({...form,financial_year_start_month:Number(e.target.value)})} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{Array.from({length:12},(_,i)=><option key={i+1} value={i+1}>{new Date(2024,i,1).toLocaleString(undefined,{month:"long"})}</option>)}</select></label><label className="block text-sm">Start day<input required type="number" min={1} max={31} value={form.financial_year_start_day} onChange={e=>setForm({...form,financial_year_start_day:Number(e.target.value)})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div>
        </section>
        <section className="space-y-4 rounded-2xl border bg-card p-5"><h2 className="font-semibold">3. Departments</h2><p className="text-sm text-muted-foreground">Add the initial departments your team works in. You can later appoint department managers and assign branches from Organisation Administration.</p><label className="block text-sm">Department names (one per line)<textarea rows={6} value={departmentText} onChange={e=>setDepartmentText(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label></section>
        <section className="space-y-4 rounded-2xl border bg-card p-5"><h2 className="flex items-center gap-2 font-semibold"><ShieldCheck className="size-5 text-primary"/> 4. Initial administrator security</h2><label className="flex items-start gap-3 rounded-lg border p-3 text-sm"><input type="checkbox" checked={form.mfa_required} onChange={e=>setForm({...form,mfa_required:e.target.checked})} className="mt-1"/><span><strong>Require MFA for organisation members</strong><span className="mt-1 block text-muted-foreground">This applies to organisation membership access. It does not change or weaken Superadmin login and MFA.</span></span></label><p className="text-xs text-muted-foreground">The registering representative remains the initial organisation administrator. Invite other employees after completing setup.</p></section>
        <div className="lg:col-span-2 flex flex-wrap items-center justify-between gap-3"><p className="text-xs text-muted-foreground">Saving is tenant-scoped, audited and safe to retry. Existing branches and departments are not duplicated.</p><Button type="submit" disabled={save.isPending}>{save.isPending?"Saving setup…":setup.data?.completed?"Save setup changes":"Complete organisation setup"}</Button></div>
      </form>
      <div className="mt-6 grid gap-4 md:grid-cols-2"><section className="rounded-xl border p-4"><h3 className="font-semibold">Current branches</h3>{setup.data?.branches.map(item=><p key={item.id} className="mt-2 text-sm">{item.name} · {item.code}</p>)}</section><section className="rounded-xl border p-4"><h3 className="font-semibold">Current departments</h3>{setup.data?.departments.map(item=><p key={item.id} className="mt-2 text-sm">{item.name} · {item.code}</p>)}</section></div>
    </>}
  </Section></SiteLayout>;
}
