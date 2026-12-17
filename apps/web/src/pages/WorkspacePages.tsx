import { useEffect } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Building2, LayoutDashboard, ShieldCheck } from "lucide-react";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, Section } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { OrganizationCommunicationPanel } from "@/components/integrations/CommunicationSettingsPanels";
import { OrganizationIntegrationsPanel } from "@/components/integrations/IntegrationRegistryPanels";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import {
  api,
  apiRequest,
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
  isApiConfigured,
  setActiveOrganizationId,
} from "@/lib/api";

function usePrivateHead(title: string) {
  useEffect(() => {
    document.title = `${title} — OneCore`;
  }, [title]);
}

function RequireSession({ children }: { children: React.ReactNode }) {
  const configured = isApiConfigured();
  const token = getAccessToken();

  if (!configured) {
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Workspace API is not connected"
            body="Configure VITE_ONECORE_API_URL to connect this workspace to the OneCore backend."
          />
        </Section>
      </SiteLayout>
    );
  }
  if (!token) {
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Sign in required"
            body="Sign in with your OneCore account to access your organization workspace."
            action={
              <Button asChild>
                <Link to="/login">Customer sign in</Link>
              </Button>
            }
          />
        </Section>
      </SiteLayout>
    );
  }
  return <>{children}</>;
}

export function WorkspaceDashboardPage() {
  usePrivateHead("Workspace Dashboard");
  const token = getAccessToken();
  const orgId = getActiveOrganizationId();

  const user = useQuery({
    queryKey: ["current-user"],
    queryFn: api.me,
    enabled: !!token && isApiConfigured(),
    retry: false,
  });
  const orgs = useQuery({
    queryKey: ["organizations"],
    queryFn: api.organizations,
    enabled: !!token && user.isSuccess,
    retry: false,
  });
  const access = useQuery({
    queryKey: ["workspace-access", orgId],
    queryFn: api.workspaceAccess,
    enabled: !!token && user.isSuccess && !!orgId,
    retry: false,
  });

  return (
    <RequireSession>
      <SiteLayout>
        <Section
          eyebrow="Unified Customer Workspace"
          title={user.data ? `Welcome, ${user.data.full_name}` : "Workspace"}
          intro="Modules shown here are computed from your organization's active subscription, module activations, role and branch permissions."
        >
          {orgs.isSuccess && orgs.data.length > 0 && (
            <div className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border bg-card p-4">
              <Building2 className="size-4 text-primary" />
              <span className="text-sm font-medium">Organization:</span>
              <select
                aria-label="Active organization"
                className="h-9 rounded-md border bg-background px-3 text-sm"
                value={orgId ?? String(orgs.data[0].id)}
                onChange={(e) => {
                  setActiveOrganizationId(e.target.value);
                  window.location.reload();
                }}
              >
                {orgs.data.map((org) => (
                  <option key={org.id} value={String(org.id)}>
                    {org.name} ({org.role})
                  </option>
                ))}
              </select>
            </div>
          )}

          {access.isPending ? (
            <p className="text-sm text-muted-foreground">Loading entitled modules…</p>
          ) : access.isError ? (
            <EmptyNotice
              title="Could not load workspace access"
              body={describeApiError(access.error)}
            />
          ) : access.data ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {access.data.modules.map((mod) => (
                <a
                  key={mod}
                  href={`/app/${mod}`}
                  className="flex items-center justify-between rounded-xl border bg-card p-5 shadow-elevated transition-colors hover:bg-muted/40"
                >
                  <div>
                    <p className="font-semibold capitalize">{mod.replaceAll("-", " ")}</p>
                    <p className="mt-1 text-xs text-muted-foreground">Open module workspace</p>
                  </div>
                  <LayoutDashboard className="size-4 text-primary" />
                </a>
              ))}
            </div>
          ) : null}
        </Section>
      </SiteLayout>
    </RequireSession>
  );
}

export function WorkspaceSupportPage() {
  usePrivateHead("Workspace Support");
  return (
    <RequireSession>
      <SiteLayout>
        <Section
          eyebrow="Workspace Support"
          title="Organization support & knowledge base"
          intro="Search organization guides or open a support ticket linked to your tenant context."
        >
          <KnowledgeBasePanel audience="organization" />
        </Section>
      </SiteLayout>
    </RequireSession>
  );
}

export function WorkspaceModulePage() {
  const { module } = useParams({ from: "/app/$module" });
  usePrivateHead(`Workspace · ${module}`);

  return (
    <RequireSession>
      <SiteLayout>
        <Section
          eyebrow="Workspace Module"
          title={module.replaceAll("-", " ").toUpperCase()}
          intro="Tenant-scoped operational surface backed by OneCore API permissions and branch RLS."
        >
          {module === "customer-admin" ? (
            <div className="space-y-6">
              <OrganizationIntegrationsPanel />
              <OrganizationCommunicationPanel />
            </div>
          ) : (
            <div className="rounded-xl border bg-card p-6">
              <p className="text-sm text-muted-foreground">
                Active module route: <span className="font-mono">/app/{module}</span>. All actions
                are authorized by the backend API for your active organization and branch.
              </p>
              <Button className="mt-4" variant="outline" asChild>
                <a href="/app">Back to workspace dashboard</a>
              </Button>
            </div>
          )}
        </Section>
      </SiteLayout>
    </RequireSession>
  );
}

export function AccountSecurityPage() {
  usePrivateHead("Account Security");
  const token = getAccessToken();
  const mfa = useQuery({
    queryKey: ["account-mfa-status"],
    queryFn: () =>
      apiRequest<{ enabled: boolean; recovery_codes_remaining: number }>("/auth/mfa/status"),
    enabled: !!token && isApiConfigured(),
    retry: false,
  });

  return (
    <RequireSession>
      <SiteLayout>
        <Section
          eyebrow="Account Security"
          title="Multi-factor authentication & sessions"
          intro="Manage your OneCore identity security, TOTP MFA status and active device sessions."
        >
          <div className="rounded-xl border bg-card p-6">
            <div className="flex items-center gap-2 font-semibold">
              <ShieldCheck className="size-5 text-primary" />
              <span>MFA status</span>
            </div>
            {mfa.isPending ? (
              <p className="mt-2 text-sm text-muted-foreground">Checking MFA configuration…</p>
            ) : mfa.isError ? (
              <p className="mt-2 text-sm text-destructive">{describeApiError(mfa.error)}</p>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">
                MFA is {mfa.data?.enabled ? "enabled" : "not enabled"} ·{" "}
                {mfa.data?.recovery_codes_remaining ?? 0} recovery codes remaining.
              </p>
            )}
          </div>
        </Section>
      </SiteLayout>
    </RequireSession>
  );
}

export function CareersPortalPage() {
  usePrivateHead("My Applications");
  return (
    <RequireSession>
      <SiteLayout>
        <Section
          eyebrow="Careers Portal"
          title="My applications"
          intro="Track recruitment applications submitted under your OneCore identity."
        >
          <EmptyNotice
            title="No active applications"
            body="Browse open positions to submit an application."
            action={
              <Button asChild>
                <Link to="/careers">View open positions</Link>
              </Button>
            }
          />
        </Section>
      </SiteLayout>
    </RequireSession>
  );
}

export function AdminWorkspacePage() {
  usePrivateHead("Platform Administration");
  return (
    <div className="min-h-screen bg-background p-4 md:p-6">
      <SuperadminWorkspace />
    </div>
  );
}

export function SuperadminWhiteLabelPage() {
  usePrivateHead("White-label & Custom Domains");
  return (
    <RequireSession>
      <SiteLayout>
        <Section
          eyebrow="Platform Administration"
          title="White-label & custom domain governance"
          intro="Manage verified organization hostnames and branding settings."
        >
          <OrganizationCommunicationPanel />
        </Section>
      </SiteLayout>
    </RequireSession>
  );
}
