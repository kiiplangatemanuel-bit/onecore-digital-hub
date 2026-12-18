import { createFileRoute, Link } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import { pageHead } from "@/lib/site";
export const Route = createFileRoute("/developers/register")({
  head: () =>
    pageHead({
      title: "Developer programme registration",
      description: "Use your existing OneCore organisation account to request developer access.",
      path: "/developers/register",
      noindex: true,
    }),
  component: DeveloperRegister,
});
function DeveloperRegister() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Developer programme"
        title="Build on OneCore."
        intro="Developer access is attached to your existing OneCore organisation and membership. We do not create a separate developer identity or database."
      />
      <Section className="max-w-2xl">
        <div className="rounded-xl border bg-card p-6">
          <h2 className="text-lg font-semibold">Create or use your organisation account</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            If your organisation is not registered, complete the standard OneCore organisation
            registration first. If you already belong to an organisation, sign in and submit a
            developer API access request from the Developer Console.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Button asChild>
              <Link to="/support">Contact OneCore for organisation onboarding</Link>
            </Button>
            <Button variant="outline" asChild>
              <Link to="/developers/login">Sign in as a developer</Link>
            </Button>
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
