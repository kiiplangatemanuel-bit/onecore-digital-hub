import { useEffect } from "react";
import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, LayoutDashboard, Lock, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, EmptyNotice, Section } from "@/components/site/blocks";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import { EducationDashboard } from "@/components/workspace/EducationDashboard";
import { EducationModuleWorkspace } from "@/components/workspace/EducationModuleWorkspace";
import { api, describeApiError, isApiConfigured, useAuthSession } from "@/lib/api";

function useNoIndex(title: string) {
  useEffect(() => {
    document.title = `${title} — OneCore`;
    let robots = document.querySelector('meta[name="robots"]') as HTMLMetaElement | null;
    if (!robots) {
      robots = document.createElement("meta");
      robots.name = "robots";
      document.head.appendChild(robots);
    }
    robots.content = "noindex, nofollow";
    return () => {
      if (robots) robots.content = "index, follow";
    };
  }, [title]);
}

export function WorkspaceHomePage() {
  useNoIndex("Workspace");
  const navigate = useNavigate();
  const configured = isApiConfigured();
  const { token, ready } = useAuthSession();

  useEffect(() => {
    if (ready && configured && !token) {
      void navigate({ to: "/login", replace: true });
    }
  }, [ready, configured, token, navigate]);

  const access = useQuery({
    queryKey: ["workspace-access-home"],
    queryFn: api.workspaceAccess,
    enabled: configured && !!token,
    retry: false,
  });

  const profile = access.data?.product_profile;

  return (
    <SiteLayout>
      <Section
        eyebrow={
          profile
            ? `${profile.product_name} · ${profile.institution_type_label}`
            : "Customer workspace"
        }
        title={profile?.display_name || "Organization Workspace"}
        intro={
          profile
            ? `Managed workspace for ${profile.terminology.cohorts}, ${profile.terminology.periods}, and institution administration.`
            : "Navigate to modules enabled for your organization subscription and role."
        }
      >
        {!configured ? (
          <ApiPendingNotice feature="Customer workspace" />
        ) : !token ? (
          <EmptyNotice
            title="Authentication required"
            body="Sign in with your OneCore account to load your organization workspace."
            action={
              <Button asChild>
                <Link to="/login">Customer login</Link>
              </Button>
            }
          />
        ) : access.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading authorized workspace modules…
          </p>
        ) : access.isError ? (
          <EmptyNotice
            title="Could not load workspace access"
            body={describeApiError(access.error)}
          />
        ) : profile ? (
          <EducationDashboard profile={profile} role={access.data.role} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(access.data.modules ?? []).map((mod) => (
              <article key={mod} className="rounded-xl border bg-card p-5 shadow-elevated">
                <div className="flex items-center gap-2 text-primary">
                  <LayoutDashboard className="size-4" />
                  <span className="eyebrow">{mod}</span>
                </div>
                <p className="mt-2 text-sm text-muted-foreground">
                  Open the {mod} workspace module.
                </p>
                <div className="mt-4">
                  <Button variant="outline" size="sm" asChild>
                    <Link to="/app/$module" params={{ module: mod }} search={{ section: undefined }}>
                      Open module <ArrowRight />
                    </Link>
                  </Button>
                </div>
              </article>
            ))}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function WorkspaceModulePage() {
  const { module } = useParams({ from: "/app/$module" });
  const search = useSearch({ from: "/app/$module" });
  const sectionKey = search?.section;
  useNoIndex(`Workspace · ${sectionKey ?? module}`);
  const configured = isApiConfigured();
  const { token } = useAuthSession();

  const access = useQuery({
    queryKey: ["workspace-access-module"],
    queryFn: api.workspaceAccess,
    enabled: configured && !!token,
    retry: false,
  });

  const profile = access.data?.product_profile;
  const runtimeAllowed = !access.data || (access.data.modules ?? []).includes(module);
  const selectedModuleMeta = profile?.visible_modules.find((m) => m.key === sectionKey);
  const sectionBlocked =
    Boolean(sectionKey) &&
    Boolean(profile) &&
    (!profile?.enabled_education_modules.includes(sectionKey ?? "") || !selectedModuleMeta);

  return (
    <SiteLayout>
      <Section
        eyebrow={
          profile
            ? `${profile.display_name} · ${profile.institution_type_label}`
            : "Workspace module"
        }
        title={selectedModuleMeta?.name ?? module.replaceAll("-", " ")}
        intro={
          selectedModuleMeta?.description ??
          "Role-, branch- and entitlement-scoped operational view."
        }
      >
        {!configured ? (
          <ApiPendingNotice feature={`Workspace module (${module})`} />
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in to access this workspace module."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : access.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Verifying module entitlement and permissions…
          </p>
        ) : !runtimeAllowed || sectionBlocked ? (
          <div className="space-y-4 rounded-xl border border-destructive/40 bg-destructive/5 p-6">
            <div className="flex items-center gap-2 font-semibold text-destructive">
              <Lock className="size-5" />
              Module unavailable or disabled
            </div>
            <p className="text-sm text-muted-foreground">
              {sectionKey
                ? `Module '${sectionKey}' is not active for this institution or not permitted for your role.`
                : `Module '${module}' is not enabled in your organization's active product subscription.`}
            </p>
            <Button variant="outline" asChild>
              <Link to="/app">Return to workspace dashboard</Link>
            </Button>
          </div>
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-5 py-4">
              <p className="text-sm text-muted-foreground">
                Active module context:{" "}
                <strong className="text-foreground">
                  {selectedModuleMeta?.nav_label ?? module}
                </strong>
                {profile
                  ? ` · Terminology: ${profile.terminology.learners} / ${profile.terminology.periods}`
                  : ""}
              </p>
              <Button variant="outline" size="sm" asChild>
                <Link to="/app">Back to dashboard</Link>
              </Button>
            </div>
            {profile && sectionKey ? (
              <EducationModuleWorkspace
                profile={profile}
                sectionKey={sectionKey}
                branchId={access.data?.branch_id}
                role={access.data?.role}
              />
            ) : (
              <KnowledgeBasePanel audience="organization" />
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
      <Section
        eyebrow="Workspace support"
        title="Organization Support Tickets"
        intro="Manage SLA-tracked support cases for your organization."
      >
        {!isApiConfigured() ? (
          <ApiPendingNotice feature="Organization support queue" />
        ) : (
          <KnowledgeBasePanel audience="organization" />
        )}
      </Section>
    </SiteLayout>
  );
}

export function AccountSecurityPage() {
  useNoIndex("Account Security");
  return (
    <SiteLayout>
      <Section
        eyebrow="Account security"
        title="Security & Active Devices"
        intro="Review active sessions, multi-factor authentication and recovery settings."
      >
        <div className="rounded-xl border bg-card p-6">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldCheck className="size-5 text-primary" />
            Session &amp; MFA protection
          </div>
          {!isApiConfigured() ? (
            <div className="mt-4">
              <ApiPendingNotice feature="Account security & device inventory" />
            </div>
          ) : (
            <p className="mt-3 text-sm text-muted-foreground">
              Manage MFA enrollment and active device sessions via the OneCore identity API.
            </p>
          )}
        </div>
      </Section>
    </SiteLayout>
  );
}

export function AdminWorkspacePage() {
  useNoIndex("Platform Administration");
  return (
    <div className="min-h-screen bg-background p-4 md:p-6">
      <SuperadminWorkspace />
    </div>
  );
}

export function WhiteLabelAdminPage() {
  useNoIndex("White-Label & Custom Domains");
  return (
    <div className="min-h-screen bg-background p-4 md:p-6">
      <div className="mx-auto max-w-4xl space-y-4 rounded-xl border bg-card p-6">
        <h1 className="text-2xl font-semibold">White-label &amp; custom domains</h1>
        <p className="text-sm text-muted-foreground">
          Manage verified customer-owned hostnames and TLS-ready custom domain aliases.
        </p>
        {!isApiConfigured() && <ApiPendingNotice feature="Custom domain administration" />}
        <Button variant="outline" asChild>
          <Link to="/admin">Return to Platform Administration</Link>
        </Button>
      </div>
    </div>
  );
}
