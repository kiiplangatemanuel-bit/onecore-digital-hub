import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpenCheck, Building2, ClipboardCheck, RefreshCw, Workflow } from "lucide-react";
import { apiRequest, describeApiError } from "@/lib/api";

type Client = {
  organization_id: number;
  name: string;
  slug: string;
  product_key: string | null;
  institution_type_label: string;
  package_code: string | null;
  enabled_module_count: number;
  status: string;
  active_users: number;
  created_at: string;
};
type ClientList = { items: Client[]; total: number; limit: number; offset: number };
type ClientDetail = {
  organization: { id: number; name: string; slug: string; industry: string; country: string; currency: string; timezone: string; is_active: boolean; created_at: string };
  product_profile: null | { product_key: string; institution_type: string; package_code: string; enabled_modules: string[]; display_name: string; contact_email: string; primary_color: string; secondary_color: string; academic_structure_config: Record<string, unknown> };
  provisioning_history: Array<{ id: number; product_key: string; institution_type: string; package_code: string; status: string; created_at: string }>;
  audit_logs: Array<{ id: number; action: string; resource_type: string; detail: string; created_at: string }>;
};

const stages = [
  ["01", "Discover & scope", "Confirm business objectives, stakeholders, user groups, operating processes, data sources, regulatory needs and acceptance criteria."],
  ["02", "Solution architecture", "Map the required product, modules, roles, branches, workflows, integrations, hosting, domain and security boundaries. Confirm dependencies and delivery scope."],
  ["03", "Configure & provision", "Provision the tenant through the Product & Client Centre, configure package and modules, establish organisation branding, branches, roles and approved integrations."],
  ["04", "Migrate & validate data", "Agree source-to-target mappings, clean and import approved data, reconcile totals and records, obtain customer validation and retain migration evidence."],
  ["05", "Test & train", "Run role-based workflow tests, access and tenant-boundary checks, user acceptance, administrator training and end-user orientation. Record defects and sign-off."],
  ["06", "Go-live & handover", "Confirm readiness, backups, support contacts, escalation path, domain/TLS, communications, rollback plan and customer acceptance before launch."],
  ["07", "Operate & improve", "Track incidents, service requests, maintenance, adoption, changes, renewals and periodic reviews under the agreed support arrangement."]
] as const;

const playbooks = [
  { key: "education", title: "Education & university systems", audience: "Schools, colleges, TVETs and universities", focus: "Institution structure, academic calendar, faculties/departments, programmes, classes, fees, student/staff roles, portal branding, finance and integrations.", checks: ["Academic structure and grading approved", "Student and staff data reconciled", "Fees and finance opening balances signed off", "Student, lecturer and finance role tests passed"] },
  { key: "healthcare", title: "Healthcare systems", audience: "Hospitals, clinics, laboratories and pharmacies", focus: "Facility and department structure, clinical workflows, staff privileges, patient-data governance, inventory, billing, reporting and approved health integrations.", checks: ["Privacy and access roles approved", "Clinical workflows validated by facility leads", "Opening stock and billing rules reconciled", "Required encryption and provider readiness confirmed"] },
  { key: "finance", title: "SACCO & financial services", audience: "SACCOs, cooperatives and financial institutions", focus: "Membership, products, chart of accounts, approvals, teller/finance roles, reconciliation, statements, audit and regulated-provider connections.", checks: ["Products and fees approved", "Opening balances reconciled", "Maker-checker permissions tested", "Payment and statement reconciliation signed off"] },
  { key: "enterprise", title: "Corporate & enterprise operations", audience: "Businesses, NGOs and multi-branch organisations", focus: "Departments, branches, HR, procurement, inventory, CRM, finance, document workflows, dashboards and management reporting.", checks: ["Organisation and branch hierarchy confirmed", "Approval matrix signed off", "Master data imported and reconciled", "Management reports accepted"] },
  { key: "custom", title: "Custom software & ICT engagement", audience: "Bespoke applications, websites, integrations and infrastructure", focus: "Requirements, solution design, UX, technical architecture, environments, delivery milestones, testing, deployment, documentation and support.", checks: ["Scope and acceptance criteria approved", "Architecture and data ownership documented", "Security and deployment review passed", "Handover and support responsibilities agreed"] }
] as const;

export function ClientImplementationPanel({ canManage }: { canManage: boolean }) {
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const clients = useQuery({
    queryKey: ["superadmin-client-implementation-clients"],
    queryFn: () => apiRequest<ClientList>("/admin/platform/product-centre/clients?limit=100"),
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["superadmin-client-implementation-detail", selectedId],
    queryFn: () => apiRequest<ClientDetail>("/admin/platform/product-centre/clients/" + selectedId),
    enabled: selectedId !== null,
    retry: false,
  });
  const filtered = useMemo(() => (clients.data?.items ?? []).filter((item) =>
    [item.name, item.slug, item.institution_type_label, item.product_key ?? ""].join(" ").toLowerCase().includes(search.toLowerCase())
  ), [clients.data, search]);

  return <div className="space-y-6">
    <header className="rounded-xl border bg-card p-5">
      <div className="flex items-start gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"><Workflow className="size-5"/></span>
        <div><p className="text-xs font-semibold uppercase tracking-wider text-primary">Superadmin / Organizations & Tenants</p>
          <h2 className="mt-1 text-xl font-semibold">Client Implementation & Setup</h2>
          <p className="mt-2 max-w-4xl text-sm leading-6 text-muted-foreground">A reusable OneCore implementation library inspired by publicly described enterprise software delivery practices. It standardises discovery, design, configuration, migration, testing, training, commissioning and ongoing support. These are OneCore playbooks—not AppKings' confidential internal procedures.</p>
        </div>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <div className="rounded-lg bg-muted/40 p-3"><p className="text-xs text-muted-foreground">Implementation stages</p><p className="mt-1 text-2xl font-semibold">7</p></div>
        <div className="rounded-lg bg-muted/40 p-3"><p className="text-xs text-muted-foreground">Industry playbooks</p><p className="mt-1 text-2xl font-semibold">{playbooks.length}</p></div>
        <div className="rounded-lg bg-muted/40 p-3"><p className="text-xs text-muted-foreground">Provisioned clients</p><p className="mt-1 text-2xl font-semibold">{clients.data?.total ?? "—"}</p></div>
      </div>
    </header>

    <section className="space-y-3">
      <div className="flex items-center gap-2"><BookOpenCheck className="size-5 text-primary"/><h3 className="text-lg font-semibold">Saved implementation playbooks</h3></div>
      <div className="grid gap-3 lg:grid-cols-2">
        {playbooks.map((book) => <article key={book.key} className="rounded-xl border bg-card p-4">
          <div className="flex items-start justify-between gap-3"><div><h4 className="font-semibold">{book.title}</h4><p className="mt-1 text-xs text-muted-foreground">{book.audience}</p></div><span className="rounded-full border px-2 py-1 text-[10px] font-medium">Reference template</span></div>
          <p className="mt-3 text-sm leading-6 text-muted-foreground">{book.focus}</p>
          <ul className="mt-3 space-y-1.5 text-xs text-muted-foreground">{book.checks.map((check) => <li key={check} className="flex gap-2"><ClipboardCheck className="size-3.5 shrink-0 text-primary"/>{check}</li>)}</ul>
        </article>)}
      </div>
    </section>

    <section className="space-y-3 border-t pt-5">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><div className="flex items-center gap-2"><Building2 className="size-5 text-primary"/><h3 className="text-lg font-semibold">Client implementation records</h3></div><p className="mt-1 text-sm text-muted-foreground">Live client records from the existing Product & Client Centre provisioning API.</p></div>
        <button type="button" onClick={() => { void clients.refetch(); if (selectedId !== null) void detail.refetch(); }} disabled={clients.isFetching} className="inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm disabled:opacity-50"><RefreshCw className="size-4"/>Refresh</button>
      </div>
      <input aria-label="Search clients" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search organisation, slug, product or sector" className="h-10 w-full rounded-md border bg-background px-3 text-sm"/>
      {clients.isPending ? <p className="rounded-lg border p-5 text-sm text-muted-foreground">Loading provisioned clients…</p> :
       clients.isError ? <p role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive">{describeApiError(clients.error)}</p> :
       <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-2">
          {filtered.map((client) => <button key={client.organization_id} type="button" onClick={() => setSelectedId(client.organization_id)} className={"w-full rounded-lg border p-3 text-left transition hover:bg-muted/40 "+(selectedId===client.organization_id?"border-primary bg-primary/5":"")}>
            <div className="flex items-center justify-between gap-2"><span className="font-medium">{client.name}</span><span className="text-[10px] uppercase text-muted-foreground">{client.status}</span></div>
            <p className="mt-1 text-xs text-muted-foreground">{client.institution_type_label} · {client.product_key ?? "Legacy / unconfigured"}</p>
            <p className="mt-1 text-xs text-muted-foreground">{client.active_users} active users · {client.enabled_module_count} enabled modules · {client.package_code ?? "No package"}</p>
          </button>)}
          {!filtered.length && <p className="rounded-lg border border-dashed p-5 text-sm text-muted-foreground">No matching provisioned clients.</p>}
        </div>
        <div className="min-w-0 rounded-lg border p-4">
          {!selectedId ? <div className="py-8 text-center text-sm text-muted-foreground">Select a client to inspect its setup profile and provisioning history.</div> :
           detail.isPending ? <p className="text-sm text-muted-foreground">Loading client setup…</p> :
           detail.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(detail.error)}</p> :
           <div className="space-y-4">
            <div><h4 className="font-semibold">{detail.data.organization.name}</h4><p className="text-xs text-muted-foreground">{detail.data.organization.slug} · {detail.data.organization.country} · {detail.data.organization.timezone}</p></div>
            {detail.data.product_profile ? <div className="grid gap-2 text-xs sm:grid-cols-2">
              <p><span className="text-muted-foreground">Product:</span> {detail.data.product_profile.product_key}</p>
              <p><span className="text-muted-foreground">Package:</span> {detail.data.product_profile.package_code}</p>
              <p><span className="text-muted-foreground">Modules:</span> {detail.data.product_profile.enabled_modules.length}</p>
              <p><span className="text-muted-foreground">Display name:</span> {detail.data.product_profile.display_name}</p>
            </div> : <p className="text-xs text-muted-foreground">No product profile is attached to this organisation.</p>}
            <div><h5 className="text-sm font-semibold">Provisioning history</h5>
              {!detail.data.provisioning_history.length ? <p className="mt-1 text-xs text-muted-foreground">No provisioning job history returned.</p> :
               <ul className="mt-2 space-y-2">{detail.data.provisioning_history.map((job) => <li key={job.id} className="rounded-md bg-muted/40 p-2 text-xs"><div className="flex justify-between gap-2"><strong>{job.product_key} · {job.package_code}</strong><span>{job.status}</span></div><p className="mt-1 text-muted-foreground">{new Date(job.created_at).toLocaleString()}</p></li>)}</ul>}
            </div>
            <div><h5 className="text-sm font-semibold">Implementation sequence</h5><ol className="mt-2 space-y-2">{stages.map(([number,title,description]) => <li key={number} className="flex gap-2 text-xs"><span className="font-mono text-primary">{number}</span><span><strong>{title}</strong><span className="block mt-0.5 leading-5 text-muted-foreground">{description}</span></span></li>)}</ol></div>
            {!canManage && <p className="rounded-md bg-muted/40 p-2 text-xs text-muted-foreground">Read-only access. Organisation provisioning and configuration changes require organizations.manage.</p>}
           </div>}
        </div>
       </div>}
    </section>
    <p className="border-t pt-4 text-xs text-muted-foreground">This panel reads live provisioned-client records. Playbook templates are version-controlled reference content; per-client task completion, migration evidence, training attendance and go-live approvals are not yet captured as a separate persisted workflow.</p>
  </div>;
}
