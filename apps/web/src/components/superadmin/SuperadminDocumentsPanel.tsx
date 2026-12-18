import { Download, FileText, ShieldCheck } from "lucide-react";

const documents = [
  {
    title: "OneCore Master Product, Integration & Deployment Plan",
    description: "The company-wide operating plan covering reusable product frontends and backends, the product portfolio, external integrations, client onboarding, Superadmin, environments, security, quality gates, deployment, support and roadmap.",
    filename: "ONECORE_MASTER_PRODUCT_AND_DEPLOYMENT_PLAN.md",
    category: "Company master plan",
    version: "1.0",
    href: "/documents/ONECORE_MASTER_PRODUCT_AND_DEPLOYMENT_PLAN.md",
  },
];

export function SuperadminDocumentsPanel() {
  return (
    <div className="space-y-6">
      <header className="rounded-xl border bg-card p-5">
        <div className="flex items-start gap-3">
          <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"><FileText className="size-5" /></span>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">OneCore internal knowledge library</p>
            <h2 className="mt-1 text-xl font-semibold">Documents & Master Plans</h2>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">Download controlled company reference documents for product engineering, integrations, client implementation and deployment. These documents describe the target operating model; check each product's release status and evidence before representing a capability as live.</p>
          </div>
        </div>
      </header>

      <section className="space-y-3">
        <div className="flex items-center gap-2"><ShieldCheck className="size-5 text-primary" /><h3 className="text-lg font-semibold">Company documents</h3></div>
        {documents.map((document) => (
          <article key={document.filename} className="flex flex-col gap-4 rounded-xl border bg-card p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-muted"><FileText className="size-5" /></span>
              <div className="min-w-0">
                <h4 className="font-semibold">{document.title}</h4>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">{document.description}</p>
                <p className="mt-2 text-[11px] text-muted-foreground">{document.category} · Version {document.version} · Markdown document</p>
              </div>
            </div>
            <a href={document.href} download={document.filename} className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:opacity-90">
              <Download className="size-4" /> Download document
            </a>
          </article>
        ))}
      </section>
      <p className="border-t pt-4 text-xs text-muted-foreground">Internal documents must be handled according to their classification. Never add passwords, API keys, private keys, access tokens, patient/student records or other sensitive personal data to downloadable plans.</p>
    </div>
  );
}
