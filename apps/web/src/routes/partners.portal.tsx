import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/partners/portal")({
  head: () => pageHead({ title: "Partner account", description: "Private OneCore partner application and account status.", path: "/partners/portal", noindex: true }),
  component: PartnerPortal,
});

function PartnerPortal() {
  const [ready, setReady] = useState(false);
  const applications = useQuery({ queryKey: ["my-partner-applications"], queryFn: api.myPartnerApplications, enabled: ready, retry: false });
  useEffect(() => {
    if (!getAccessToken()) window.location.replace("/partners/login");
    else setReady(true);
  }, []);
  const logout = () => { api.logout(); window.location.assign("/partners"); };
  return <SiteLayout>
    <PageHero eyebrow="Partner account" title="Your partnership application" intro="Track your application and review status. Partner permissions are enabled only after an authorized OneCore review." />
    <Section eyebrow="Application status" title="Partner programme">
      {!ready || applications.isLoading ? <p className="text-sm text-muted-foreground">Loading your application…</p> : applications.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(applications.error)}</p> : applications.data?.length ? <div className="space-y-4">{applications.data.map(item => <article key={item.id} className="rounded-xl border bg-card p-5"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">{String(item.payload.organization_name ?? "Partner application")}</h2><span className="rounded-full border px-3 py-1 text-xs capitalize">{item.status.replaceAll("_", " ")}</span></div><p className="mt-3 text-sm text-muted-foreground">Partnership type: {String(item.payload.partner_type ?? "Not specified")}</p><p className="mt-2 text-sm text-muted-foreground">{String(item.payload.overview ?? "")}</p><p className="mt-3 text-xs text-muted-foreground">Submitted {new Date(item.created_at).toLocaleDateString()}</p></article>)}</div> : <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">No partner application is linked to this account. Apply through the Partners page.</p>}
      <Button className="mt-6" variant="outline" onClick={logout}><LogOut className="mr-2 size-4" />Sign out</Button>
    </Section>
  </SiteLayout>;
}
