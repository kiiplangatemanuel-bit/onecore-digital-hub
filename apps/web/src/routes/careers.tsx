import { createFileRoute, Link, Outlet, useRouterState } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseBusiness, MapPin, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/careers")({
  head: () => pageHead({ title: "Careers", description: "Explore opportunities to build enterprise software, digital products and technology services with OneCore Solutions Ltd.", path: "/careers" }),
  component: Careers,
});

const teams = ["Enterprise software & applications", "Cloud & infrastructure", "Cybersecurity", "Web & mobile engineering", "Data & integrations", "Implementation & client success"];
type Vacancy = { id: number; payload: Record<string, unknown>; status: string };
const value = (payload: Record<string, unknown>, key: string) => payload[key] == null ? "" : String(payload[key]);
const titleOf = (vacancy: Vacancy) => value(vacancy.payload, "title") || value(vacancy.payload, "job_title") || value(vacancy.payload, "role") || "Open position";

function Careers() {
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  const configured = isApiConfigured();
  const vacancies = useQuery({
    queryKey: ["careers-public-vacancies"],
    queryFn: api.listPublicVacancies,
    enabled: configured && pathname === "/careers",
    retry: 1,
    staleTime: 60_000,
  });
  if (pathname !== "/careers") return <Outlet />;

  return (
    <SiteLayout>
      <PageHero eyebrow="Careers" title="Build technology that helps organisations move forward." intro="OneCore brings together enterprise software, industry platforms, digital product engineering and professional ICT services. Explore published opportunities and apply through your secure applicant account." />
      <Section eyebrow="Teams" title="Where you could work">
        <div className="flex flex-wrap gap-2">
          {teams.map((team) => <span key={team} className="rounded-full border bg-card px-4 py-2 text-sm">{team}</span>)}
        </div>
      </Section>
      <Section eyebrow="Open roles" title="Current openings" className="pt-0">
        {!configured ? (
          <EmptyNotice title="Vacancy feed is not connected" body="Published opportunities will appear here when the OneCore API is configured. No sample vacancies are displayed." />
        ) : vacancies.isPending ? (
          <div className="grid gap-4 md:grid-cols-2">
            {[1, 2].map((item) => <div key={item} className="animate-pulse rounded-xl border bg-card p-6"><div className="h-5 w-2/3 rounded bg-muted"/><div className="mt-4 h-3 w-1/3 rounded bg-muted"/><div className="mt-6 h-16 rounded bg-muted"/></div>)}
          </div>
        ) : vacancies.isError ? (
          <EmptyNotice title="We couldn't load current openings" body={describeApiError(vacancies.error)} action={<Button variant="outline" onClick={() => vacancies.refetch()}><RefreshCw className="mr-2 size-4"/>Try again</Button>} />
        ) : vacancies.data?.length ? (
          <div className="grid gap-4 md:grid-cols-2">
            {vacancies.data.map((vacancy: Vacancy) => {
              const location = value(vacancy.payload, "location");
              const department = value(vacancy.payload, "department");
              const type = value(vacancy.payload, "employment_type");
              const description = value(vacancy.payload, "summary") || value(vacancy.payload, "description");
              return (
                <article key={vacancy.id} className="flex h-full flex-col rounded-xl border bg-card p-6 shadow-elevated transition-shadow hover:shadow-glow">
                  <div className="flex items-start gap-3">
                    <span className="rounded-lg bg-primary/10 p-2 text-primary"><BriefcaseBusiness className="size-5"/></span>
                    <div className="min-w-0"><h3 className="text-lg font-semibold">{titleOf(vacancy)}</h3><p className="mt-1 text-xs text-muted-foreground">{[department, type].filter(Boolean).join(" · ") || "OneCore opportunity"}</p></div>
                  </div>
                  {location && <p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground"><MapPin className="size-4"/>{location}</p>}
                  <p className="mt-4 flex-1 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{description}</p>
                  <div className="mt-6 flex flex-wrap gap-2 border-t pt-4">
                    <Button asChild><Link to="/careers/register">Create applicant account</Link></Button>
                    <Button variant="outline" asChild><Link to="/careers/login">Sign in to apply</Link></Button>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <EmptyNotice title="No current vacancies" body="There are no published roles at the moment. Please check again later; we publish opportunities here when recruitment opens." />
        )}
      </Section>
      <Section eyebrow="Applicant access" title="Your application, in one place">
        <p className="max-w-2xl text-sm leading-6 text-muted-foreground">Create a separate applicant account to submit applications and track their progress. Applicant access is separate from customer workspace and administrator accounts.</p>
        <div className="mt-5 flex flex-wrap gap-3">
          <Button asChild><Link to="/careers/register">Create applicant account</Link></Button>
          <Button variant="outline" asChild><Link to="/careers/login">Applicant sign in</Link></Button>
          <Button variant="ghost" asChild><Link to="/careers/portal">My applications</Link></Button>
        </div>
      </Section>
    </SiteLayout>
  );
}
