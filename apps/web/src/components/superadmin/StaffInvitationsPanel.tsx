import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";

type Invitation = { id:number; email:string; platform_role:string; status:string; expires_at:string };
const roles = [
  ["platform_admin","Platform Admin"],["ceo","Chief Executive Officer"],
  ["security_admin","Security Admin"],["cms_admin","CMS Admin"],
  ["support_admin","Support Admin"],["developer_api_admin","Developer/API Admin"],
  ["maintenance_admin","Maintenance Admin"],["incident_commander","Incident Commander"],
  ["release_manager","Release Manager"],["analytics_admin","Analytics Admin"],
  ["recruitment_admin","Recruitment Admin"],["product_developer","Product Delivery Developer"],
  ["client_delivery_manager","Client Delivery Manager"],
];
export function StaffInvitationsPanel({isRoot}:{isRoot:boolean}) {
  const [email,setEmail]=useState("");
  const [role,setRole]=useState("product_developer");
  const [reason,setReason]=useState("");
  const [rows,setRows]=useState<Invitation[]>([]);
  const [busy,setBusy]=useState(false);
  const reload=useCallback(async()=>{try{const r=await apiRequest<Invitation[]>("/admin/platform/staff-invitations?status=pending");setRows(Array.isArray(r)?r:[]);}catch(e){toast.error(describeApiError(e));}},[]);
  useEffect(()=>{void reload();},[reload]);
  async function invite(e:FormEvent){e.preventDefault();if(!isRoot)return;setBusy(true);try{await apiRequest("/admin/platform/staff-invitations",{method:"POST",body:{email:email.trim().toLowerCase(),platform_role:role,reason:reason.trim()}});toast.success("Invitation email queued. The role is activated only after the invite is accepted.");setEmail("");setReason("");await reload();}catch(e){toast.error(describeApiError(e));}finally{setBusy(false);}}
  async function revoke(row:Invitation){const why=window.prompt("Reason for revoking this invitation (minimum 10 characters):");if(!why||why.trim().length<10)return;try{await apiRequest("/admin/platform/staff-invitations/"+row.id+"/revoke",{method:"POST",body:{reason:why.trim()}});toast.success("Invitation revoked");await reload();}catch(e){toast.error(describeApiError(e));}}
  return <section className="rounded-xl border bg-card p-4 space-y-4">
    <div><h3 className="font-semibold">Invite platform staff</h3><p className="text-xs text-muted-foreground mt-1">Root Superadmin only. Each invitation is single-use, expires after seven days, and never grants Root Superadmin. Staff must complete MFA after signing in.</p></div>
    {isRoot?<form onSubmit={invite} className="grid gap-3 sm:grid-cols-2">
      <div><Label htmlFor="staff-invite-email">Staff email</Label><Input id="staff-invite-email" type="email" required value={email} onChange={e=>setEmail(e.target.value)} /></div>
      <div><Label htmlFor="staff-invite-role">Platform role</Label><select id="staff-invite-role" className="h-10 w-full rounded-md border bg-background px-3 text-sm" value={role} onChange={e=>setRole(e.target.value)}>{roles.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></div>
      <div className="sm:col-span-2"><Label htmlFor="staff-invite-reason">Reason / approval reference</Label><Input id="staff-invite-reason" required minLength={5} value={reason} onChange={e=>setReason(e.target.value)} /></div>
      <div className="sm:col-span-2"><Button type="submit" disabled={busy}>{busy?"Sending invitation…":"Send staff invitation"}</Button></div>
    </form>:<p className="text-sm text-muted-foreground">Only Root Superadmin can issue or revoke platform staff invitations.</p>}
    <div className="space-y-2"><h4 className="text-sm font-semibold">Pending invitations</h4>
      {rows.length===0?<p className="text-sm text-muted-foreground">No pending invitations.</p>:rows.map(row=><div key={row.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3">
        <div className="min-w-0"><p className="break-all text-sm font-medium">{row.email}</p><p className="text-xs text-muted-foreground">{roles.find(x=>x[0]===row.platform_role)?.[1]??row.platform_role} · expires {new Date(row.expires_at).toLocaleString()}</p></div>
        {isRoot&&<Button size="sm" variant="outline" onClick={()=>void revoke(row)}>Revoke</Button>}
      </div>)}
    </div>
  </section>;
}
