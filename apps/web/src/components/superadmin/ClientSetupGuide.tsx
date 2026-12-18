import { Printer, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { ProductCentreCatalog } from "@/lib/product-centre";

type Props = {
  catalog: ProductCentreCatalog;
};

const setupPhases = [
  {
    title: "1. Confirm scope and readiness",
    items: [
      "Confirm the client's legal name, institution type, country, currency, timezone, primary contacts, and agreed subscription.",
      "Record branches, expected users and learners, storage needs, success criteria, and the accountable client owner.",
      "Review the catalogue's implementation and availability status. Do not promise unavailable modules or integrations.",
      "Confirm data-processing approval, migration ownership, support coverage, and the planned acceptance window.",
    ],
  },
  {
    title: "2. Provision an isolated client tenant",
    items: [
      "In Clients & Provisioning, select Create New Client and choose OneCore Education and the correct school, college, TVET, university, or custom institution type.",
      "Select only available modules that are included in the agreed package; retain required modules and dependencies.",
      "Set subscription limits, organization name and unique slug, region, currency, timezone, and the authorized initial administrator.",
      "For Education, enter the academic calendar and grading model, then review the proposed grades/streams or faculties/departments/programmes before provisioning.",
      "Review the final summary and provision once. If a request fails, resolve the displayed validation error before retrying.",
    ],
  },
  {
    title: "3. Secure and configure the tenant",
    items: [
      "Confirm the organization, product profile, subscription, enabled modules, initial administrator, and audit event in the client record.",
      "Have the administrator accept the account invitation, set a private password, enable required MFA, and verify recovery options.",
      "Configure institution branding, public website details, branches, departments, academic periods, classes or programmes, and staff assignments.",
      "Create role-appropriate accounts and verify that staff, student, and guardian access is limited to the intended organization and records.",
      "Configure payment, email, SMS, or other integrations only after credentials, callback URLs, and provider sandbox tests are approved.",
    ],
  },
  {
    title: "4. Import and verify client data",
    items: [
      "Obtain client approval for the data set and use the supported CSV template; validate required fields and resolve duplicates before upload.",
      "Import a small approved sample first, reconcile counts and relationships, then import the remaining records.",
      "Verify branch, department, class/programme, and role scopes using test accounts for each client persona.",
      "Confirm audit history, exports, student documents, published results, fee balances, and guardian permissions with the client.",
      "Use test payment credentials in a sandbox. Never use live personal or financial data in acceptance testing.",
    ],
  },
  {
    title: "5. Accept, launch, and support",
    items: [
      "Run client-led user acceptance for admissions, academic records, attendance, assessments, moderation, publication, fees, and portal access as applicable.",
      "Record defects, owners, resolution dates, client sign-off, and any modules intentionally deferred.",
      "Train the client administrator and key staff; document support contacts, escalation path, backup/restore expectations, and change ownership.",
      "Obtain explicit go-live approval, confirm monitoring and backups, and schedule a post-launch review.",
    ],
  },
];

export function ClientSetupGuide({ catalog }: Props) {
  const unavailableEducationModules = catalog.education_modules.filter(
    (module) => module.availability_status !== "available" || !module.selectable,
  );

  return (
    <article
      aria-labelledby="client-setup-guide-title"
      className="space-y-6 rounded-xl border bg-card p-5 sm:p-7"
    >
      <header className="flex flex-wrap items-start justify-between gap-4 border-b pb-5">
        <div className="flex gap-3">
          <span className="rounded-lg bg-primary/10 p-2 text-primary">
            <ShieldCheck className="size-5" aria-hidden="true" />
          </span>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">
              Superadmin operations
            </p>
            <h3 id="client-setup-guide-title" className="mt-1 text-xl font-bold">
              OneCore client setup guide
            </h3>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
              Use this checklist to scope, provision, configure, verify, and hand over a client
              tenant. Product status and server-side permissions remain authoritative.
            </p>
          </div>
        </div>
        <Button type="button" variant="outline" onClick={() => window.print()}>
          <Printer className="size-4" aria-hidden="true" />
          Print / Save as PDF
        </Button>
      </header>

      <section
        aria-labelledby="education-readiness-title"
        className="rounded-lg border border-amber-300 bg-amber-50/70 p-4"
      >
        <h4 id="education-readiness-title" className="font-semibold text-amber-950">
          Education product readiness
        </h4>
        <p className="mt-1 text-sm leading-6 text-amber-950/80">
          The catalogue currently reports {catalog.summary.available_education_modules} of{" "}
          {catalog.summary.total_education_modules} Education modules as available. Provision only
          the available modules and make deferred functionality explicit in the client scope.
        </p>
        {unavailableEducationModules.length > 0 && (
          <ul className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
            {unavailableEducationModules.map((module) => (
              <li key={module.key} className="rounded-md border border-amber-300/70 bg-white/70 p-2">
                <span className="font-medium">{module.name}</span>
                <span className="ml-2 text-xs text-amber-900/70">
                  {module.implementation_status.replaceAll("_", " ")} / unavailable
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        {setupPhases.map((phase) => (
          <section key={phase.title} className="rounded-lg border p-4 sm:p-5">
            <h4 className="font-semibold">{phase.title}</h4>
            <ul className="mt-3 space-y-2 text-sm leading-6 text-muted-foreground">
              {phase.items.map((item) => (
                <li key={item} className="flex gap-2">
                  <span className="mt-2 size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>

      <footer className="rounded-lg bg-muted/50 p-4 text-sm leading-6 text-muted-foreground">
        This guide describes OneCore's client delivery process; it does not replace the client
        contract, privacy review, production readiness checks, or sector-specific acceptance
        testing. Public AppKings references inform the service pattern only; private setup
        procedures are not represented as known facts.
      </footer>
    </article>
  );
}
