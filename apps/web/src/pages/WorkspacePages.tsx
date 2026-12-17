import { useEffect, useState } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, Section } from "@/components/site/blocks";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import { Button } from "@/components/ui/button";
import {
  api,
  describeApiError,
  ensureSessionRestored,
  getAccessToken,
  isApiConfigured,
  setActiveOrganizationId,
  subscribeAuthChange,
} from "@/lib/api";

function useNoIndex(title: string) {
  useEffect(() => {
    document.title = `${title} — OneCore`;
    let robots = document.querySelector('meta[name="robots"]');
    if (!robots) {
      robots = document.createElement("meta");
      robots.setAttribute("name", "robots");
      document.head.appendChild(robots);
    }
    robots.setAttribute("content", "noindex, nofollow");
    return () => {
      robots?.remove();
    };
  }, [title]);
}

export function WorkspaceHomePage() {
  useNoIndex("Workspace");
  const configured = isApiConfigured();
  const [token, setToken] = useState<string | null>(() => getAccessToken());
  const [restoring, setRestoring] = useState(() => configured && !getAccessToken());

  useEffect(() => {
    let active = true;
    const sync = () => {
      if (active) setToken(getAccessToken());
    };
    const unsubscribe = subscribeAuthChange(sync);
    if (configured && !getAccessToken()) {
      void ensureSessionRestored().finally(() => {
        if (!active) return;
        sync();
        setRestoring(false);
      });
    } else {
      setRestoring(false);
    }
    return () => {
      active = false;
      unsubscribe();
    };
  }, [configured]);

  const orgs = useQuery({
    queryKey: ["organizations"],
    queryFn: api.organizations,
    enabled: configured && !!token,
    retry: false,
  });

  useEffect(() => {
    if (orgs.data?.length) {
      setActiveOrganizationId(String(orgs.data[0].id));
    }
  }, [orgs.data]);

  const access = useQuery({
    queryKey: ["workspace-access"],
    queryFn: api.workspaceAccess,
    enabled: configured && !!token && !!orgs.data?.length,
    retry: false,
  });

  const dashboard = useQuery({
    queryKey: ["workspace-dashboard"],
    queryFn: api.workspaceDashboard,
    enabled: configured && !!token && !!orgs.data?.length,
    retry: false,
  });

  return (
    <SiteLayout>
      <Section eyebrow="Customer Workspace" title="Organization Operations">
        {!configured ? (
          <EmptyNotice
            title="Workspace API is not connected"
            body="Set VITE_ONECORE_API_URL to connect this workspace to the OneCore backend."
          />
        ) : restoring ? (
          <p className="text-sm text-muted-foreground">Restoring your OneCore session…</p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in with your OneCore account to load your authorized organizations and modules."
            action={
              <Button asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            }
          />
        ) : access.isPending || orgs.isPending ? (
          <p className="text-sm text-muted-foreground">Loading workspace entitlements…</p>
        ) : access.isError ? (
          <EmptyNotice title="Workspace unavailable" body={describeApiError(access.error)} />
        ) : (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border bg-card p-4">
                <p className="text-xs text-muted-foreground">Role</p>
                <p className="mt-1 text-lg font-semibold">{access.data?.role}</p>
              </div>
              <div className="rounded-xl border bg-card p-4">
                <p className="text-xs text-muted-foreground">Enabled Modules</p>
                <p className="mt-1 text-lg font-semibold">{access.data?.module_count ?? 0}</p>
              </div>
              <div className="rounded-xl border bg-card p-4">
                <p className="text-xs text-muted-foreground">Subscription</p>
                <p className="mt-1 text-lg font-semibold">
                  {access.data?.subscription.status || "—"}
                </p>
              </div>
              <div className="rounded-xl border bg-card p-4">
                <p className="text-xs text-muted-foreground">Branches</p>
                <p className="mt-1 text-lg font-semibold">{access.data?.branches.length ?? 0}</p>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {access.data?.modules.map((mod) => (
                <Link
                  key={mod}
                  to="/app/$module"
                  params={{ module: mod }}
                  className="rounded-xl border bg-card p-5 transition-colors hover:bg-muted/40"
                >
                  <p className="eyebrow text-primary">Module</p>
                  <h3 className="mt-1 text-base font-semibold capitalize">
                    {mod.replaceAll("-", " ")}
                  </h3>
                </Link>
              ))}
            </div>
            {dashboard.data && (
              <pre className="overflow-x-auto rounded-xl border bg-card p-4 text-xs">
                {JSON.stringify(dashboard.data, null, 2)}
              </pre>
            )}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function WorkspaceSupportPage() {
  useNoIndex("Workspace Support");
  return (
    <SiteLayout>
      <Section eyebrow="Workspace" title="Support & Knowledge Base">
        <KnowledgeBasePanel audience="organization" />
      </Section>
    </SiteLayout>
  );
}

export function WorkspaceModulePage() {
  const { module } = useParams({ from: "/app/$module" });
  useNoIndex(module);
  return (
    <SiteLayout>
      <Section eyebrow="Workspace Module" title={module.replaceAll("-", " ")}>
        <EmptyNotice
          title="Module workspace"
          body="Module data is loaded from your organization's OneCore API entitlements once connected."
          action={
            <Button variant="outline" asChild>
              <Link to="/app">Back to workspace</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
  );
}

export function AccountSecurityPage() {
  useNoIndex("Account Security");
  return (
    <SiteLayout>
      <Section eyebrow="Identity" title="Account Security & Devices">
        <EmptyNotice
          title="Security & MFA management"
          body="Manage authenticator enrollment, recovery codes and active sessions when connected to the OneCore API."
          action={
            <Button variant="outline" asChild>
              <Link to="/app">Back to workspace</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
  );
}

export function AdminWorkspacePage() {
  useNoIndex("Platform Administration");
  return (
    <SiteLayout>
      <div className="container-page py-6">
        <SuperadminWorkspace />
      </div>
    </SiteLayout>
  );
}

export function WhiteLabelAdminPage() {
  useNoIndex("White-label Administration");
  return (
    <SiteLayout>
      <Section eyebrow="Platform Administration" title="White-label & Custom Domains">
        <EmptyNotice
          title="White-label administration"
          body="Manage custom domains and customer-branded web configurations via the OneCore platform API."
          action={
            <Button variant="outline" asChild>
              <Link to="/admin">Back to administration</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
  );
}

export function CareersPortalPage() {
  useNoIndex("Applicant Portal");
  return (
    <SiteLayout>
      <Section eyebrow="Careers" title="My Applications">
        <EmptyNotice
          title="Applicant portal"
          body="Track your submitted applications and interview schedules when connected to the OneCore API."
          action={
            <Button variant="outline" asChild>
              <Link to="/careers">Open positions</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
  );
}
