import { useCallback, useEffect, useMemo, useState } from "react";
import { Mail, RefreshCw, ShieldCheck, UserPlus, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import { toast } from "sonner";

type PlatformRole = {
  code: string;
  name: string;
  scope: string;
  assignable: boolean;
  permissions: string[];
};
function responsibilityLabel(permission: string) {
  return permission.split(".").map(part => part.replaceAll("_", " ").replace(/\b\w/g, letter => letter.toUpperCase())).join(" · ");
}

type PendingInvitation = {
  user_id: number;
  email: string;
  full_name: string;
  platform_role: string;
  expires_at: string;
  expired: boolean;
};

export function StaffInvitationsPanel() {
  const [roles, setRoles] = useState<PlatformRole[]>([]);
  const [pending, setPending] = useState<PendingInvitation[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState("");
  const [responsibilities, setResponsibilities] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const rolePermissions = useMemo(() => roles.find(item => item.code === role)?.permissions ?? [], [roles, role]);
  const allResponsibilities = useMemo(
    () => [...new Set(roles.flatMap(item => item.permissions))].sort(),
    [roles],
  );

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [roleRows, invitations] = await Promise.all([
        apiRequest<PlatformRole[]>("/admin/platform/roles"),
        apiRequest<PendingInvitation[]>("/admin/platform/staff-invitations"),
      ]);
      const assignable = roleRows.filter(item => item.assignable && item.code !== "root_superadmin");
      setRoles(assignable);
      setPending(invitations);
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);
  function changeRole(next: string) {
    setRole(next);
    setResponsibilities(roles.find(item => item.code === next)?.permissions ?? []);
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reason.trim().length < 3) {
      toast.error("Enter why this staff access is being granted.");
      return;
    }
    setSaving(true);
    try {
      await apiRequest("/admin/platform/staff-invitations", {
        method: "POST",
        body: {
          email: email.trim().toLowerCase(),
          full_name: fullName.trim(),
          platform_role: role,
          responsibilities,
          reason: reason.trim(),
        },
      });
      toast.success("Staff invitation email queued. The account stays inactive until email verification and password setup.");
      setEmail("");
      setFullName("");
      setReason("");
      await refresh();
    } catch (cause) {
      toast.error(describeApiError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function resend(item: PendingInvitation) {
    try {
      await apiRequest("/admin/platform/staff-invitations/" + item.user_id + "/resend", { method: "POST" });
      toast.success("A fresh seven-day staff invitation has been queued");
      await refresh();
    } catch (cause) {
      toast.error(describeApiError(cause));
    }
  }

  async function revoke(item: PendingInvitation) {
    if (!window.confirm("Revoke the pending invitation for " + item.email + "?")) return;
    try {
      await apiRequest("/admin/platform/staff-invitations/" + item.user_id, { method: "DELETE" });
      toast.success("Staff invitation revoked");
      await refresh();
    } catch (cause) {
      toast.error(describeApiError(cause));
    }
  }

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(300px,.8fr)]">
      <section className="rounded-xl border bg-card p-5">
        <div className="flex items-center gap-2">
          <UserPlus className="size-5 text-primary" />
          <div>
            <h3 className="font-semibold">Invite OneCore platform staff</h3>
            <p className="text-sm text-muted-foreground">Choose a platform role, then tailor its responsibilities. Root Superadmin access cannot be granted here.</p>
          </div>
        </div>
        <form className="mt-5 space-y-4" onSubmit={submit}>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm font-medium">Staff full name
              <input required minLength={2} maxLength={180} value={fullName} onChange={event => setFullName(event.target.value)} className="mt-1 h-11 w-full rounded-md border bg-background px-3" />
            </label>
            <label className="block text-sm font-medium">Staff email
              <input required type="email" value={email} onChange={event => setEmail(event.target.value)} placeholder="name@onecore.co.ke" className="mt-1 h-11 w-full rounded-md border bg-background px-3" />
            </label>
          </div>
          <label className="block text-sm font-medium">Platform role
            <select required value={role} onChange={event => changeRole(event.target.value)} className="mt-1 h-11 w-full rounded-md border bg-background px-3">
              <option value="" disabled>Select a staff role…</option>
              {roles.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
            </select>
          </label>
          {roles.find(item => item.code === role)?.scope ? <p className="text-xs text-muted-foreground">{roles.find(item => item.code === role)?.scope}</p> : null}
          <div className="rounded-lg border p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-semibold">Responsibilities & permissions</p>
              <button type="button" className="text-xs font-semibold text-primary underline" onClick={() => setResponsibilities(rolePermissions)}>Restore role defaults</button>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">These permissions define exactly which platform tasks this staff account can perform.</p>
            {!role ? <p className="mt-3 text-sm text-muted-foreground">Select a role first to load its default responsibilities.</p> : <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {allResponsibilities.map(permission => (
                <label key={permission} className="flex min-h-11 items-center gap-2 rounded-md border px-3 py-2 text-xs">
                  <input type="checkbox" checked={responsibilities.includes(permission)} onChange={event => setResponsibilities(current => event.target.checked ? [...new Set([...current, permission])] : current.filter(item => item !== permission))} />
                  <span>{responsibilityLabel(permission)}</span>
                </label>
              ))}
            </div>}
            <p className="mt-2 text-xs text-muted-foreground">{responsibilities.length} responsibilities selected. Changes from role defaults are saved as individual audited permission overrides.</p>
          </div>
          <label className="block text-sm font-medium">Reason for granting access
            <textarea required minLength={3} maxLength={500} value={reason} onChange={event => setReason(event.target.value)} rows={2} className="mt-1 w-full rounded-md border bg-background p-3" placeholder="For example: appointed to manage customer support." />
          </label>
          <Button type="submit" disabled={saving || loading || !role || !responsibilities.length}>
            <Mail className="mr-2 size-4" />{saving ? "Sending invitation…" : "Send staff invitation"}
          </Button>
        </form>
      </section>
      <section className="rounded-xl border bg-card p-5">
        <div className="flex items-center justify-between gap-2">
          <div><h3 className="font-semibold">Pending staff invitations</h3><p className="text-sm text-muted-foreground">Unverified accounts expire after seven days.</p></div>
          <Button type="button" size="sm" variant="outline" onClick={() => void refresh()} disabled={loading}><RefreshCw className="mr-1 size-4" />Refresh</Button>
        </div>
        {loading ? <p className="mt-4 text-sm text-muted-foreground">Loading invitations…</p> : error ? <p role="alert" className="mt-4 text-sm text-destructive">{error}</p> : pending.length === 0 ? <p className="mt-4 rounded-lg border border-dashed p-5 text-sm text-muted-foreground">No pending platform staff invitations.</p> : (
          <div className="mt-4 space-y-3">
            {pending.map(item => <article key={item.user_id} className="rounded-lg border p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0"><p className="font-semibold">{item.full_name}</p><p className="break-all text-sm text-muted-foreground">{item.email}</p><p className="mt-1 text-xs capitalize text-muted-foreground">{item.platform_role.replaceAll("_", " ")}</p><p className="mt-1 text-xs text-muted-foreground">{item.expired ? "Expired" : "Expires"} {new Date(item.expires_at).toLocaleString()}</p></div>
                <div className="flex flex-wrap gap-2"><Button type="button" size="sm" variant="outline" onClick={() => void resend(item)}><RefreshCw className="mr-1 size-4" />Resend</Button><Button type="button" size="sm" variant="outline" onClick={() => void revoke(item)}><XCircle className="mr-1 size-4" />Revoke</Button></div>
              </div>
            </article>)}
          </div>
        )}
        <div className="mt-5 rounded-lg bg-muted/40 p-3 text-xs text-muted-foreground"><ShieldCheck className="mr-1 inline size-4" /> Staff can sign in only after verifying their invitation and setting a password. They use the dedicated Staff Portal at <strong>/staffs/login</strong>; platform permissions are checked by the API.</div>
      </section>
    </div>
  );
}
