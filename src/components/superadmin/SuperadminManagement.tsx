import { useCallback, useEffect, useState } from "react";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "sonner";

type Row = Record<string, unknown>;
const card = "rounded-xl border bg-card p-4";
const field = "h-10 w-full rounded-md border bg-background px-3 text-sm";
const asText = (value: unknown) => value == null || value === "" ? "—" : String(value);
const asBool = (value: unknown) => value === true;

function useLiveRows(path: string) {
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    setLoading(true); setError("");
    try { const result = await apiRequest<Row[]>(path); setRows(Array.isArray(result) ? result : []); }
    catch (cause) { setRows([]); setError(describeApiError(cause)); }
    finally { setLoading(false); }
  }, [path]);
  useEffect(() => { void reload(); }, [reload]);
  return { rows, loading, error, reload };
}

function PanelState({ loading, error, empty }: { loading: boolean; error: string; empty: boolean }) {
  if (loading) return <p role="status" className="py-6 text-sm text-muted-foreground">Loading live records…</p>;
  if (error) return <p role="alert" className="py-6 text-sm text-destructive">{error}</p>;
  if (empty) return <p className="py-6 text-sm text-muted-foreground">No matching records.</p>;
  return null;
}

export function OrganizationsPanel({ canManage }: { canManage: boolean }) {
  const [search, setSearch] = useState("");
  const [active, setActive] = useState("all");
  const path = "/admin/platform/organizations?q=" + encodeURIComponent(search.trim()) + "&limit=100" + (active === "all" ? "" : "&active=" + active);
  const { rows, loading, error, reload } = useLiveRows(path);
  async function changeStatus(row: Row) {
    const next = !asBool(row.is_active);
    const reason = window.prompt("Reason for " + (next ? "reactivating" : "suspending") + " this organization (minimum 3 characters):");
    if (!reason || reason.trim().length < 3) { toast.error("A meaningful reason is required."); return; }
    try {
      await apiRequest("/admin/platform/organizations/" + row.id + "/status", { method: "PATCH", body: { is_active: next, reason: reason.trim() } });
      toast.success(next ? "Organization reactivated" : "Organization suspended"); await reload();
    } catch (cause) { toast.error(describeApiError(cause)); }
  }
  return <section className={card} aria-label="Organization lifecycle management">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-semibold">Organization directory</h3><p className="text-xs text-muted-foreground">Search tenants and manage activation state. Suspension is audited by the API.</p></div><Button variant="outline" size="sm" onClick={reload} disabled={loading}>Refresh</Button></div>
    <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_180px]"><Input aria-label="Search organizations" placeholder="Name or slug" value={search} onChange={e=>setSearch(e.target.value)}/><select aria-label="Organization status filter" className={field} value={active} onChange={e=>setActive(e.target.value)}><option value="all">All statuses</option><option value="true">Active</option><option value="false">Suspended</option></select></div>
    <PanelState loading={loading} error={error} empty={!rows.length}/>
    {!loading && !error && <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[680px] text-left text-sm"><thead><tr className="border-b text-xs text-muted-foreground"><th className="p-2">Organization</th><th className="p-2">Country / Industry</th><th className="p-2">Members</th><th className="p-2">Status</th><th className="p-2">Created</th><th className="p-2">Action</th></tr></thead><tbody>{rows.map(row=><tr key={String(row.id)} className="border-b last:border-0"><td className="p-2"><strong>{asText(row.name)}</strong><p className="text-xs text-muted-foreground">{asText(row.slug)} · #{asText(row.id)}</p></td><td className="p-2">{asText(row.country)} / {asText(row.industry)}</td><td className="p-2 tabular-nums">{asText(row.member_count)}</td><td className="p-2">{asBool(row.is_active)?"Active":"Suspended"}{row.is_test_tenant===true?" · Test":""}</td><td className="p-2 text-xs">{row.created_at?new Date(String(row.created_at)).toLocaleDateString():"—"}</td><td className="p-2">{canManage?<Button size="sm" variant="outline" onClick={()=>void changeStatus(row)}>{asBool(row.is_active)?"Suspend":"Reactivate"}</Button>:<span className="text-xs text-muted-foreground">Read only</span>}</td></tr>)}</tbody></table></div>}
  </section>;
}

const roleOptions = ["platform_admin","security_admin","cms_admin","support_admin","developer_api_admin","maintenance_admin","incident_commander","release_manager","analytics_admin","recruitment_admin"];
export function UsersPanel({ canManage, isRoot, currentUserId }: { canManage: boolean; isRoot: boolean; currentUserId: number }) {
  const [search, setSearch] = useState("");
  const [active, setActive] = useState("all");
  const [selected, setSelected] = useState<Row | null>(null);
  const [roles, setRoles] = useState<Row[]>([]);
  const [profileName, setProfileName] = useState("");
  const [profilePhone, setProfilePhone] = useState("");
  const [reason, setReason] = useState("");\n  const [selectedRole, setSelectedRole] = useState("");
  const [permission, setPermission] = useState("");
  const [effect, setEffect] = useState("grant");
  const [overrideReason, setOverrideReason] = useState("");
  const [overrides, setOverrides] = useState<Row[]>([]);
  const path = "/admin/platform/users?q=" + encodeURIComponent(search.trim()) + "&limit=200" + (active === "all" ? "" : "&active=" + active);
  const { rows, loading, error, reload } = useLiveRows(path);
  useEffect(()=>{ apiRequest<Row[]>("/admin/platform/roles").then(setRoles).catch(()=>setRoles([])); },[]);
  async function selectUser(row: Row) {
    setSelected(row); setProfileName(String(row.full_name??"")); setProfilePhone(String(row.phone??"")); setReason(""); setSelectedRole(String(row.platform_role??""));
    if (isRoot) {
      try { const result = await apiRequest<Row>("/admin/platform/users/"+row.id+"/permissions"); setOverrides(Array.isArray(result.overrides)?result.overrides:[]); }
      catch (cause) { toast.error(describeApiError(cause)); setOverrides([]); }
    }
  }
  async function saveProfile(e: React.FormEvent) {
    e.preventDefault(); if(!selected || reason.trim().length<3)return;
    try { await apiRequest("/admin/platform/users/"+selected.id+"/profile",{method:"PATCH",body:{full_name:profileName.trim(),phone:profilePhone.trim(),reason:reason.trim()}}); toast.success("User profile updated"); setReason(""); await reload(); }
    catch(cause){toast.error(describeApiError(cause));}
  }
  async function setStatus(row: Row) {
    const next=!asBool(row.is_active); const why=window.prompt("Reason for "+(next?"reactivating":"suspending")+" this account (minimum 3 characters):");
    if(!why||why.trim().length<3){toast.error("A meaningful reason is required.");return;}
    try{await apiRequest("/admin/platform/users/"+row.id+"/status",{method:"PATCH",body:{is_active:next,reason:why.trim()}});toast.success(next?"User reactivated":"User suspended; existing sessions invalidated");await reload();if(selected?.id===row.id)setSelected({...row,is_active:next});}
    catch(cause){toast.error(describeApiError(cause));}
  }
  async function assignRole(e: React.FormEvent) {
    e.preventDefault(); if(!selected||reason.trim().length<3)return;
    const value=selectedRole;
    if(!roleOptions.includes(value)){toast.error("Select an assignable platform role.");return;}
    try{const updated=await apiRequest<Row>("/admin/platform/users/"+selected.id+"/role",{method:"PATCH",body:{platform_role:value,reason:reason.trim()}});setSelected(updated);setReason("");setOverrides([]);toast.success("Platform role updated; previous sessions invalidated and role-specific overrides cleared");await reload();}
    catch(cause){toast.error(describeApiError(cause));}
  }
  async function saveOverride(e: React.FormEvent) {
    e.preventDefault(); if(!selected||!permission.trim()||overrideReason.trim().length<3)return;
    try{await apiRequest("/admin/platform/users/"+selected.id+"/permissions",{method:"PUT",body:{permission:permission.trim(),effect,reason:overrideReason.trim()}});const result=await apiRequest<Row>("/admin/platform/users/"+selected.id+"/permissions");setOverrides(Array.isArray(result.overrides)?result.overrides:[]);setOverrideReason("");toast.success("Permission override saved and audited");}
    catch(cause){toast.error(describeApiError(cause));}
  }
  return <div className="grid gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(320px,.9fr)]">
    <section className={card} aria-label="Platform user management"><div className="flex items-center justify-between gap-2"><div><h3 className="font-semibold">User directory</h3><p className="text-xs text-muted-foreground">Search accounts, inspect platform roles and manage account status.</p></div><Button size="sm" variant="outline" onClick={reload} disabled={loading}>Refresh</Button></div>
      <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_160px]"><Input aria-label="Search users" placeholder="Name or email" value={search} onChange={e=>setSearch(e.target.value)}/><select aria-label="User status filter" className={field} value={active} onChange={e=>setActive(e.target.value)}><option value="all">All statuses</option><option value="true">Active</option><option value="false">Inactive</option></select></div>
      <PanelState loading={loading} error={error} empty={!rows.length}/>
      {!loading&&!error&&<div className="mt-3 max-h-[650px] space-y-2 overflow-y-auto">{rows.map(row=><article key={String(row.id)} className={"rounded-lg border p-3 "+(selected?.id===row.id?"border-primary bg-primary/5":"")}><button type="button" onClick={()=>void selectUser(row)} className="w-full text-left"><div className="flex items-start justify-between gap-2"><div><strong className="text-sm">{asText(row.full_name)}</strong><p className="text-xs text-muted-foreground">{asText(row.email)} · #{asText(row.id)}</p></div><span className="text-xs">{asBool(row.is_active)?"Active":"Inactive"}</span></div><p className="mt-1 text-xs text-muted-foreground">{asText(row.platform_role)} · {asText(row.organization_count)} organizations</p></button><div className="mt-2 flex justify-end">{canManage&&row.platform_role!=="root_superadmin"&&row.id!==currentUserId&&(row.platform_role!=="platform_admin"||isRoot)?<Button size="sm" variant="outline" onClick={()=>void setStatus(row)}>{asBool(row.is_active)?"Suspend":"Reactivate"}</Button>:null}</div></article>)}</div>}
    </section>
    <section className={card} aria-label="Selected user details">{!selected?<p className="py-10 text-center text-sm text-muted-foreground">Select a user to inspect profile and access.</p>:<div className="space-y-4"><div><h3 className="font-semibold">{asText(selected.full_name)}</h3><p className="text-xs text-muted-foreground">{asText(selected.email)} · {asText(selected.platform_role)}</p></div>
      {canManage&&<form onSubmit={saveProfile} className="space-y-2 border-t pt-3"><h4 className="text-sm font-semibold">Profile details</h4><Label htmlFor="platform-user-name">Full name</Label><Input id="platform-user-name" value={profileName} onChange={e=>setProfileName(e.target.value)} required minLength={2}/><Label htmlFor="platform-user-phone">Phone</Label><Input id="platform-user-phone" value={profilePhone} onChange={e=>setProfilePhone(e.target.value)}/><Label htmlFor="platform-user-reason">Reason</Label><Textarea id="platform-user-reason" value={reason} onChange={e=>setReason(e.target.value)} required minLength={3}/><Button size="sm" type="submit">Save profile</Button></form>}
      {isRoot&&selected.platform_role!=="root_superadmin"&&<form onSubmit={assignRole} className="space-y-2 border-t pt-3"><h4 className="text-sm font-semibold">Assign platform role</h4><select id="platform-role-select" className={field} value={selectedRole} onChange={e=>setSelectedRole(e.target.value)}><option value="" disabled>Select role</option>{roles.filter(role=>role.assignable===true).map(role=><option key={String(role.code)} value={String(role.code)}>{String(role.name)}</option>)}</select><Label htmlFor="platform-role-reason">Reason for role change</Label><Textarea id="platform-role-reason" value={reason} onChange={e=>setReason(e.target.value)} required minLength={3}/><Button size="sm" type="submit">Assign role</Button><p className="text-xs text-muted-foreground">Root-only API. Role changes revoke existing sessions and clear permission overrides.</p></form>}
      {isRoot&&selected.platform_role!=="root_superadmin"&&<form onSubmit={saveOverride} className="space-y-2 border-t pt-3"><h4 className="text-sm font-semibold">Individual permission override</h4><Input aria-label="Permission key" placeholder="e.g. audit.read" value={permission} onChange={e=>setPermission(e.target.value)}/><select className={field} value={effect} onChange={e=>setEffect(e.target.value)}><option value="grant">Grant</option><option value="revoke">Revoke</option><option value="inherit">Inherit role default</option></select><Textarea aria-label="Permission override reason" placeholder="Reason (minimum 3 characters)" value={overrideReason} onChange={e=>setOverrideReason(e.target.value)}/><Button size="sm" type="submit">Save override</Button><div className="space-y-1 text-xs"><p className="font-semibold">Current overrides</p>{overrides.length?overrides.map((item,index)=><p key={index}>{String(item.permission)} · {String(item.effect)} · {String(item.reason)}</p>):<p className="text-muted-foreground">No individual overrides.</p>}</div></form>}
    </div>}</section>
  </div>;
}

export function RolesPanel() {
  const { rows, loading, error, reload } = useLiveRows("/admin/platform/roles");
  return <section className={card}><div className="flex items-center justify-between"><div><h3 className="font-semibold">Platform role catalogue</h3><p className="text-xs text-muted-foreground">Role capabilities are supplied by the backend allow-list. Role assignment is restricted to Root Superadmin.</p></div><Button size="sm" variant="outline" onClick={reload} disabled={loading}>Refresh</Button></div><PanelState loading={loading} error={error} empty={!rows.length}/>{!loading&&!error&&<div className="mt-3 grid gap-3 md:grid-cols-2">{rows.map(row=><article key={String(row.code)} className="rounded-lg border p-3"><div className="flex items-start justify-between gap-2"><h4 className="font-semibold">{asText(row.name)}</h4><span className="rounded-full border px-2 py-1 text-[10px]">{row.assignable===true?"Assignable":"Protected"}</span></div><p className="mt-1 text-xs text-muted-foreground">{asText(row.scope)}</p><details className="mt-2"><summary className="cursor-pointer text-xs font-medium">Effective role permissions ({Array.isArray(row.permissions)?row.permissions.length:0})</summary><div className="mt-2 flex flex-wrap gap-1">{(Array.isArray(row.permissions)?row.permissions:[]).map((permission,index)=><span key={index} className="rounded bg-muted px-2 py-1 text-[10px]">{String(permission)}</span>)}</div></details></article>)}</div>}</section>;
}

export function AuditPanel() {
  const [search,setSearch]=useState("");
  const [organizationId,setOrganizationId]=useState("");
  const [selected,setSelected]=useState<Row|null>(null);
  const path="/admin/platform/audit?q="+encodeURIComponent(search.trim())+"&limit=500"+(organizationId.trim()?"&organization_id="+encodeURIComponent(organizationId.trim()):"");
  const {rows,loading,error,reload}=useLiveRows(path);
  return <section className={card} aria-label="Platform audit inspection"><div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-semibold">Platform audit trail</h3><p className="text-xs text-muted-foreground">Read-only inspection of recorded actor, action, resource, tenant and timestamp details.</p></div><Button size="sm" variant="outline" onClick={reload} disabled={loading}>Refresh</Button></div>
    <div className="mt-4 grid gap-2 sm:grid-cols-2"><Input aria-label="Search audit events" placeholder="Action, resource or detail" value={search} onChange={e=>setSearch(e.target.value)}/><Input aria-label="Filter audit by organization ID" inputMode="numeric" placeholder="Organization ID (optional)" value={organizationId} onChange={e=>setOrganizationId(e.target.value)}/></div>
    <PanelState loading={loading} error={error} empty={!rows.length}/>
    {!loading&&!error&&<div className="mt-3 overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead><tr className="border-b text-xs text-muted-foreground"><th className="p-2">Time</th><th className="p-2">Action</th><th className="p-2">Actor</th><th className="p-2">Resource</th><th className="p-2">Organization</th></tr></thead><tbody>{rows.map(row=><tr key={String(row.id)} className="cursor-pointer border-b last:border-0 hover:bg-muted/40" onClick={()=>setSelected(row)}><td className="p-2 text-xs">{row.created_at?new Date(String(row.created_at)).toLocaleString():"—"}</td><td className="p-2 font-medium">{asText(row.action)}</td><td className="p-2">#{asText(row.actor_user_id)}</td><td className="p-2">{asText(row.resource_type)} #{asText(row.resource_id)}</td><td className="p-2">{asText(row.organization_id)}</td></tr>)}</tbody></table></div>}
    {selected&&<div className="mt-4 rounded-lg border bg-muted/20 p-3"><div className="flex justify-between gap-2"><h4 className="text-sm font-semibold">Audit event #{asText(selected.id)}</h4><Button size="sm" variant="ghost" onClick={()=>setSelected(null)}>Close</Button></div><pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words text-xs">{JSON.stringify(selected,null,2)}</pre></div>}
  </section>;
}
