import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toggleAllBranches, toggleBranchScope } from "@/lib/branch-scope";
import { toast } from "sonner";

type Branch = { id: string; name: string; code: string; is_active?: boolean };
type Member = { id: number; user_id: number; email: string; full_name: string; role: string; branch_scope: string; is_active: boolean; user_is_active: boolean };
type Invitation = { id: number; email: string; role: string; branch_scope: string; expires_at: string; accepted_at?: string | null; revoked_at?: string | null };
type MemberEdit = { role: string; branch_scope: string };
type OrganizationProfile = { id: number; name: string; slug: string; industry: string; country: string; currency: string; timezone: string };
type OrganizationAuditEntry = { id: number; actor_user_id: number; action: string; resource_type: string; resource_id: string; detail: string; created_at: string };
type OrganizationModuleSettings = {
  enabled_modules: string[];
  entitled_modules: string[];
  available_to_activate: string[];
  not_entitled: string[];
  subscription_status: string;
  plan_code: string | null;
};
export function buildModuleActivationPayload(selectedModules: string[], entitledModules: string[]) {
  const selected = [...new Set(selectedModules.map(module => module.trim().toLowerCase()))].sort();
  const entitled = new Set(entitledModules.map(module => module.trim().toLowerCase()));
  const unsupported = selected.filter(module => !entitled.has(module));
  if (unsupported.length) throw new Error("Modules are not included in this organization's active subscription: " + unsupported.join(", "));
  return { modules: selected };
}
const moduleLabels: Record<string, string> = {
  crm: "CRM & Sales", billing: "Billing & Invoices", finance: "Finance & Accounting",
  hr: "HR & Payroll", inventory: "Inventory", procurement: "Procurement", pos: "Point of Sale",
  school: "School Management", hospital: "Hospital Operations", pharmacy: "Pharmacy",
  laboratory: "Laboratory", sacco: "SACCO Operations", property: "Property Management",
  hotel: "Hotel Operations", restaurant: "Restaurant Operations", industry: "Industry Operations",
  documents: "Documents", developer: "Developer APIs", reports: "Reports & Analytics",
  workflows: "Approval Workflows", website: "Website & Digital Presence",
};
const MEMBER_ROLES = ["org_admin","branch_admin","manager","accountant","staff","viewer","teacher","guardian","school_admin","hr_admin","hr_manager","payroll_manager","payroll_approver","payroll_payment","payroll_accounting","developer"];
const INVITATION_ROLES = ["branch_admin","manager","accountant","staff","viewer","hr_admin","hr_manager","payroll_manager","payroll_approver","payroll_payment","payroll_accounting","sacco_officer","sacco_manager","sacco_kyc_approver","sacco_treasurer","sacco_auditor"];

export const Route = createFileRoute("/app/customer-admin")({
  head: () => pageHead({ title: "Organization administration", description: "Manage organization profile, assigned modules, staff membership, roles, branch access and invitations.", path: "/app/customer-admin", noindex: true }),
  component: OrganizationAdministration,
});

function OrganizationAdministration() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const client = useQueryClient();
  const [edits, setEdits] = useState<Record<number, MemberEdit>>({});
  const [email, setEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("staff");
  const [inviteScope, setInviteScope] = useState("*");
  const [profileDraft, setProfileDraft] = useState({ name: "", industry: "general", country: "KE", currency: "KES", timezone: "Africa/Nairobi" });
  const [selectedModules, setSelectedModules] = useState<string[]>([]);

  const profile = useQuery({
    queryKey: ["organization-admin-profile", organizationId],
    queryFn: () => apiRequest<OrganizationProfile>("/workspace/organization"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const moduleSettings = useQuery({
    queryKey: ["organization-admin-modules", organizationId],
    queryFn: () => apiRequest<OrganizationModuleSettings>("/workspace/modules"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const auditHistory = useQuery({
    queryKey: ["organization-admin-audit", organizationId],
    queryFn: () => apiRequest<OrganizationAuditEntry[]>("/workspace/audit?limit=100"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  useEffect(() => {
    if (profile.data) setProfileDraft({
      name: profile.data.name, industry: profile.data.industry,
      country: profile.data.country, currency: profile.data.currency, timezone: profile.data.timezone,
    });
  }, [profile.data]);
  useEffect(() => {
    if (moduleSettings.data) setSelectedModules(moduleSettings.data.enabled_modules);
  }, [moduleSettings.data]);

  const branches = useQuery({ queryKey: ["organization-admin-branches", organizationId], queryFn: () => apiRequest<Branch[]>("/branches"), enabled: !!token && !!organizationId, retry: false });
  const members = useQuery({ queryKey: ["organization-admin-members", organizationId], queryFn: () => apiRequest<Member[]>("/members"), enabled: !!token && !!organizationId, retry: false });
  const invitations = useQuery({ queryKey: ["organization-admin-invitations", organizationId], queryFn: () => apiRequest<Invitation[]>("/invitations"), enabled: !!token && !!organizationId, retry: false });
  const saveProfile = useMutation({
    mutationFn: () => apiRequest<OrganizationProfile>("/workspace/organization", { method: "PUT", body: profileDraft }),
    onSuccess: async () => {
      toast.success("Organization profile updated");
      await client.invalidateQueries({ queryKey: ["organization-admin-profile", organizationId] });
    },
    onError: error => toast.error(describeApiError(error)),
  });
  const saveModules = useMutation({
    mutationFn: () => apiRequest<{ enabled_modules: string[] }>("/workspace/modules", {
      method: "PUT", body: buildModuleActivationPayload(selectedModules, moduleSettings.data?.entitled_modules ?? []),
    }),
    onSuccess: async () => {
      toast.success("Assigned modules updated");
      await client.invalidateQueries({ queryKey: ["organization-admin-modules", organizationId] });
      await client.invalidateQueries({ queryKey: ["workspace-access", organizationId] });
    },
    onError: error => toast.error(describeApiError(error)),
  });

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["organization-admin-members", organizationId] }),
      client.invalidateQueries({ queryKey: ["organization-admin-invitations", organizationId] }),
    ]);
  };

  const updateMember = useMutation({
    mutationFn: (value: { id: number; role: string; branch_scope: string; is_active: boolean }) =>
      apiRequest<Member>(`/members/${value.id}`, { method: "PATCH", body: { role: value.role, branch_scope: value.branch_scope, is_active: value.is_active } }),
    onSuccess: async () => { toast.success("Staff access updated"); await refresh(); },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const invite = useMutation({
    mutationFn: () => apiRequest<Invitation>("/invitations", { method: "POST", body: { email: email.trim().toLowerCase(), role: inviteRole, branch_scope: inviteScope } }),
    onSuccess: async () => { setEmail(""); toast.success("Invitation email queued"); await refresh(); },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const revoke = useMutation({
    mutationFn: (id: number) => apiRequest<void>(`/invitations/${id}`, { method: "DELETE" }),
    onSuccess: async () => { toast.success("Invitation revoked"); await refresh(); },
    onError: (error) => toast.error(describeApiError(error)),
  });

  function setMemberBranch(m: Member, branchId: string, checked: boolean) {
    const current = edits[m.id] ?? { role: m.role, branch_scope: m.branch_scope };
    if (current.branch_scope === "*") return;
    const nextScope = toggleBranchScope(current.branch_scope, branchId, checked);
    if (nextScope !== current.branch_scope) setEdits(value => ({ ...value, [m.id]: { ...current, branch_scope: nextScope } }));
  }
  function setMemberAllBranches(m: Member, checked: boolean) {
    const current = edits[m.id] ?? { role: m.role, branch_scope: m.branch_scope };
    const activeIds = (branches.data ?? []).filter(b => b.is_active !== false).map(b => b.id);
    setEdits(value => ({ ...value, [m.id]: { ...current, branch_scope: toggleAllBranches(checked, activeIds) } }));
  }
  function setInviteBranch(branchId: string, checked: boolean) {
    if (inviteScope === "*") return;
    setInviteScope(current => toggleBranchScope(current, branchId, checked));
  }

  const activeBranches = (branches.data ?? []).filter(branch => branch.is_active !== false);
  return <SiteLayout><div className="mx-auto max-w-6xl px-4 py-8">
    <PageHero eyebrow="Organization controls" title="Staff, roles & branch access" intro="Manage who can access this organization. Branch assignments and role changes are enforced again by the OneCore API." />
    {!organizationId && <div role="alert" className="mt-6 rounded-lg border p-4 text-sm">Select an organization before managing staff access.</div>}
    {(members.isError || branches.isError || invitations.isError) && <div role="alert" className="mt-4 rounded-lg border border-destructive/40 p-3 text-sm text-destructive">{describeApiError(members.error ?? branches.error ?? invitations.error)}</div>}


    <Section title="Organization profile" intro="Maintain the organization's official identity and regional settings. The workspace slug remains immutable.">
      {profile.isPending ? <p className="text-sm text-muted-foreground">Loading organization profile…</p> : profile.isError ? <div role="alert" className="text-sm text-destructive">{describeApiError(profile.error)}</div> :
      <form className="grid gap-3 rounded-lg border p-4 md:grid-cols-2" onSubmit={event => { event.preventDefault(); saveProfile.mutate(); }}>
        <label className="text-sm font-medium">Organization name<input required minLength={2} value={profileDraft.name} onChange={event => setProfileDraft(value => ({ ...value, name: event.target.value }))} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="text-sm font-medium">Industry<input required minLength={2} value={profileDraft.industry} onChange={event => setProfileDraft(value => ({ ...value, industry: event.target.value }))} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="text-sm font-medium">Country code<input required pattern="[A-Z]{2}" maxLength={2} value={profileDraft.country} onChange={event => setProfileDraft(value => ({ ...value, country: event.target.value.toUpperCase() }))} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="text-sm font-medium">Base currency<input required pattern="[A-Z]{3}" maxLength={3} value={profileDraft.currency} onChange={event => setProfileDraft(value => ({ ...value, currency: event.target.value.toUpperCase() }))} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="text-sm font-medium md:col-span-2">IANA timezone<input required value={profileDraft.timezone} onChange={event => setProfileDraft(value => ({ ...value, timezone: event.target.value }))} className="mt-1 h-10 w-full rounded-md border bg-background px-3" placeholder="Africa/Nairobi"/></label>
        <p className="text-xs text-muted-foreground md:col-span-2">Workspace slug: {profile.data?.slug ?? "—"} · Profile changes are persisted and audited by the API.</p>
        <div className="md:col-span-2"><Button type="submit" disabled={saveProfile.isPending}>{saveProfile.isPending ? "Saving…" : "Save organization profile"}</Button></div>
      </form>}
    </Section>

    <Section title="Assigned modules" intro="Enable only modules included in the organization's active subscription. There is no fixed module-count limit; the API validates every entitlement.">
      {moduleSettings.isPending ? <p className="text-sm text-muted-foreground">Loading module entitlements…</p> : moduleSettings.isError ? <div role="alert" className="text-sm text-destructive">{describeApiError(moduleSettings.error)}</div> :
      <div className="space-y-4 rounded-lg border p-4">
        <div className="flex flex-wrap gap-2 text-xs text-muted-foreground"><span>Plan: {moduleSettings.data.plan_code ?? "No active plan"}</span><span>·</span><span>Subscription: {moduleSettings.data.subscription_status}</span><span>·</span><span>{selectedModules.length} enabled</span></div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {moduleSettings.data.entitled_modules.map(module => <label key={module} className="flex items-center gap-2 rounded-md border p-3 text-sm">
            <input type="checkbox" checked={selectedModules.includes(module)} onChange={event => setSelectedModules(current => event.target.checked ? [...new Set([...current, module])].sort() : current.filter(value => value !== module))}/>
            <span>{moduleLabels[module] ?? module.split(/[-_]/).map(part => part.charAt(0).toUpperCase() + part.slice(1)).join(" ")}</span>
          </label>)}
        </div>
        {moduleSettings.data.not_entitled.length > 0 && <p className="text-xs text-muted-foreground">Not included in the current subscription: {moduleSettings.data.not_entitled.join(", ")}. Contact the platform administrator to change the subscription.</p>}
        <Button disabled={saveModules.isPending || selectedModules.some(module => !moduleSettings.data.entitled_modules.includes(module))} onClick={() => saveModules.mutate()}>{saveModules.isPending ? "Saving…" : "Save assigned modules"}</Button>
      </div>}
    </Section>


    <Section title="Organization audit history" intro="Read-only history of administrative and operational events recorded for this organization. The API scopes every result to the active tenant.">
      {auditHistory.isPending ? <p className="text-sm text-muted-foreground">Loading audit history…</p> : auditHistory.isError ? <div role="alert" className="text-sm text-destructive">{describeApiError(auditHistory.error)}</div> :
      !auditHistory.data?.length ? <EmptyNotice title="No audit events yet" body="Organization changes and activity will appear here when recorded by the API." /> :
      <div className="space-y-2">{auditHistory.data.map(event => <article key={event.id} className="rounded-lg border p-3">
        <div className="flex flex-wrap items-start justify-between gap-2"><p className="text-sm font-semibold">{event.action.replaceAll("_", " ")}</p><time className="text-xs text-muted-foreground">{new Date(event.created_at).toLocaleString()}</time></div>
        <p className="mt-1 text-xs text-muted-foreground">{event.resource_type} · {event.resource_id} · Actor user {event.actor_user_id}</p>
        {event.detail && <p className="mt-2 whitespace-pre-wrap break-words text-sm">{event.detail}</p>}
      </article>)}</div>}
    </Section>

    <Section title="Staff and access" intro="Edit each member's role, assign one or more active branches, or deactivate membership. The API protects tenant boundaries and prevents removal of the last organization administrator.">
      {members.isPending ? <p className="text-sm text-muted-foreground">Loading organization members…</p> : !members.data?.length ? <EmptyNotice title="No members found" body="Invite staff to grant them access to this organization." /> :
      <div className="space-y-4">{members.data.map(member => {
        const edit = edits[member.id] ?? { role: member.role, branch_scope: member.branch_scope };
        const active = member.is_active && member.user_is_active;
        return <article key={member.id} className="rounded-lg border p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><p className="font-semibold">{member.full_name || member.email}</p><p className="text-xs text-muted-foreground">{member.email} · {active ? "Active" : "Inactive"}</p></div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" disabled={updateMember.isPending} onClick={() => updateMember.mutate({ id: member.id, role: edit.role, branch_scope: edit.branch_scope, is_active: member.is_active })}>Save access</Button>
              <Button size="sm" variant="outline" disabled={updateMember.isPending} onClick={() => updateMember.mutate({ id: member.id, role: edit.role, branch_scope: edit.branch_scope, is_active: !member.is_active })}>{member.is_active ? "Deactivate" : "Reactivate"}</Button>
            </div>
          </div>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <label className="block text-sm font-medium">Organization role
              <select aria-label={`Role for ${member.email}`} value={edit.role} onChange={e => setEdits(value => ({ ...value, [member.id]: { ...edit, role: e.target.value } }))} className="mt-1 h-10 w-full rounded-md border bg-background px-3">
                {[...new Set([...MEMBER_ROLES, member.role])].map(role => <option key={role} value={role}>{role.replaceAll("_", " ")}</option>)}
              </select>
            </label>
            <fieldset className="space-y-2"><legend className="text-sm font-medium">Branch access</legend>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.branch_scope === "*"} onChange={e => setMemberAllBranches(member, e.target.checked)} /> All active branches</label>
              <div className="grid gap-1 sm:grid-cols-2">{activeBranches.map(branch => <label key={branch.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.branch_scope === "*" || edit.branch_scope.split(",").includes(branch.id)} disabled={edit.branch_scope === "*"} onChange={e => setMemberBranch(member, branch.id, e.target.checked)} /> {branch.name}</label>)}
                {edit.branch_scope !== "*" && edit.branch_scope.split(",").filter(id => id && !activeBranches.some(branch => branch.id === id)).map(id => <label key={id} className="flex items-center gap-2 text-xs text-destructive"><input type="checkbox" checked onChange={() => setMemberBranch(member, id, false)} /> {id} (inactive branch — remove)</label>)}
              </div>
              {activeBranches.length === 0 && <p className="text-xs text-muted-foreground">No active branches are configured; organization-wide scope is retained.</p>}
            </fieldset>
          </div>
        </article>;
      })}</div>}
    </Section>

    <Section title="Invite staff" intro="Invitations are sent to the exact email address entered. Invitees must sign in with that address to accept.">
      <form className="grid gap-3 rounded-lg border p-4 md:grid-cols-2" onSubmit={e => { e.preventDefault(); invite.mutate(); }}>
        <label className="text-sm font-medium">Staff email<input required type="email" value={email} onChange={e => setEmail(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" placeholder="staff@example.com" /></label>
        <label className="text-sm font-medium">Invitation role<select value={inviteRole} onChange={e => setInviteRole(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{INVITATION_ROLES.map(role => <option key={role} value={role}>{role.replaceAll("_", " ")}</option>)}</select></label>
        <fieldset className="space-y-2 md:col-span-2"><legend className="text-sm font-medium">Initial branch access</legend>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={inviteScope === "*"} onChange={e => setInviteScope(toggleAllBranches(e.target.checked, activeBranches.map(branch => branch.id)))} /> All active branches</label>
          <div className="grid gap-1 sm:grid-cols-2">{activeBranches.map(branch => <label key={branch.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={inviteScope === "*" || inviteScope.split(",").includes(branch.id)} disabled={inviteScope === "*"} onChange={e => setInviteBranch(branch.id, e.target.checked)} /> {branch.name}</label>)}</div>
        </fieldset>
        <div className="md:col-span-2"><Button type="submit" disabled={invite.isPending || !organizationId}>{invite.isPending ? "Sending invitation…" : "Send invitation"}</Button></div>
      </form>
      <div className="mt-4 space-y-2">{invitations.data?.map(item => <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"><div><p className="text-sm font-medium">{item.email}</p><p className="text-xs text-muted-foreground">{item.role.replaceAll("_", " ")} · {item.accepted_at ? "Accepted" : item.revoked_at ? "Revoked" : `Expires ${new Date(item.expires_at).toLocaleDateString()}`}</p></div>{!item.accepted_at && !item.revoked_at && <Button size="sm" variant="outline" disabled={revoke.isPending} onClick={() => revoke.mutate(item.id)}>Revoke</Button>}</div>)}</div>
    </Section>
    <p className="mt-4 text-xs text-muted-foreground">Role and branch changes are audited by the API. Hiding a module or changing a menu does not grant or revoke server-side permissions.</p>
  </div></SiteLayout>;
}
