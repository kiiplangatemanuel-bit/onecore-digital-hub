import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, BriefcaseBusiness, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { api, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/careers/portal")({
  head: () =>
    pageHead({
      title: "My job applications",
      description:
        "Private OneCore applicant workspace for job applications and application status.",
      path: "/careers/portal",
      noindex: true,
    }),
  component: ApplicantPortal,
});

type Vacancy = { id: number; payload: Record<string, unknown> };
type Application = {
  id: number;
  payload: Record<string, unknown>;
  status: string;
  created_at: string;
};

function ApplicantPortal() {
  const [tokenReady, setTokenReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [selected, setSelected] = useState("");
  const [coverLetter, setCoverLetter] = useState("");
  const [notice, setNotice] = useState("");
  const queryClient = useQueryClient();
  useEffect(() => {
    const token = getAccessToken();
    setSignedIn(!!token);
    setTokenReady(true);
    if (!token) window.location.replace("/careers/login");
  }, []);
  const vacancies = useQuery({
    queryKey: ["careers-public-vacancies"],
    queryFn: api.listPublicVacancies,
    enabled: tokenReady && signedIn,
    retry: false,
  });
  const applications = useQuery({
    queryKey: ["my-career-applications"],
    queryFn: api.myCareerApplications,
    enabled: tokenReady && signedIn,
    retry: false,
  });
  const apply = useMutation({
    mutationFn: api.applyForCareer,
    onSuccess: async () => {
      setNotice("Your application has been submitted.");
      setCoverLetter("");
      await queryClient.invalidateQueries({ queryKey: ["my-career-applications"] });
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const vacancyId = Number(selected);
    if (!Number.isInteger(vacancyId) || vacancyId <= 0 || coverLetter.trim().length < 30) return;
    setNotice("");
    apply.mutate({ vacancy_id: vacancyId, cover_letter: coverLetter.trim() });
  };
  const logout = () => {
    api.logout();
    window.location.assign("/careers");
  };
  const submittedIds = new Set(
    (applications.data ?? [])
      .filter((item) => item.status !== "withdrawn")
      .map((item) => String(item.payload.vacancy_id)),
  );
  const titleOf = (vacancy: Vacancy) =>
    String(
      vacancy.payload.title ?? vacancy.payload.job_title ?? vacancy.payload.role ?? "Open position",
    );
  const field = (vacancy: Vacancy, key: string) =>
    vacancy.payload[key] == null ? "" : String(vacancy.payload[key]);
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Applicant workspace"
        title="Your careers dashboard"
        intro="Review current openings, submit applications and follow their progress from one private place."
      />
      <Section eyebrow="Applications" title="Your application history" className="pt-0">
        {applications.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading your applications…</p>
        ) : applications.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {describeApiError(applications.error)}
          </p>
        ) : applications.data?.length ? (
          <div className="space-y-3">
            {applications.data.map((item) => (
              <article key={item.id} className="rounded-xl border bg-card p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold">
                    {String(item.payload.vacancy_title ?? "Job application")}
                  </h3>
                  <span className="rounded-full border px-3 py-1 text-xs capitalize">
                    {item.status}
                  </span>
                </div>
                <p className="mt-2 text-sm text-muted-foreground">
                  Application #{item.id} · Submitted{" "}
                  {new Date(item.created_at ?? "").toLocaleDateString()}
                </p>
              </article>
            ))}
          </div>
        ) : (
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
            You have not submitted any applications yet.
          </p>
        )}
      </Section>
      <Section eyebrow="Open positions" title="Browse and apply">
        {vacancies.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading open positions…</p>
        ) : vacancies.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {describeApiError(vacancies.error)}
          </p>
        ) : vacancies.data?.length ? (
          <div className="grid gap-4 md:grid-cols-2">
            {vacancies.data.map((v) => (
              <article key={v.id} className="rounded-xl border bg-card p-5">
                <div className="flex items-start gap-3">
                  <BriefcaseBusiness className="mt-1 size-5 text-primary" />
                  <div className="min-w-0">
                    <h3 className="font-semibold">{titleOf(v)}</h3>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {[field(v, "department"), field(v, "location"), field(v, "employment_type")]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  </div>
                </div>
                <p className="mt-3 whitespace-pre-wrap text-sm text-muted-foreground">
                  {field(v, "summary") || field(v, "description")}
                </p>
                {submittedIds.has(String(v.id)) ? (
                  <p className="mt-4 text-sm font-medium text-muted-foreground">
                    Application already submitted
                  </p>
                ) : (
                  <Button
                    className="mt-4"
                    variant="outline"
                    onClick={() => {
                      setSelected(String(v.id));
                      setNotice("");
                      document
                        .getElementById("career-application-form")
                        ?.scrollIntoView({ behavior: "smooth", block: "center" });
                    }}
                  >
                    Apply for this role
                  </Button>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
            There are no published vacancies at the moment. Check back later; your applicant account
            will remain available.
          </p>
        )}
      </Section>
      <Section eyebrow="Application form" title="Submit an application">
        <form
          id="career-application-form"
          onSubmit={submit}
          className="max-w-2xl space-y-4 rounded-xl border bg-card p-5"
        >
          <label className="block text-sm font-medium">
            Position
            <select
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
              required
              className="mt-2 w-full rounded-md border bg-background px-3 py-2"
            >
              <option value="">Select an open position</option>
              {(vacancies.data ?? [])
                .filter((v) => !submittedIds.has(String(v.id)))
                .map((v) => (
                  <option key={v.id} value={v.id}>
                    {titleOf(v)}
                  </option>
                ))}
            </select>
          </label>
          <label className="block text-sm font-medium">
            Cover letter
            <textarea
              value={coverLetter}
              onChange={(e) => setCoverLetter(e.target.value)}
              minLength={30}
              maxLength={8000}
              required
              rows={7}
              placeholder="Tell us why you are interested and how your experience matches the role."
              className="mt-2 w-full rounded-md border bg-background px-3 py-2 text-sm"
            />
          </label>
          {coverLetter.trim().length > 0 && coverLetter.trim().length < 30 && (
            <p className="text-xs text-destructive">Please write at least 30 characters.</p>
          )}
          {apply.isError && (
            <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle className="size-4" />
              {describeApiError(apply.error)}
            </p>
          )}
          {notice && (
            <p role="status" className="text-sm text-success">
              {notice}
            </p>
          )}
          <Button
            type="submit"
            disabled={
              !selected ||
              coverLetter.trim().length < 30 ||
              apply.isPending ||
              submittedIds.has(selected)
            }
          >
            {apply.isPending ? "Submitting…" : "Submit application"}
          </Button>
        </form>
      </Section>
      <div className="container-page pb-12">
        <Button variant="ghost" onClick={logout}>
          <LogOut className="mr-2 size-4" />
          Sign out of applicant account
        </Button>
      </div>
    </SiteLayout>
  );
}
