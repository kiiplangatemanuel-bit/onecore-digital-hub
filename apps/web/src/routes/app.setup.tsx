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
  settings: { financial_year_start_month?: number; financial_year_start_day?: number };
  organization: { name:string; industry:string; currency: string; timezone: string; mfa_required: boolean };
  branches: Array<{id:string;code:string;name:string;address:string}>;
  departments: Array<{id:number;name:string;code:string}>;
  product_profile?: {
    institution_type:string;
    academic_year_label:string;
    calendar_cycle_type:string;
    period_names:string[];
    grading_system:string;
    academic_structure_config:Record<string,unknown>;
    logo_url:string;
    primary_color:string;
    secondary_color:string;
    website_url:string;
  } | null;
};
type SetupPayload = {
  branch_code:string; branch_name:string; branch_address:string; currency:string; timezone:string;
  financial_year_start_month:number; financial_year_start_day:number; departments:string[]; mfa_required:boolean;
  institution_type:string; academic_year_label:string; calendar_cycle_type:string; period_names:string[];
  grading_system:string; academic_structure_config:Record<string,unknown>; logo_url:string;
  primary_color:string; secondary_color:string; website_url:string;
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
    branch_code:"HQ",branch_name:"Head Office",branch_address:"",currency:"KES",timezone:"Africa/Nairobi",
    financial_year_start_month:1,financial_year_start_day:1,departments:["Administration","Finance","Operations"],
    mfa_required:false,
    institution_type:"combined_school",academic_year_label:"2026",calendar_cycle_type:"terms",
    period_names:["Term 1","Term 2","Term 3"],grading_system:"cbc",
    academic_structure_config:{},logo_url:"",primary_color:"#b91c2b",
    secondary_color:"#0f172a",website_url:"",
  });
  const [departmentText,setDepartmentText]=useState("Administration\nFinance\nOperations");
  const [periodNamesText,setPeriodNamesText]=useState("Term 1\nTerm 2\nTerm 3");
  useEffect(()=>{
    if(!setup.data)return;
    const settings=setup.data.settings??{};
    setForm(current=>({
      ...current,
      branch_code:setup.data?.branches[0]?.code??current.branch_code,
      branch_name:setup.data?.branches[0]?.name??current.branch_name,
      branch_address:setup.data?.branches[0]?.address??current.branch_address,
      currency:setup.data?.organization.currency??current.currency,
      timezone:setup.data?.organization.timezone??current.timezone,
      financial_year_start_month:Number(settings.financial_year_start_month??1),
      financial_year_start_day:Number(settings.financial_year_start_day??1),
      mfa_required:Boolean(setup.data?.organization.mfa_required),
      institution_type:setup.data?.product_profile?.institution_type??current.institution_type,
      academic_year_label:setup.data?.product_profile?.academic_year_label??current.academic_year_label,
      calendar_cycle_type:setup.data?.product_profile?.calendar_cycle_type??current.calendar_cycle_type,
      period_names:setup.data?.product_profile?.period_names??current.period_names,
      grading_system:setup.data?.product_profile?.grading_system??current.grading_system,
      academic_structure_config:setup.data?.product_profile?.academic_structure_config??{},
      logo_url:setup.data?.product_profile?.logo_url??"",
      primary_color:setup.data?.product_profile?.primary_color??"#b91c2b",
      secondary_color:setup.data?.product_profile?.secondary_color??"#0f172a",
      website_url:setup.data?.product_profile?.website_url??"",
    }));
    if(setup.data.departments.length)setDepartmentText(setup.data.departments.map(item=>item.name).join("\n"));
    if(setup.data.product_profile?.period_names.length) setPeriodNamesText(setup.data.product_profile.period_names.join("\n"));
  },[setup.data]);
  const save=useMutation({
    mutationFn:(payload:SetupPayload)=>apiRequest("/workspace/setup",{method:"PUT",body:payload}),
    onSuccess:async()=>{toast.success("Organization first-time setup saved");await client.invalidateQueries({queryKey:["organization-first-login-setup",orgId]});await client.invalidateQueries({queryKey:["workspace-access",orgId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  if(!token)return <SiteLayout><Section><EmptyNotice title="Sign in required" body="Sign in with your organization administrator account to configure the workspace." action={<Link to="/login" className="text-primary underline">Organization sign in</Link>}/></Section></SiteLayout>;
  if(!orgId)return <SiteLayout><Section><EmptyNotice title="Choose an organization" body="Select your organization in the workspace before continuing." action={<Link to="/app" className="text-primary underline">Open workspace</Link>}/></Section></SiteLayout>;
  const onSubmit=(event:FormEvent)=>{
    event.preventDefault();
    const departments=departmentText.split(/[\n,]/).map(item=>item.trim()).filter(Boolean);
    const unique=[...new Set(departments.map(item=>item.toLowerCase()))];
    if(unique.length!==departments.length){toast.error("Department names must be unique.");return;}
    const period_names=periodNamesText.split(/[\n,]/).map(item=>item.trim()).filter(Boolean);
    save.mutate({...form,departments,period_names});
  };
  return <SiteLayout><PageHero eyebrow="Organization onboarding" title="Set up your OneCore workspace" intro="Complete these initial settings once. Your organization, branch, departments and security preferences will be saved through the existing OneCore API."/><Section>
    <div className="mb-5 flex flex-wrap gap-3"><Link to="/app" className="text-sm font-semibold text-primary underline">← Workspace</Link><span className="text-sm text-muted-foreground">Organization ID: {orgId}</span></div>
    {setup.isPending?<p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Loading your organization setup…</p>:setup.isError?<div role="alert" className="rounded-xl border border-destructive/40 p-4 text-sm text-destructive">{describeApiError(setup.error)} <Button size="sm" variant="outline" onClick={()=>void setup.refetch()}>Retry</Button></div>:<>
      {setup.data?.completed&&<div className="mb-5 flex items-center gap-3 rounded-xl border border-success/40 bg-success/5 p-4"><CheckCircle2 className="size-5 text-success"/><div><p className="font-semibold">Initial setup completed</p><p className="text-sm text-muted-foreground">You can update these settings and save again at any time.</p></div></div>}
      <form onSubmit={onSubmit} className="grid gap-5 lg:grid-cols-2">
        <section className="space-y-4 rounded-2xl border bg-card p-5"><h2 className="flex items-center gap-2 font-semibold"><Building2 className="size-5 text-primary"/> 1. Main branch</h2><p className="text-sm text-muted-foreground">Create or reuse the organisation's default operating location. Saving again will not create duplicate branch records.</p>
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
        {(setup.data.organization.industry?.toLowerCase().includes("education") || setup.data.organization.industry?.toLowerCase().includes("school") || setup.data.organization.industry?.toLowerCase().includes("college") || setup.data.organization.industry?.toLowerCase().includes("university") || setup.data.organization.industry?.toLowerCase().includes("tvet")) && (
          <section className="space-y-4 rounded-2xl border bg-card p-5 lg:col-span-2">
            <h2 className="font-semibold">4. Education system setup &amp; branding</h2>
            <p className="text-sm text-muted-foreground">Configure the institution type, academic cycle, grading and public brand. Saving creates or updates the OneCore education profile and initial academic structure.</p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label className="block text-sm">Institution type
                <select value={form.institution_type} onChange={e=>setForm({...form,institution_type:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3">
                  <option value="junior_school">Junior School</option>
                  <option value="senior_school">Senior School</option>
                  <option value="combined_school">Combined School</option>
                  <option value="college">College</option>
                  <option value="tvet">TVET Institution</option>
                  <option value="university">University</option>
                  <option value="custom">Custom Institution</option>
                </select>
              </label>
              <label className="block text-sm">Academic year<input required value={form.academic_year_label} onChange={e=>setForm({...form,academic_year_label:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="block text-sm">Calendar cycle
                <select value={form.calendar_cycle_type} onChange={e=>setForm({...form,calendar_cycle_type:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3">
                  <option value="terms">Terms</option>
                  <option value="semesters">Semesters</option>
                  <option value="quarters">Quarters</option>
                  <option value="trimesters">Trimesters</option>
                </select>
              </label>
              <label className="block text-sm">Grading system<input required value={form.grading_system} onChange={e=>setForm({...form,grading_system:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="block text-sm">Primary brand colour<input required type="color" value={form.primary_color} onChange={e=>setForm({...form,primary_color:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="block text-sm">Secondary brand colour<input required type="color" value={form.secondary_color} onChange={e=>setForm({...form,secondary_color:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="block text-sm sm:col-span-2">Public website URL<input type="url" maxLength={300} placeholder="https://institution.example" value={form.website_url} onChange={e=>setForm({...form,website_url:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="block text-sm">Institution logo URL<input type="url" maxLength={1000} placeholder="https://..." value={form.logo_url} onChange={e=>setForm({...form,logo_url:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="block text-sm sm:col-span-2">Academic periods (one per line)<textarea rows={4} value={periodNamesText} onChange={e=>setPeriodNamesText(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
            </div>
          </section>
        )}
        <section className="space-y-4 rounded-2xl border bg-card p-5"><h2 className="flex items-center gap-2 font-semibold"><ShieldCheck className="size-5 text-primary"/> Initial administrator security</h2><label className="flex items-start gap-3 rounded-lg border p-3 text-sm"><input type="checkbox" checked={form.mfa_required} onChange={e=>setForm({...form,mfa_required:e.target.checked})} className="mt-1"/><span><strong>Require MFA for organisation members</strong><span className="mt-1 block text-muted-foreground">This applies to organisation membership access. It does not change or weaken Superadmin login and MFA.</span></span></label><p className="text-xs text-muted-foreground">The registering representative remains the initial organisation administrator. Invite other employees after completing setup.</p></section>
        <div className="lg:col-span-2 flex flex-wrap items-center justify-between gap-3"><p className="text-xs text-muted-foreground">Saving is tenant-scoped, audited and safe to retry. Existing branches and departments are not duplicated.</p><Button type="submit" disabled={save.isPending}>{save.isPending?"Saving setup…":setup.data?.completed?"Save setup changes":"Complete organisation setup"}</Button></div>
      </form>
      <div className="mt-6 grid gap-4 md:grid-cols-2"><section className="rounded-xl border p-4"><h3 className="font-semibold">Current branches</h3>{setup.data?.branches.map(item=><p key={item.id} className="mt-2 text-sm">{item.name} · {item.code}</p>)}</section><section className="rounded-xl border p-4"><h3 className="font-semibold">Current departments</h3>{setup.data?.departments.map(item=><p key={item.id} className="mt-2 text-sm">{item.name} · {item.code}</p>)}</section></div>
    </>}
  </Section></SiteLayout>;
}
