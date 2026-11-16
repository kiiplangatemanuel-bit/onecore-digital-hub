import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Users, Mail, GitBranch, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Branch = { id: string; code: string; name: string; address?: string };
type Invitation = { id: number; email: string; role: string; branch_scope: string; expires_at: string; accepted_at?: string | null; revoked_at?: string | null };
type Member = { id: number; user_id: number; email: string; full_name: string; role: string; branch_scope: string; is_active: boolean; user_is_active: boolean };

export const Route = createFileRoute("/app/organization-admin")({
  head: () => pageHead({ title: "Organization setup and staff", description: "Set up your organization, branches and staff access.", path: "/app/organization-admin", noindex: true }),
  component: OrganizationAdmin,
});

function OrganizationAdmin() {
  const token = getAccessToken();
  const orgId = getActiveOrganizationId();
  const client = useQueryClient();
  const [branchCode,setBranchCode] = useState("");
  const [branchName,setBranchName] = useState("");
  const [branchAddress,setBranchAddress] = useState("");
  const [email,setEmail] = useState("");
  const [role,setRole] = useState("staff");
  const [branchScope,setBranchScope] = useState("*");
  const branches = useQuery({ queryKey:["org-admin-branches",orgId], queryFn:()=>apiRequest<Branch[]>("/branches"), enabled:!!token && !!orgId, retry:false });
  const invitations = useQuery({ queryKey:["org-admin-invitations",orgId], queryFn:()=>apiRequest<Invitation[]>("/invitations"), enabled:!!token && !!orgId, retry:false });
  const members = useQuery({ queryKey:["org-admin-members",orgId], queryFn:()=>apiRequest<Member[]>("/members"), enabled:!!token && !!orgId, retry:false });
  const refresh=()=>{void client.invalidateQueries({queryKey:["org-admin-branches",orgId]});void client.invalidateQueries({queryKey:["org-admin-invitations",orgId]});void client.invalidateQueries({queryKey:["org-admin-members",orgId]});void client.invalidateQueries({queryKey:["organizations"]});};
  const addBranch=useMutation({mutationFn:()=>apiRequest<Branch>("/branches",{method:"POST",body:{code:branchCode.trim().toUpperCase(),name:branchName.trim(),address:branchAddress.trim()}}),onSuccess:()=>{toast.success("Branch created");setBranchCode("");setBranchName("");setBranchAddress("");refresh();},onError:e=>toast.error(describeApiError(e))});
  const invite=useMutation({mutationFn:()=>apiRequest<Invitation>("/invitations",{method:"POST",body:{email:email.trim().toLowerCase(),role,branch_scope:branchScope}}),onSuccess:()=>{toast.success("Invitation email queued");setEmail("");refresh();},onError:e=>toast.error(describeApiError(e))});
  const revoke=useMutation({mutationFn:(id:number)=>apiRequest<void>(`/invitations/${id}`,{method:"DELETE"}),onSuccess:()=>{toast.success("Invitation revoked");refresh();},onError:e=>toast.error(describeApiError(e))});
  if(!token) return <SiteLayout><Section><EmptyNotice title="Sign in required" body="Sign in to manage your organization." action={<Link className="text-primary underline" to="/login">Sign in</Link>} /></Section></SiteLayout>;
  if(!orgId) return <SiteLayout><Section><EmptyNotice title="Choose an organization" body="Return to your workspace and select the organization you want to configure." action={<Link className="text-primary underline" to="/app">Open workspace</Link>} /></Section></SiteLayout>;
  const activeInvites=invitations.data?.filter(x=>!x.accepted_at&&!x.revoked_at)??[];
  return <SiteLayout><PageHero eyebrow="Organization administration" title="Set up your organization" intro="Configure branches, invite your team by email and manage access from one place." /><Section>
    <div className="mb-6 flex flex-wrap gap-3"><Link to="/app" className="text-sm font-semibold text-primary underline">← Workspace</Link><span className="text-sm text-muted-foreground">Organization ID: {orgId}</span></div>
    <div className="grid gap-4 sm:grid-cols-3 mb-8">
      <div className="rounded-xl border bg-card p-5"><GitBranch className="size-5 text-primary"/><p className="mt-3 text-2xl font-semibold">{branches.data?.length??"—"}</p><p className="text-sm text-muted-foreground">Branches configured</p></div>
      <div className="rounded-xl border bg-card p-5"><Users className="size-5 text-primary"/><p className="mt-3 text-2xl font-semibold">{members.data?.length??"—"}</p><p className="text-sm text-muted-foreground">Organisation members</p></div>
      <div className="rounded-xl border bg-card p-5"><Mail className="size-5 text-primary"/><p className="mt-3 text-2xl font-semibold">{activeInvites.length}</p><p className="text-sm text-muted-foreground">Pending invitations</p></div>
    </div>
    <div className="grid gap-6 lg:grid-cols-2">
      <section className="rounded-xl border bg-card p-5"><h2 className="flex items-center gap-2 text-lg font-semibold"><Building2 className="size-5 text-primary"/> Add a branch</h2><p className="mt-1 text-sm text-muted-foreground">Branches belong only to the selected organization.</p>
        <form className="mt-4 space-y-3" onSubmit={e=>{e.preventDefault();addBranch.mutate();}}>
          <label className="block text-sm font-medium">Branch code<input required minLength={2} maxLength={40} value={branchCode} onChange={e=>setBranchCode(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm font-medium">Branch name<input required minLength={2} value={branchName} onChange={e=>setBranchName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm font-medium">Address (optional)<input value={branchAddress} onChange={e=>setBranchAddress(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <Button type="submit" disabled={addBranch.isPending}>{addBranch.isPending?"Creating…":"Create branch"}</Button>
        </form>
        <div className="mt-5 space-y-2">{branches.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(branches.error)}</p>:branches.data?.map(b=><div key={b.id} className="rounded-lg border p-3"><p className="font-medium">{b.name}</p><p className="text-xs text-muted-foreground">{b.code} · {b.address||"No address"}</p></div>)}</div>
      </section>
      <section className="rounded-xl border bg-card p-5"><h2 className="flex items-center gap-2 text-lg font-semibold"><Mail className="size-5 text-primary"/> Invite staff by email</h2><p className="mt-1 text-sm text-muted-foreground">Each invitation is single-use, expires after seven days and is restricted to this organization.</p>
        <form className="mt-4 space-y-3" onSubmit={e=>{e.preventDefault();invite.mutate();}}>
          <label className="block text-sm font-medium">Staff email<input required type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="staff@example.com" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm font-medium">Role<select value={role} onChange={e=>setRole(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{["staff","viewer","manager","branch_admin","accountant","hr_admin","hr_manager","payroll_manager","org_admin"].map(r=><option key={r} value={r}>{r.replaceAll("_"," ")}</option>)}</select></label>
          <label className="block text-sm font-medium">Branch access<select value={branchScope} onChange={e=>setBranchScope(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="*">All branches (within this organization)</option>{branches.data?.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
          <Button type="submit" disabled={invite.isPending}>{invite.isPending?"Sending invitation…":"Send invitation email"}</Button>
        </form>
        <div className="mt-5 space-y-2">{invitations.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(invitations.error)}</p>:invitations.data?.map(x=><div key={x.id} className="flex items-center justify-between gap-3 rounded-lg border p-3"><div className="min-w-0"><p className="truncate text-sm font-medium">{x.email}</p><p className="text-xs text-muted-foreground">{x.role.replaceAll("_"," ")} · {x.accepted_at?"Accepted":x.revoked_at?"Revoked":new Date(x.expires_at).toLocaleDateString()}</p></div>{!x.accepted_at&&!x.revoked_at?<Button size="sm" variant="outline" disabled={revoke.isPending} onClick={()=>revoke.mutate(x.id)}>Revoke</Button>:null}</div>)}</div>
      </section>
    </div>
    <section className="mt-6 rounded-xl border bg-card p-5"><h2 className="flex items-center gap-2 text-lg font-semibold"><ShieldCheck className="size-5 text-primary"/> Staff and access</h2><p className="mt-1 text-sm text-muted-foreground">Only verified, active organization members are listed here. Changes remain scoped to this organization.</p>
      {members.isError?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(members.error)}</p>:<div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b text-muted-foreground"><th className="p-2">Name</th><th className="p-2">Email</th><th className="p-2">Role</th><th className="p-2">Status</th></tr></thead><tbody>{members.data?.map(m=><tr key={m.id} className="border-b"><td className="p-2">{m.full_name||"—"}</td><td className="p-2">{m.email}</td><td className="p-2">{m.role.replaceAll("_"," ")}</td><td className="p-2">{m.is_active&&m.user_is_active?"Active":"Inactive"}</td></tr>)}</tbody></table></div>}
    </section>
    <p className="mt-5 text-xs text-muted-foreground">Invitation delivery uses the encrypted OneCore email outbox and the configured Resend worker. Invitees must sign in with the exact invited email address before accepting.</p>
  </Section></SiteLayout>;
}
