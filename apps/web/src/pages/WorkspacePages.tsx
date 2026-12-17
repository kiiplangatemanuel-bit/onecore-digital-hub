import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Building2, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, EmptyNotice, Section } from "@/components/site/blocks";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { api, apiRequest, describeApiError, isApiConfigured, useAuthSession } from "@/lib/api";
import { pageHead } from "@/lib/site";

export function WorkspaceDashboardPage() {
  pageHead("Workspace — OneCore", "Authenticated OneCore customer workspace.", "/app");
  const { token, isAuthenticated } = useAuthSession();
  const configured = isApiConfigured();
  const me = useQuery({
    queryKey: ["workspace-me", token],
    queryFn: api.me,
    enabled: configured && isAuthenticated,
    retry: false,
  });
  const access = useQuery({
    queryKey: ["workspace-access-overview"],
    queryFn: api.workspaceAccess,
    enabled: configured && isAuthenticated,
    retry: false,
  });

  return (
    <SiteLayout>
      <Section
        eyebrow="Customer Workspace"
        title={me.data ? `Welcome, ${me.data.full_name}` : "OneCore Workspace"}
        intro="Your modules and branch permissions are loaded dynamically from your active organization subscription and role."
      >
        {!configured ? (
          <ApiPendingNotice feature="Customer workspace" />
        ) : !isAuthenticated ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in with your OneCore account to access your organization's modules."
            action={
              <Button asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            }
          />
        ) : access.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading organization entitlements…
          </p>
        ) : access.isError ? (
          <EmptyNotice title="Workspace unavailable" body={describeApiError(access.error)} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(access.data?.modules ?? []).map((mod) => (
              <Link
                key={mod}
                to={mod === "support" ? "/app/support" : "/app/$module"}
                params={mod === "support" ? undefined : { module: mod }}
                className="rounded-xl border bg-card p-5 transition-colors hover:bg-muted/40"
              >
                <div className="flex items-center gap-2 font-semibold capitalize">
                  <Building2 className="size-4 text-primary" />
                  <span>{mod.replaceAll("-", " ")}</span>
                </div>
                <p className="mt-2 text-xs text-muted-foreground">Open {mod} module</p>
              </Link>
            ))}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function WorkspaceModulePage() {
  const { module } = useParams({ strict: false }) as { module: string };
  pageHead(`${module ?? "Module"} — OneCore`, "Organization workspace module.", `/app/${module}`);
  const { isAuthenticated } = useAuthSession();
  const configured = isApiConfigured();

  return (
    <SiteLayout>
      <Section
        eyebrow="Workspace Module"
        title={module ? module.replaceAll("-", " ") : "Module"}
        intro="Operations in this domain inherit your active organization and branch context."
      >
        {!configured ? (
          <ApiPendingNotice feature={`Module (${module})`} />
        ) : !isAuthenticated ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in to interact with this organization module."
            action={
              <Button asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            }
          />
        ) : (
          <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">
            Connected to module <span className="font-semibold text-foreground">{module}</span>.
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function AccountSecurityPage() {
  pageHead("Account Security — OneCore", "Manage MFA and active sessions.", "/account/security");
  const { isAuthenticated } = useAuthSession();
  const configured = isApiConfigured();
  const sessions = useQuery({
    queryKey: ["account-sessions"],
    queryFn: () =>
      apiRequest<{ sessions: Array<{ id: string; device_name?: string; auth_method?: string }> }>(
        "/auth/sessions",
      ),
    enabled: configured && isAuthenticated,
    retry: false,
  });

  return (
    <SiteLayout>
      <Section
        eyebrow="Identity & Security"
        title="Account Security & Active Sessions"
        intro="Review active browser sessions and multi-factor authentication status."
      >
        {!configured ? (
          <ApiPendingNotice feature="Account security & devices" />
        ) : !isAuthenticated ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in to manage your account security and devices."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : (
          <div className="space-y-3 rounded-xl border bg-card p-6">
            <div className="flex items-center gap-2 font-semibold">
              <ShieldCheck className="size-5 text-primary" />
              <span>Active sessions ({sessions.data?.sessions?.length ?? 0})</span>
            </div>
            {sessions.isError && (
              <p className="text-sm text-destructive">{describeApiError(sessions.error)}</p>
            )}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function AdminWorkspacePage() {
  pageHead("Platform Administration — OneCore", "OneCore governance workspace.", "/admin");
  return <SuperadminWorkspace />;
}

export function WhiteLabelAdminPage() {
  pageHead(
    "White-Label Controls — OneCore",
    "Root superadmin white-label controls.",
    "/superadmin-white-label",
  );
  const configured = isApiConfigured();
  const { isAuthenticated } = useAuthSession();
  const orgs = useQuery({
    queryKey: ["white-label-orgs"],
    queryFn: () =>
      apiRequest<{
        organizations: Array<{ organization_id: number; organization_name: string; slug: string }>;
      }>("/admin/white-label/organizations"),
    enabled: configured && isAuthenticated,
    retry: false,
  });

  return (
    <SiteLayout>
      <Section
        eyebrow="Root Superadmin"
        title="White-Label & Custom Domain Controls"
        intro="Govern tenant branding and custom-domain entitlements without creating separate portals."
      >
        {!configured ? (
          <ApiPendingNotice feature="White-label administration" />
        ) : orgs.isPending ? (
          <p className="text-sm text-muted-foreground">Loading white-label entitlements…</p>
        ) : orgs.isError ? (
          <EmptyNotice title="Access unavailable" body={describeApiError(orgs.error)} />
        ) : (
          <div className="space-y-3">
            {(orgs.data?.organizations ?? []).map((item) => (
              <div key={item.organization_id} className="rounded-xl border bg-card p-4">
                <p className="font-semibold">{item.organization_name}</p>
                <p className="text-xs text-muted-foreground">{item.slug}</p>
              </div>
            ))}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
