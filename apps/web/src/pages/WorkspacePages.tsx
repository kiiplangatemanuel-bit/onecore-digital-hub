import { useEffect } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { api, describeApiError, isApiConfigured, useAuthSession } from "@/lib/api";

export function AppDashboardPage() {
  const { token, ready } = useAuthSession();
  const configured = isApiConfigured();
  const access = useQuery({
    queryKey: ["workspace-access-page"],
    queryFn: api.workspaceAccess,
    enabled: configured && ready && !!token,
    retry: false,
  });

  useEffect(() => {
    document.title = "Workspace — OneCore";
  }, []);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore · Customer Workspace"
        title="Organization workspace"
        intro="Access your role- and entitlement-authorized business modules."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Workspace API is not connected"
            body="Configure VITE_ONECORE_API_URL to connect your workspace to the live OneCore API."
          />
        ) : !ready ? (
          <p className="text-sm text-muted-foreground">Restoring session…</p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in to access your workspace"
            body="Authenticate with your organization account to load your enabled modules and branches."
            action={
              <Button asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            }
          />
        ) : access.isPending ? (
          <p className="text-sm text-muted-foreground">Loading workspace access…</p>
        ) : access.isError ? (
          <EmptyNotice title="Workspace access failed" body={describeApiError(access.error)} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(access.data?.modules ?? []).map((mod) => (
              <Link
                key={mod}
                to="/app/$module"
                params={{ module: mod }}
                className="rounded-xl border bg-card p-5 shadow-elevated transition hover:border-primary/40"
              >
                <p className="eyebrow text-primary">Module</p>
                <h2 className="mt-2 text-lg font-semibold capitalize">
                  {mod.replaceAll("-", " ")}
                </h2>
              </Link>
            ))}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function AppModulePage({ moduleKey }: { moduleKey: string }) {
  useEffect(() => {
    document.title = `${moduleKey} — OneCore Workspace`;
  }, [moduleKey]);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore · Module"
        title={moduleKey.replaceAll("-", " ")}
        intro="Role- and branch-scoped operational module."
      />
      <Section>
        <EmptyNotice
          title={
            isApiConfigured() ? `Ready for ${moduleKey} operations` : "Module API is not connected"
          }
          body="This route maps directly to the organization's entitled backend module under /api/v1."
          action={
            <Button variant="outline" asChild>
              <Link to="/app">Back to dashboard</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
  );
}

export function AdminWorkspacePage() {
  useEffect(() => {
    document.title = "Platform Administration — OneCore";
  }, []);

  return <SuperadminWorkspace />;
}
