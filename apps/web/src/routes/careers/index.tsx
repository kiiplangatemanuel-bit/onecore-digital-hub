import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/careers/")({
  head: () =>
    pageHead({
      title: "Careers",
      description: "Explore job opportunities and apply to join OneCore Technologies.",
      path: "/careers",
    }),
  component: Careers,
});
const teams = [
  "Platform & infrastructure",
  "Security",
  "Mobile engineering",
  "Data & analytics",
  "Financial integrations",
  "Client success",
];
function Careers() {
  const vacancies = useQuery({
    queryKey: ["careers-public-vacancies"],
    queryFn: api.listPublicVacancies,
    retry: false,
  });
  const titleOf = (v: { id: number; payload: Record<string, unknown> }) =>
    String(v.payload.title ?? v.payload.job_title ?? v.payload.role ?? "Open position");
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Careers"
        title="Do the most important work of your career."
        intro="We build systems that move money, protect data and keep businesses running."
      />
      <Section eyebrow="Teams" title="Where you could work">
        <div className="flex flex-wrap gap-2">
          {teams.map((t) => (
            <span key={t} className="rounded-full border bg-card px-4 py-2 text-sm">
              {t}
            </span>
          ))}
        </div>
      </Section>
      <Section eyebrow="Open roles" title="Current opportunities" className="pt-0">
        {vacancies.isLoading ? (
          <p className="text-sm text-muted-foreground">Checking current vacancies…</p>
        ) : vacancies.isError ? (
          <p role="alert" className="text-sm text-destructive">
            We could not load vacancies right now. Please try again later.
          </p>
        ) : vacancies.data?.length ? (
          <div className="grid gap-4 md:grid-cols-2">
            {vacancies.data.map((v) => (
              <article key={v.id} className="rounded-xl border bg-card p-5">
                <h3 className="font-semibold">{titleOf(v)}</h3>
                <p className="mt-2 text-sm text-muted-foreground">
                  {[v.payload.department, v.payload.location, v.payload.employment_type]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                <p className="mt-3 whitespace-pre-wrap text-sm text-muted-foreground">
                  {String(v.payload.summary ?? v.payload.description ?? "")}
                </p>
                <Button asChild className="mt-4">
                  <a href="/careers/register">Create applicant account and apply</a>
                </Button>
              </article>
            ))}
          </div>
        ) : (
          <div className="rounded-xl border bg-card p-6">
            <p className="font-medium">No roles are advertised right now.</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Create an applicant account to be ready to apply when new positions are published.
            </p>
            <Button asChild className="mt-4">
              <a href="/careers/register">Create applicant account</a>
            </Button>
          </div>
        )}
      </Section>
      <Section eyebrow="Applicant access" title="Already have an account?">
        <p className="text-sm text-muted-foreground">
          Sign in to review your applications and their current status.
        </p>
        <Button asChild variant="outline" className="mt-4">
          <a href="/careers/login">Applicant sign in</a>
        </Button>
      </Section>
    </SiteLayout>
  );
}
