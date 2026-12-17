import { useEffect, useMemo, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw, Save, ShieldCheck, UserRound, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";

type RoleMatrix = { role: string; permissions: Record<string, boolean> };
type Member = { id: number; email: string; full_name: string; role: string; is_active: boolean };
type Override = {
  permission_key: string;
  allowed: boolean;
  reason: string;
  updated_at: string | null;
};
const actions = ["read", "create", "update", "delete", "manage"] as const;
const moduleKeys = [
  "crm",
  "billing",
  "finance",
  "hr",
  "inventory",
  "procurement",
  "pos",
  "school",
  "hospital",
  "pharmacy",
  "laboratory",
  "sacco",
  "property",
  "hotel",
  "restaurant",
  "customer-admin",
  "industry",
  "documents",
  "developer",
  "reports",
  "workflows",
  "ai",
];

export const Route = createFileRoute("/app/permissions")({
  head: () =>
    pageHead({
      title: "Workspace permissions",
      description: "Manage organization roles and individual access overrides.",
      path: "/app/permissions",
      noindex: true,
    }),
  component: PermissionsWorkspace,
});

function PermissionsWorkspace() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const client = useQueryClient();
  const [selectedRole, setSelectedRole] = useState("staff");
  const [matrix, setMatrix] = useState<Record<string, boolean>>({});
  const [selectedMember, setSelectedMember] = useState("");
  const [permissionKey, setPermissionKey] = useState("finance.read");
  const [overrideAllowed, setOverrideAllowed] = useState("deny");
  const [reason, setReason] = useState("");

  const roles = useQuery({
    queryKey: ["workspace-role-permissions", organizationId],
    queryFn: () => apiRequest<RoleMatrix[]>("/workspace/permissions/roles"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const members = useQuery({
    queryKey: ["organization-members", organizationId],
    queryFn: () => apiRequest<Member[]>("/members"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const overrides = useQuery({
    queryKey: ["membership-permission-overrides", organizationId, selectedMember],
    queryFn: () =>
      apiRequest<Override[]>(`/workspace/permissions/memberships/${selectedMember}/overrides`),
    enabled: !!token && !!organizationId && !!selectedMember,
    retry: false,
  });

  const permissionKeys = useMemo(
    () => moduleKeys.flatMap((module) => actions.map((action) => `${module}.${action}`)),
    [],
  );

  useEffect(() => {
    if (roles.data?.length) {
      const selected = roles.data.find((item) => item.role === selectedRole) ?? roles.data[0];
      if (!roles.data.some((item) => item.role === selectedRole)) setSelectedRole(selected.role);
      setMatrix(selected.permissions);
    }
  }, [roles.data, selectedRole]);

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["workspace-role-permissions", organizationId] }),
      client.invalidateQueries({ queryKey: ["organization-members", organizationId] }),
      client.invalidateQueries({ queryKey: ["membership-permission-overrides", organizationId] }),
      client.invalidateQueries({ queryKey: ["workspace-access", organizationId] }),
    ]);
  };

  const saveRole = useMutation({
    mutationFn: () =>
      apiRequest<RoleMatrix>(`/workspace/permissions/roles/${selectedRole}`, {
        method: "PUT",
        body: {
          permissions: Object.entries(matrix).map(([permission_key, allowed]) => ({
            permission_key,
            allowed,
          })),
        },
      }),
    onSuccess: async () => {
      toast.success("Role permissions saved");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  const saveOverride = useMutation({
    mutationFn: () =>
      apiRequest<{ membership_id: number; permission_key: string; allowed: boolean }>(
        `/workspace/permissions/memberships/${selectedMember}/overrides/${encodeURIComponent(permissionKey)}`,
        { method: "PUT", body: { allowed: overrideAllowed === "allow", reason: reason.trim() } },
      ),
    onSuccess: async () => {
      toast.success("Member override saved");
      setReason("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  const removeOverride = useMutation({
    mutationFn: (key: string) =>
      apiRequest<{ removed: boolean }>(
        `/workspace/permissions/memberships/${selectedMember}/overrides/${encodeURIComponent(key)}`,
        { method: "DELETE" },
      ),
    onSuccess: async () => {
      toast.success("Override removed; role defaults now apply");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  const submitOverride = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedMember || reason.trim().length < 3) return;
    saveOverride.mutate();
  };

  if (!token)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Sign in required"
            body="Permission administration is available only to organization administrators."
            action={
              <Link to="/login" className="text-primary underline">
                Sign in
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Organization governance"
        title="Role permissions & member overrides"
        intro="Configure the actions each organization role can perform, then apply audited exceptions for individual members. Explicit member denies take precedence over role grants."
      >
        <Link
          to="/app"
          className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"
        >
          <ArrowLeft className="size-4" /> Back to workspace
        </Link>
      </PageHero>
      <Section>
        <div className="grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
          <WorkspaceSidebar />
          <div>
            {!organizationId ? (
              <EmptyNotice
                title="Select an organization"
                body="Choose an organization in your workspace before managing its permissions."
                action={
                  <Link to="/app" className="text-primary underline">
                    Open workspace
                  </Link>
                }
              />
            ) : (
              <div className="space-y-6">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm text-muted-foreground">
                    Changes apply to the selected organization only and are recorded in its audit
                    log.
                  </p>
                  <Button
                    variant="outline"
                    onClick={() => void refresh()}
                    disabled={roles.isFetching || members.isFetching}
                  >
                    <RefreshCw className="mr-2 size-4" /> Refresh
                  </Button>
                </div>
                {(roles.isError || members.isError) && (
                  <p
                    role="alert"
                    className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive"
                  >
                    {describeApiError(roles.error ?? members.error)}
                  </p>
                )}
                {roles.isPending ? (
                  <p className="rounded-lg border p-5 text-sm text-muted-foreground">
                    Loading organization permission policy…
                  </p>
                ) : (
                  <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)]">
                    <div className="rounded-xl border bg-card p-5">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <h2 className="flex items-center gap-2 font-semibold">
                            <ShieldCheck className="size-5 text-primary" /> Role permission matrix
                          </h2>
                          <p className="mt-1 text-xs text-muted-foreground">
                            Select a role and grant only the module actions it needs.
                          </p>
                        </div>
                        <select
                          aria-label="Organization role"
                          className="h-10 rounded-md border bg-background px-3 text-sm"
                          value={selectedRole}
                          onChange={(event) => setSelectedRole(event.target.value)}
                        >
                          {roles.data
                            ?.filter((item) => item.role !== "org_admin")
                            .map((item) => (
                              <option key={item.role} value={item.role}>
                                {item.role.replaceAll("_", " ")}
                              </option>
                            ))}
                        </select>
                      </div>
                      <div className="mt-4 overflow-x-auto">
                        <table className="w-full min-w-[620px] text-sm">
                          <thead>
                            <tr className="border-b text-left text-xs text-muted-foreground">
                              <th className="py-3 pr-3">Module</th>
                              {actions.map((action) => (
                                <th key={action} className="px-2 py-3 text-center capitalize">
                                  {action}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {moduleKeys.map((module) => (
                              <tr key={module} className="border-b last:border-0">
                                <th className="py-3 pr-3 text-left font-medium capitalize">
                                  {module.replaceAll("_", " ")}
                                </th>
                                {actions.map((action) => {
                                  const key = `${module}.${action}`;
                                  return (
                                    <td key={key} className="px-2 py-3 text-center">
                                      <input
                                        aria-label={key}
                                        type="checkbox"
                                        checked={matrix[key] === true}
                                        onChange={(event) =>
                                          setMatrix((current) => ({
                                            ...current,
                                            [key]: event.target.checked,
                                          }))
                                        }
                                        className="size-4 accent-primary"
                                      />
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <div className="mt-4 flex justify-end">
                        <Button
                          onClick={() => saveRole.mutate()}
                          disabled={saveRole.isPending || selectedRole === "org_admin"}
                        >
                          <Save className="mr-2 size-4" />
                          {saveRole.isPending ? "Saving…" : "Save role permissions"}
                        </Button>
                      </div>
                      <p className="mt-3 text-xs text-muted-foreground">
                        The organization administrator role is protected. Module access is always
                        intersected with the active subscription.
                      </p>
                    </div>

                    <div className="space-y-5">
                      <div className="rounded-xl border bg-card p-5">
                        <h2 className="flex items-center gap-2 font-semibold">
                          <UserRound className="size-5 text-primary" /> Individual member override
                        </h2>
                        <p className="mt-1 text-xs text-muted-foreground">
                          An explicit allow or deny overrides that member’s role setting.
                        </p>
                        <label className="mt-4 block text-sm font-medium">
                          Organization member
                          <select
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={selectedMember}
                            onChange={(event) => setSelectedMember(event.target.value)}
                          >
                            <option value="">Choose a member</option>
                            {members.data
                              ?.filter((item) => item.is_active && item.role !== "org_admin")
                              .map((item) => (
                                <option key={item.id} value={item.id}>
                                  {item.full_name || item.email} — {item.role}
                                </option>
                              ))}
                          </select>
                        </label>
                        <form onSubmit={submitOverride} className="mt-4 space-y-3">
                          <label className="block text-sm font-medium">
                            Permission
                            <select
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                              value={permissionKey}
                              onChange={(event) => setPermissionKey(event.target.value)}
                            >
                              {permissionKeys.map((key) => (
                                <option key={key} value={key}>
                                  {key}
                                </option>
                              ))}
                            </select>
                          </label>
                          <label className="block text-sm font-medium">
                            Override
                            <select
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                              value={overrideAllowed}
                              onChange={(event) => setOverrideAllowed(event.target.value)}
                            >
                              <option value="deny">Deny</option>
                              <option value="allow">Allow</option>
                            </select>
                          </label>
                          <label className="block text-sm font-medium">
                            Reason
                            <textarea
                              className="mt-1 min-h-20 w-full rounded-md border bg-background p-3"
                              value={reason}
                              onChange={(event) => setReason(event.target.value)}
                              minLength={3}
                              maxLength={500}
                              required
                              placeholder="Explain why this exception is needed"
                            />
                          </label>
                          <Button
                            type="submit"
                            disabled={
                              !selectedMember || reason.trim().length < 3 || saveOverride.isPending
                            }
                          >
                            <Save className="mr-2 size-4" /> Save member override
                          </Button>
                        </form>
                      </div>
                      <div className="rounded-xl border bg-card p-5">
                        <h3 className="font-semibold">Current member overrides</h3>
                        {!selectedMember ? (
                          <p className="mt-3 text-sm text-muted-foreground">
                            Choose a member to view their explicit overrides.
                          </p>
                        ) : overrides.isPending ? (
                          <p className="mt-3 text-sm text-muted-foreground">Loading overrides…</p>
                        ) : overrides.isError ? (
                          <p role="alert" className="mt-3 text-sm text-destructive">
                            {describeApiError(overrides.error)}
                          </p>
                        ) : overrides.data.length === 0 ? (
                          <p className="mt-3 text-sm text-muted-foreground">
                            No overrides. This member inherits their role permissions.
                          </p>
                        ) : (
                          <ul className="mt-3 space-y-2">
                            {overrides.data.map((item) => (
                              <li
                                key={item.permission_key}
                                className="flex items-start justify-between gap-2 rounded-lg border p-3"
                              >
                                <div className="min-w-0">
                                  <p className="text-sm font-medium">
                                    {item.permission_key} · {item.allowed ? "Allowed" : "Denied"}
                                  </p>
                                  <p className="mt-1 text-xs text-muted-foreground">
                                    {item.reason}
                                  </p>
                                </div>
                                <Button
                                  size="icon"
                                  variant="ghost"
                                  aria-label={"Remove override " + item.permission_key}
                                  onClick={() => removeOverride.mutate(item.permission_key)}
                                  disabled={removeOverride.isPending}
                                >
                                  <Trash2 className="size-4" />
                                </Button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
