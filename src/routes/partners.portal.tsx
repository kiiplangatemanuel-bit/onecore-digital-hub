import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api } from "@/lib/api";
import { pageHead } from "@/lib/site";
export const Route = createFileRoute("/partners/portal")({
  head: () => pageHead({title:"Partner portal",description:"View your OneCore partnership application.",path:"/partners/portal",noindex:true}),
  component: PartnerPortal,
});
function PartnerPortal() {
  const profile = useQuery({queryKey:["my-partner-profile"],queryFn:() => api.myPortalRecords("partners","partner_profile"),retry:false});
  const item = profile.data?.[0];
  return <SiteLayout><PageHero eyebrow="Partner portal" title="Your partnership account" intro="Your account is signed in. Partnership access and operational features are enabled after application review."/><Section eyebrow="Application" title="Partnership status">
    {profile.isPending ? <p className="text-sm text-muted-foreground">Loading your application…</p> : profile.isError ? <p role="alert" className="text-sm text-destructive">We could not load your partner application. Please sign in again.</p> : item ? <article className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{String(item.payload.organization_name ?? "Partner application")}</h2><p className="mt-2 text-sm text-muted-foreground">Status: {item.status}</p><p className="mt-2 text-sm text-muted-foreground">Partner type: {String(item.payload.partner_type ?? "Not specified")}</p></article> : <div className="rounded-xl border bg-card p-5"><p className="font-medium">No partner application is linked to this account.</p><a href="/partners/register" className="mt-2 inline-block text-sm font-semibold text-primary underline">Submit a partner application</a></div>}
  </Section></SiteLayout>;
}
