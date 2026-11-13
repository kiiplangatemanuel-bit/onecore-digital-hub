import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut, Building2, UserRound, LifeBuoy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { api, describeApiError, getAccessToken, getActiveOrganizationId, setActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/app")({
  head: () => pageHead({ title: "Workspace", description: "Your secure OneCore customer workspace.", path: "/app", noindex: true }),
  component: Workspace,
});

function Workspace() {
  const token = getAccessToken();
  const [activeOrg, setActiveOrg] = useState(getActiveOrganizationId() ?? "");
  const user = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: api.organizations, enabled: !!token, retry: false });
  useEffect(() => {
    if (!activeOrg && organizations.data?.length) {
      const first = String(organizations.data[0].id);
      setActiveOrg(first);
      setActiveOrganizationId(first);
    }
  }, [activeOrg, organizations.data]);

  const signOut = () => {
    api.logout();
    window.location.assign("/login");
  };

  return (
    <SiteLayout>
      <PageHero eyebrow="Customer workspace" title="Your OneCore workspace" intro="Manage your organization and access the services connected to your account." />
      <Section>
        {!token ? (
          <EmptyNotice title="Sign in to continue" body="Your workspace is private. Sign in with your OneCore account to view your organization and services." action={<a className="font-semibold text-primary underline" href="/login">Go to sign in</a>} />
        ) : user.isPending ? (
          <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading your secure account…</div>
        ) : user.isError ? (
          <EmptyNotice title="Your session could not be verified" body={describeApiError(user.error)} action={<Button onClick={signOut} variant="outline">Return to sign in</Button>} />
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-6">
              <div className="flex items-center gap-3">
                <UserRound className="size-8 text-primary" />
                <div><h2 className="font-semibold">{user.data.full_name || user.data.email}</h2><p className="text-sm text-muted-foreground">{user.data.email} · {user.data.platform_role}</p></div>
              </div>
              <Button variant="outline" onClick={signOut}><LogOut className="mr-2 size-4" /> Sign out</Button>
            </div>
            <div className="rounded-xl border bg-card p-6">
              <div className="flex items-center gap-2"><Building2 className="size-5 text-primary" /><h2 className="text-lg font-semibold">Your organizations</h2></div>
              {organizations.isPending ? <p className="mt-4 text-sm text-muted-foreground">Loading organizations…</p> :
                organizations.isError ? <p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(organizations.error)}</p> :
                organizations.data.length === 0 ? <p className="mt-4 text-sm text-muted-foreground">No active organization memberships were found.</p> :
                <>
                  <label className="mt-4 block text-sm font-medium" htmlFor="active-organization">Active organization</label>
                  <select id="active-organization" className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm" value={activeOrg} onChange={(event) => { setActiveOrg(event.target.value); setActiveOrganizationId(event.target.value); }}>
                    <option value="" disabled>Select an organization</option>
                    {organizations.data.map((org) => <option key={org.id} value={String(org.id)}>{org.name} — {org.role}</option>)}
                  </select>
                  <p className="mt-2 text-xs text-muted-foreground">The selected organization is sent as X-Organization-ID on tenant-scoped API requests.</p>
                  <ul className="mt-4 divide-y">{organizations.data.map((org) => <li key={org.id} className="flex flex-wrap items-center justify-between gap-2 py-3"><span className="font-medium">{org.name}</span><span className="text-sm text-muted-foreground">{org.role}</span></li>)}</ul>
                </>
            </div>
            <div className="rounded-xl border bg-card p-6">
              <div className="flex items-center gap-2"><LifeBuoy className="size-5 text-primary" /><h2 className="text-lg font-semibold">Support</h2></div>
              <p className="mt-2 text-sm text-muted-foreground">Your support tickets are linked to your signed-in account.</p>
              <a href="/support" className="mt-3 inline-block text-sm font-semibold text-primary underline">Visit support centre</a>
            </div>
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
