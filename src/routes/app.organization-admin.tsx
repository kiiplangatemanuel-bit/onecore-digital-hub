import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Users, Mail, GitBranch, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toggleAllMemberBranches, toggleMemberBranchScope } from "@/lib/branch-scope";
import { toast } from "sonner";

type Branch = { id: string; code: string; name: string; address?: string };
type Invitation = { id: number; email: string; role: string; branch_scope: string; expires_at: string; accepted_at?: string | null; revoked_at?: string | null };
type Member = { id: number; user_id: number; email: string; full_name: string; role: string; branch_scope: string; is_active: boolean; user_is_active: boolean };
type MemberEdit = { role: string; branch_scope: string };
const MEMBER_ROLE_OPTIONS = [
  "org_admin", "branch_admin", "manager", "accountant", "staff", "viewer",
  "teacher", "guardian", "school_admin", "hr_admin", "hr_manager",
  "payroll_manager", "payroll_approver", "payroll_payment", "payroll_accounting", "developer",
] as const;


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
  const [memberEdits,setMemberEdits] = useState<Record<number,MemberEdit>>({});
  const branches = useQuery({ queryKey:["org-admin-branches",orgId], queryFn:()=>apiRequest<Branch[]>("/branches"), enabled:!!token && !!orgId, retry:false });
  const invitations = useQuery({ queryKey:["org-admin-invitations",orgId], queryFn:()=>apiRequest<Invitation[]>("/invitations"), enabled:!!token && !!orgId, retry:false });
  const members = useQuery({ queryKey:["org-admin-members",orgId], queryFn:()=>apiRequest<Member[]>("/members"), enabled:!!token && !!orgId, retry:false });
  const refresh=()=>{void client.invalidateQueries({queryKey:["org-admin-branches",orgId]});void client.invalidateQueries({queryKey:["org-admin-invitations",orgId]});void client.invalidateQueries({queryKey:["org-admin-members",orgId]});void client.invalidateQueries({queryKey:["organizations"]});};
  const addBranch=useMutation({mutationFn:()=>apiRequest<Branch>("/branches",{method:"POST",body:{code:branchCode.trim().toUpperCase(),name:branchName.trim(),address:branchAddress.trim()}}),onSuccess:()=>{toast.success("Branch created");setBranchCode("");setBranchName("");setBranchAddress("");refresh();},onError:e=>toast.error(describeApiError(e))});
  const invite=useMutation({mutationFn:()=>apiRequest<Invitation>("/invitations",{method:"POST",body:{email:email.trim().toLowerCase(),role,branch_scope:branchScope}}),onSuccess:()=>{toast.success("Invitation email queued");setEmail("");refresh();},onError:e=>toast.error(describeApiError(e))});
  const revoke=useMutation({mutationFn:(id:number)=>apiRequest<void>(`/invitations/${id}`,{method:"DELETE"}),onSuccess:()=>{toast.success("Invitation revoked");refresh();},onError:e=>toast.error(describeApiError(e))});
  const updateMember=useMutation({
    mutationFn:(input:{id:number;role:string;branch_scope:string;is_active:boolean})=>apiRequest<Member>(`/members/${input.id}`,{method:"PATCH",body:{role:input.role,branch_scope:input.branch_scope,is_active:input.is_active}}),
    onSuccess:()=>{toast.success("Staff access updated");refresh();},
    onError:e=>toast.error(describeApiError(e)),
  });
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
          <label className="block text-sm font-medium">Role<select value={role} onChange={e=>setRole(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{["staff","viewer","manager","branch_admin","accountant","hr_admin","hr_manager","payroll_manager"].map(r=><option key={r} value={r}>{r.replaceAll("_"," ")}</option>)}</select></label>
          <label className="block text-sm font-medium">Branch access<select value={branchScope} onChange={e=>setBranchScope(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="*">All branches (within this organization)</option>{branches.data?.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
          <Button type="submit" disabled={invite.isPending}>{invite.isPending?"Sending invitation…":"Send invitation email"}</Button>
        </form>
        <div className="mt-5 space-y-2">{invitations.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(invitations.error)}</p>:invitations.data?.map(x=><div key={x.id} className="flex items-center justify-between gap-3 rounded-lg border p-3"><div className="min-w-0"><p className="truncate text-sm font-medium">{x.email}</p><p className="text-xs text-muted-foreground">{x.role.replaceAll("_"," ")} · {x.accepted_at?"Accepted":x.revoked_at?"Revoked":new Date(x.expires_at).toLocaleDateString()}</p></div>{!x.accepted_at&&!x.revoked_at?<Button size="sm" variant="outline" disabled={revoke.isPending} onClick={()=>revoke.mutate(x.id)}>Revoke</Button>:null}</div>)}</div>
      </section>
    </div>
    <section className="mt-6 rounded-xl border bg-card p-5"><h2 className="flex items-center gap-2 text-lg font-semibold"><ShieldCheck className="size-5 text-primary"/> Staff and access</h2><p className="mt-1 text-sm text-muted-foreground">Manage each member’s organization role and branch scope. All changes are checked by the API against organization ownership, branch isolation and last-administrator safeguards.</p>
      {members.isError?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(members.error)}</p>:<div className="mt-4 overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead><tr className="border-b text-muted-foreground"><th className="p-2">Name</th><th className="p-2">Email</th><th className="p-2">Role</th><th className="p-2">Branch access</th><th className="p-2">Status</th><th className="p-2">Actions</th></tr></thead><tbody>{members.data?.map(m=>{const edit=memberEdits[m.id]??{role:m.role,branch_scope:m.branch_scope};const active=m.is_active&&m.user_is_active;return <tr key={m.id} className="border-b"><td className="p-2">{m.full_name||"—"}</td><td className="p-2">{m.email}</td><td className="p-2"><select aria-label={`Role for ${m.email}`} value={edit.role} onChange={e=>setMemberEdits(current=>({...current,[m.id]:{...edit,role:e.target.value}}))} className="h-9 rounded-md border bg-background px-2">{[...new Set([...MEMBER_ROLE_OPTIONS,m.role])].map(value=><option key={value} value={value}>{value.replaceAll("_"," ")}</option>)}</select></td><td className="p-2"><fieldset className="min-w-44 space-y-1" aria-label={`Branch access for ${m.email}`}><legend className="sr-only">{`Branch access for ${m.email}`}</legend><label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={edit.branch_scope==="*"} onChange={e=>setMemberEdits(current=>({...current,[m.id]:{...edit,branch_scope:toggleAllMemberBranches(e.target.checked,branches.data?.map(branch=>branch.id)??[])}}))}/> All branches</label>{branches.data?.map(branch=>{const selected=edit.branch_scope==="*"||edit.branch_scope.split(",").includes(branch.id);return <label key={branch.id} className="flex items-center gap-2 text-xs"><input type="checkbox" checked={selected} disabled={edit.branch_scope==="*"} onChange={e=>{const nextScope=toggleMemberBranchScope(edit.branch_scope,branch.id,e.target.checked);if(nextScope!==edit.branch_scope)setMemberEdits(current=>({...current,[m.id]:{...edit,branch_scope:nextScope}}));}}/> {branch.name}</label>;})}</fieldset></td><td className="p-2">{active?"Active":"Inactive"}</td><td className="p-2"><div className="flex flex-wrap gap-2"><Button size="sm" disabled={updateMember.isPending} onClick={()=>updateMember.mutate({id:m.id,role:edit.role,branch_scope:edit.branch_scope,is_active:m.is_active})}>Save</Button><Button size="sm" variant="outline" disabled={updateMember.isPending} onClick={()=>updateMember.mutate({id:m.id,role:edit.role,branch_scope:edit.branch_scope,is_active:!m.is_active})}>{m.is_active?"Deactivate":"Reactivate"}</Button></div></td></tr>;})}</tbody></table></div>}
    </section>
    <p className="mt-5 text-xs text-muted-foreground">Invitation delivery uses the encrypted OneCore email outbox and the configured Resend worker. Invitees must sign in with the exact invited email address before accepting.</p>
  </Section></SiteLayout>;
}
