import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Building2, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/register")({
  head: () => pageHead({
    title: "Organisation onboarding by OneCore",
    description: "OneCore configures and launches branded organisation portals after consultation and agreement.",
    path: "/register",
    noindex: true,
  }),
  component: RegistrationUnavailable,
});

function RegistrationUnavailable() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Managed organisation onboarding"
        title="Your organisation is set up with you by OneCore."
        intro="OneCore does not use public self-service customer registration. We work with your school, company or institution to scope the solution, configure your tenant, connect your domain and prepare your administrator access."
      />
      <Section className="mx-auto max-w-3xl">
        <div className="rounded-2xl border bg-card p-6 md:p-8">
          <div className="flex items-start gap-4">
            <Building2 className="mt-1 size-7 shrink-0 text-primary" />
            <div>
              <h2 className="text-xl font-semibold">A managed setup, under your brand</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">
                Contact our team for a consultation and quotation. Once the scope is agreed, OneCore
                configures your organisation, applies your branding, connects your domain and issues
                the initial administrator credentials securely. Your administrator can then create
                staff, student, parent and other role-based accounts from your organisation portal.
              </p>
            </div>
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button asChild>
              <Link to="/support">Request a quotation <ArrowRight className="ml-2 size-4" /></Link>
            </Button>
            <Button variant="outline" asChild>
              <Link to="/">Return to OneCore</Link>
            </Button>
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
