import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Building2, RefreshCw, ShieldAlert, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Overview = { organizations: number; users: number; providers: Record<string, unknown>[] };
export const Route = createFileRoute("/superadmin")({
  head: () => pageHead({ title: "Platform administration", description: "Restricted OneCore platform administration.", path: "/superadmin", noindex: true }),
  component: Superadmin,
});

function Superadmin() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const overview = useQuery({ queryKey: ["platform-admin-overview"], queryFn: () => apiRequest<Overview>("/admin/overview"), enabled: !!token, retry: false });
  const [title,setTitle]=useState("");
  const [message,setMessage]=useState("");
  const [severity,setSeverity]=useState("info");
  const [saving,setSaving]=useState(false);

  async function publishDraft(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true);
    try {
      const draft=await apiRequest<{id:number}>("/admin/notices",{method:"POST",body:{title,message,severity,audience:{}}});
      await apiRequest("/admin/notices/"+draft.id+"/publish",{method:"POST"});
      toast.success("Platform notice published");
      setTitle("");setMessage("");setSeverity("info");
      await qc.invalidateQueries({queryKey:["platform-admin-overview"]});
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setSaving(false); }
  }

  return <SiteLayout>
    <PageHero eyebrow="Restricted administration" title="OneCore platform control" intro="This route is intentionally not linked from public navigation. Access is verified by the OneCore platform-admin API." />
    <Section>
      {!token ? <EmptyNotice title="Administrator sign-in required" body="Sign in with an authorized platform administrator account. Ordinary customer accounts cannot access this area." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /> :
      overview.isPending ? <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Verifying platform administrator permissions…</div> :
      overview.isError ? <div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive" /> Access denied or API unavailable</div><p className="mt-2 text-sm text-muted-foreground">{describeApiError(overview.error)}</p><p className="mt-2 text-xs text-muted-foreground">The server must authorize the account as root_superadmin or platform_admin. Hiding this URL is not a security control; backend authorization is mandatory.</p></div> :
      <div className="space-y-8">
        <div className="flex items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Live platform data from the protected API</p><Button variant="outline" onClick={()=>overview.refetch()} disabled={overview.isFetching}><RefreshCw className="mr-2 size-4" /> Refresh</Button></div>
        <div className="grid gap-4 md:grid-cols-3">
          <Metric icon={<Building2 className="size-5"/>} label="Organizations" value={overview.data.organizations}/>
          <Metric icon={<Users className="size-5"/>} label="User accounts" value={overview.data.users}/>
          <Metric icon={<Activity className="size-5"/>} label="Integration providers" value={overview.data.providers?.length ?? 0}/>
        </div>
        <div className="rounded-xl border bg-card p-6">
          <h2 className="text-lg font-semibold">Publish a platform notice</h2>
          <p className="mt-1 text-sm text-muted-foreground">Creates a draft and publishes it through the protected platform notice workflow.</p>
          <form onSubmit={publishDraft} className="mt-5 grid gap-4">
            <label className="text-sm">Title<input required minLength={3} maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
            <label className="text-sm">Message<textarea required maxLength={5000} rows={4} value={message} onChange={e=>setMessage(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
            <label className="text-sm">Severity<select value={severity} onChange={e=>setSeverity(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="info">Information</option><option value="success">Success</option><option value="warning">Warning</option><option value="critical">Critical</option></select></label>
            <div><Button type="submit" disabled={saving}>{saving?"Publishing…":"Publish notice"}</Button></div>
          </form>
        </div>
        <div className="rounded-xl border bg-card p-6"><h2 className="font-semibold">Provider health</h2><pre className="mt-3 overflow-x-auto rounded-lg bg-muted p-4 text-xs">{JSON.stringify(overview.data.providers,null,2)}</pre></div>
        <p className="text-xs text-muted-foreground">Administrative actions are executed by backend endpoints that enforce platform roles. High-impact governance, CMS, billing controls, user suspension and audit exports are not exposed here unless corresponding protected APIs exist.</p>
      </div>}
    </Section>
  </SiteLayout>;
}
function Metric({icon,label,value}:{icon:React.ReactNode;label:string;value:number}) { return <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-2 text-muted-foreground">{icon}<span className="text-sm">{label}</span></div><p className="mt-3 text-3xl font-semibold tabular-nums">{value.toLocaleString()}</p></div>; }
