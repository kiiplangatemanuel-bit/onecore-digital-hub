import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe2, Palette, RefreshCw, Save, ShieldCheck, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError, getActiveOrganizationId, getAccessToken } from "@/lib/api";
import { toast } from "sonner";

type WebsiteSettings = {
  site_name:string; tagline:string; logo_url:string; favicon_url:string;
  primary_color:string; accent_color:string; font_family:string;
  contact_email:string; contact_phone:string; address:string; about:string;
  seo_title:string; seo_description:string; published:boolean;
};
type Domain = {id:number;hostname:string;status:string;tls_status:string;is_primary:boolean;verification_txt_name:string;verification_txt_value:string};
type WebsiteAdmin = {settings:Partial<WebsiteSettings>;domains:Domain[];powered_by:string;features:{white_label_branding:boolean;custom_domain:boolean}};
const defaults:WebsiteSettings={
  site_name:"",tagline:"",logo_url:"",favicon_url:"",primary_color:"#173b67",accent_color:"#e6a23c",
  font_family:"system",contact_email:"",contact_phone:"",address:"",about:"",
  seo_title:"",seo_description:"",published:false,
};

export function WebsiteBrandingPanel(){
  const token=getAccessToken();
  const organizationId=getActiveOrganizationId();
  const qc=useQueryClient();
  const admin=useQuery({queryKey:["website-admin",organizationId],queryFn:()=>apiRequest<WebsiteAdmin>("/website/admin"),enabled:!!token&&!!organizationId,retry:false});
  const [settings,setSettings]=useState<WebsiteSettings>(defaults);
  const [hostname,setHostname]=useState("");
  const [lastDns,setLastDns]=useState<{type:string;name:string;value:string}|null>(null);
  useEffect(()=>{if(admin.data?.settings)setSettings({...defaults,...admin.data.settings});},[admin.data]);

  const save=useMutation({
    mutationFn:()=>apiRequest("/website/settings",{method:"PUT",body:settings}),
    onSuccess:async()=>{toast.success("Website branding saved");await qc.invalidateQueries({queryKey:["website-admin",organizationId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  const add=useMutation({
    mutationFn:()=>apiRequest<{id:number;hostname:string;dns_records:Array<{type:string;name:string;value:string}>}>("/website/domains",{method:"POST",body:{hostname}}),
    onSuccess:async result=>{setHostname("");setLastDns(result.dns_records?.[0]??null);toast.success("Domain request created. Add the TXT verification record.");await qc.invalidateQueries({queryKey:["website-admin",organizationId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  const verify=useMutation({
    mutationFn:(id:number)=>apiRequest("/website/domains/"+id+"/verify",{method:"POST"}),
    onSuccess:async()=>{toast.success("Domain ownership verified. TLS activation is still pending.");await qc.invalidateQueries({queryKey:["website-admin",organizationId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  const remove=useMutation({
    mutationFn:(id:number)=>apiRequest("/website/domains/"+id,{method:"DELETE"}),
    onSuccess:async()=>{toast.success("Domain request removed");await qc.invalidateQueries({queryKey:["website-admin",organizationId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  const primary=useMutation({
    mutationFn:(id:number)=>apiRequest("/website/domains/"+id+"/primary",{method:"POST"}),
    onSuccess:async()=>{toast.success("Primary domain updated");await qc.invalidateQueries({queryKey:["website-admin",organizationId]});},
    onError:error=>toast.error(describeApiError(error)),
  });
  function submitBrand(event:FormEvent<HTMLFormElement>){event.preventDefault();save.mutate();}
  function submitDomain(event:FormEvent<HTMLFormElement>){event.preventDefault();add.mutate();}

  return <section className="space-y-5 rounded-xl border bg-card p-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><p className="text-xs font-semibold uppercase tracking-wider text-primary">Website & digital presence</p><h2 className="mt-1 text-xl font-semibold">Organisation branding and custom domain</h2><p className="mt-1 max-w-3xl text-sm text-muted-foreground">Configure your public website identity. Your organisation keeps its existing users, roles, subscriptions and business data.</p></div>
      <Button variant="outline" size="sm" onClick={()=>void admin.refetch()} disabled={admin.isFetching}><RefreshCw className={"mr-2 size-4 "+(admin.isFetching?"animate-spin":"")}/>Refresh</Button>
    </div>
    {admin.isPending?<p className="text-sm text-muted-foreground">Loading website settings…</p>:
     admin.isError?<div role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive">{describeApiError(admin.error)}<p className="mt-2 text-xs text-muted-foreground">White-label branding and custom domains must be enabled by platform administrator and included in your subscription.</p></div>:<>
      {!admin.data.features.white_label_branding&&<p className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-muted-foreground">White-label branding is not enabled for this organisation. Ask your platform administrator to enable the feature before saving or publishing your website.</p>}
      <form onSubmit={submitBrand} className="space-y-4">
        <div className="flex items-center gap-2"><Palette className="size-5 text-primary"/><h3 className="font-semibold">Brand identity</h3></div>
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Organisation website name" value={settings.site_name} onChange={v=>setSettings(s=>({...s,site_name:v}))}/>
          <Field label="Tagline" value={settings.tagline} onChange={v=>setSettings(s=>({...s,tagline:v}))}/>
          <Field label="Logo image URL (HTTPS)" value={settings.logo_url} onChange={v=>setSettings(s=>({...s,logo_url:v}))}/>
          <Field label="Favicon image URL (HTTPS)" value={settings.favicon_url} onChange={v=>setSettings(s=>({...s,favicon_url:v}))}/>
          <label className="grid gap-1 text-sm">Primary brand colour<input type="color" value={settings.primary_color} onChange={e=>setSettings(s=>({...s,primary_color:e.target.value}))} className="h-10 w-full rounded-md border bg-background p-1"/></label>
          <label className="grid gap-1 text-sm">Accent colour<input type="color" value={settings.accent_color} onChange={e=>setSettings(s=>({...s,accent_color:e.target.value}))} className="h-10 w-full rounded-md border bg-background p-1"/></label>
          <label className="grid gap-1 text-sm">Font family<select value={settings.font_family} onChange={e=>setSettings(s=>({...s,font_family:e.target.value}))} className="h-10 rounded-md border bg-background px-3"><option value="system">System</option><option value="Arial, sans-serif">Arial</option><option value="Georgia, serif">Georgia</option><option value="Verdana, sans-serif">Verdana</option></select></label>
          <Field label="Contact email" value={settings.contact_email} onChange={v=>setSettings(s=>({...s,contact_email:v}))}/>
          <Field label="Contact phone" value={settings.contact_phone} onChange={v=>setSettings(s=>({...s,contact_phone:v}))}/>
          <Field label="Address" value={settings.address} onChange={v=>setSettings(s=>({...s,address:v}))}/>
          <Field label="SEO title" value={settings.seo_title} onChange={v=>setSettings(s=>({...s,seo_title:v}))}/>
        </div>
        <label className="grid gap-1 text-sm">Website description / About<textarea rows={4} maxLength={5000} value={settings.about} onChange={e=>setSettings(s=>({...s,about:e.target.value}))} className="rounded-md border bg-background p-3"/></label>
        <label className="grid gap-1 text-sm">SEO description<textarea rows={2} maxLength={320} value={settings.seo_description} onChange={e=>setSettings(s=>({...s,seo_description:e.target.value}))} className="rounded-md border bg-background p-3"/></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={settings.published} onChange={e=>setSettings(s=>({...s,published:e.target.checked}))} className="size-4"/>Publish organisation website</label>
        <Button type="submit" disabled={save.isPending||!admin.data.features.white_label_branding}><Save className="mr-2 size-4"/>Save branding</Button>
      </form>
      <div className="border-t pt-5">
        <div className="flex items-center gap-2"><Globe2 className="size-5 text-primary"/><h3 className="font-semibold">Custom domains</h3></div>
        <p className="mt-1 text-sm text-muted-foreground">Use a domain you own, such as portal.example.co.ke. Verify ownership, then a platform administrator attaches the hostname to the shared production frontend and activates it after HTTPS is ready.</p>
        {!admin.data.features.custom_domain&&<p className="mt-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-muted-foreground">Custom domains are not enabled for this organisation. Ask your platform administrator to enable the feature.</p>}
        <form onSubmit={submitDomain} className="mt-3 flex flex-wrap gap-2"><input required value={hostname} onChange={e=>setHostname(e.target.value)} placeholder="portal.example.co.ke" className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3 text-sm" disabled={!admin.data.features.custom_domain}/><Button type="submit" disabled={add.isPending||!admin.data.features.custom_domain}>Request domain</Button></form>
        {lastDns&&<div className="mt-3 rounded-lg border bg-muted/40 p-3 text-sm"><p className="font-medium">Add this TXT record at your domain registrar</p><p className="mt-1 break-all text-xs">Type: {lastDns.type} · Name: {lastDns.name} · Value: {lastDns.value}</p></div>}
        <div className="mt-4 space-y-3">
          {(admin.data.domains??[]).map(domain=><div key={domain.id} className="rounded-lg border p-3">
            <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="font-medium">{domain.hostname}{domain.is_primary?" · Primary":""}</p><p className="mt-1 text-xs text-muted-foreground">Ownership: {domain.status} · HTTPS: {domain.tls_status}</p></div><div className="flex flex-wrap gap-2">
              {domain.status==="pending_verification"&&<Button size="sm" variant="outline" onClick={()=>verify.mutate(domain.id)} disabled={verify.isPending||!admin.data.features.custom_domain}>Verify TXT</Button>}
              {domain.status==="active"&&domain.tls_status==="active"&&!domain.is_primary&&<Button size="sm" variant="outline" onClick={()=>primary.mutate(domain.id)} disabled={primary.isPending||!admin.data.features.custom_domain}>Make primary</Button>}
              <Button size="sm" variant="ghost" onClick={()=>remove.mutate(domain.id)} disabled={remove.isPending}><Trash2 className="mr-1 size-4"/>Remove</Button>
            </div></div>
            {domain.verification_txt_value&&domain.status==="pending_verification"&&<p className="mt-2 break-all rounded bg-muted p-2 text-xs">TXT · {domain.verification_txt_name} · {domain.verification_txt_value}</p>}
            {domain.status==="verified"&&<p className="mt-2 text-xs text-amber-700">Ownership verified. platform administrator must attach this domain to the Vercel production project, configure the exact DNS target shown there and activate it after the HTTPS certificate is issued.</p>}
          </div>)}
          {!admin.data.domains?.length&&<p className="rounded-lg border p-4 text-sm text-muted-foreground">No custom domains have been requested.</p>}
        </div>
      </div>
      <div className="flex items-center gap-2 border-t pt-4 text-xs text-muted-foreground"><ShieldCheck className="size-4"/>{admin.data.powered_by||"Powered by OneCore"} — this attribution remains visible on public and authenticated pages.</div>
    </>}
  </section>;
}

function Field({label,value,onChange}:{label:string;value:string;onChange:(value:string)=>void}){
  return <label className="grid gap-1 text-sm">{label}<input value={value} onChange={e=>onChange(e.target.value)} maxLength={1000} className="h-10 rounded-md border bg-background px-3"/></label>;
}
