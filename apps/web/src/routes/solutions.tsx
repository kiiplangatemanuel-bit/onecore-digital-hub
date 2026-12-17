import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { CtaBand, PageHero, Section } from "@/components/site/blocks";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/solutions")({
  head: () =>
    pageHead({
      title: "Education implementation solutions",
      description:
        "OneCore implements connected school, college and university management workflows, with consultancy, configuration, migration, training and support.",
      path: "/solutions",
    }),
  component: Solutions,
});

const educationSolutions = [
  {
    title: "School management",
    audience: "Schools and learning centres",
    body: "Coordinate learner admissions and records, classes, timetables, attendance, assessments, fees and parent-facing services.",
    items: ["Learner information and admissions", "Classes, timetables and attendance", "Assessments, reports and fee workflows"],
  },
  {
    title: "College management",
    audience: "TVETs and colleges",
    body: "Connect programme and department administration with learner registration, examinations, results, finance and institutional reporting.",
    items: ["Programmes and department structures", "Course registration and examinations", "Results, student finance and reporting"],
  },
  {
    title: "University management",
    audience: "Universities and higher education",
    body: "Support the academic lifecycle across faculties, departments, curricula, semesters, unit registration, teaching, assessment and student services.",
    items: ["Admissions and student records", "Curriculum, registration and teaching", "Examinations, moderation and results", "Clearance, graduation and transcripts"],
  },
];

const delivery = [
  ["Discover", "Stakeholder interviews, process mapping, current-system review and agreed requirements."],
  ["Configure", "Institution profile, academic structure, calendars, workflows, user roles and access policies."],
  ["Prepare & integrate", "Data cleansing, migration rehearsals, approved integrations and reconciliation checks."],
  ["Validate & launch", "Scenario-based acceptance testing, training, cutover planning and go-live support."],
  ["Support & improve", "Support requests, maintenance, operational reviews and controlled enhancements."],
];

function Solutions() {
  return (
    <SiteLayout>
      <PageHero
        eyebrow="OneCore Education · Implementation solutions"
        title="A connected management system for every stage of the education journey."
        intro="OneCore’s first industry product is Education. We are concentrating delivery and release acceptance on schools, colleges, TVET institutions and universities before expanding into other industry-specific products."
      >
        <div className="mt-7 flex flex-wrap gap-3">
          <Button asChild><Link to="/support">Request a consultation <ArrowRight /></Link></Button>
          <Button variant="outline" asChild><Link to="/products/$slug" params={{ slug: "education-suite" }}>Explore OneCore Education</Link></Button>
        </div>
      </PageHero>
      <Section
        eyebrow="Education solutions"
        title="One education platform, configured for your institution."
        intro="The implementation is shaped around the institution’s academic model, policies, departments, roles and service workflows."
      >
        <div className="grid gap-5 lg:grid-cols-3">
          {educationSolutions.map((solution) => (
            <article key={solution.title} className="flex flex-col rounded-xl border bg-card p-6 shadow-elevated">
              <p className="eyebrow text-primary">{solution.audience}</p>
              <h2 className="mt-3 text-xl font-semibold">{solution.title}</h2>
              <p className="mt-3 flex-1 text-sm leading-6 text-muted-foreground">{solution.body}</p>
              <ul className="mt-5 space-y-2 border-t pt-4">
                {solution.items.map((item) => (
                  <li key={item} className="flex gap-2 text-sm">
                    <Check className="mt-0.5 size-4 shrink-0 text-primary" />{item}
                  </li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </Section>
      <Section
        eyebrow="Implementation methodology"
        title="A controlled path from discovery to supported operation."
        intro="Each engagement has an agreed scope, accountable owners, acceptance criteria and documented handover."
      >
        <ol className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {delivery.map(([title, body], index) => (
            <li key={title} className="rounded-xl border bg-card p-6">
              <p className="font-mono text-sm text-primary">0{index + 1}</p>
              <h3 className="mt-3 text-lg font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{body}</p>
            </li>
          ))}
        </ol>
      </Section>
      <CtaBand
        title="Plan an Education implementation with OneCore."
        body="Tell us about your institution, current systems and priorities. We’ll arrange a discovery conversation and demonstrate the relevant Education workflows."
      />
    </SiteLayout>
  );
}
