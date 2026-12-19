import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Row = Record<string, unknown>;
type Tab =
  | "leads"
  | "customers"
  | "contracts"
  | "projects"
  | "staff"
  | "followups"
  | "documents"
  | "support"
  | "reports";

const tabs: { id: Tab; label: string; path: string }[] = [
  { id: "leads", label: "Sales pipeline", path: "/corporate/leads" },
  { id: "customers", label: "Customers", path: "/corporate/customers" },
  { id: "contracts", label: "Contracts", path: "/corporate/contracts" },
  { id: "projects", label: "Projects", path: "/corporate/projects" },
  { id: "staff", label: "Staff directory", path: "/corporate/staff" },
  { id: "followups", label: "Follow-ups", path: "/corporate/followups" },
  { id: "documents", label: "Documents", path: "/corporate/documents" },
  { id: "support", label: "Support", path: "/corporate/support-tickets" },
  { id: "reports", label: "Reports", path: "/corporate/reports" },
];

const columns: Record<Tab, string[]> = {
  leads: [
    "company_name",
    "contact_name",
    "email",
    "service_interest",
    "stage",
    "estimated_value",
    "assigned_to",
    "next_follow_up_at",
  ],
  customers: ["legal_name", "email", "phone", "country", "status", "account_owner_id"],
  contracts: [
    "contract_number",
    "title",
    "customer_id",
    "status",
    "value",
    "currency",
    "end_date",
    "approved_by_user_id",
    "signature",
  ],
  projects: [
    "name",
    "customer_id",
    "status",
    "project_manager_id",
    "due_date",
    "budget",
    "currency",
  ],
  staff: ["name", "email", "platform_role", "team", "job_title", "is_active"],
  followups: ["subject", "lead_id", "assigned_to", "due_at", "channel", "status"],
  documents: [
    "name",
    "category",
    "customer_id",
    "project_id",
    "contract_id",
    "content_type",
    "content_sha256",
    "version",
    "status",
    "approved_by_user_id",
    "signature",
    "created_at",
  ],
  support: [
    "ticket_number",
    "subject",
    "category",
    "status",
    "priority",
    "contact_name",
    "contact_email",
    "assigned_to_user_id",
  ],
  reports: ["name", "value"],
};

function pretty(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export const Route = createFileRoute("/admin/corporate")({
  head: () =>
    pageHead({
      title: "Corporate Management Suite",
      description: "OneCore internal sales, customer, contract, delivery and support operations.",
      path: "/admin/corporate",
      noindex: true,
    }),
  component: CorporateManagement,
});

function CorporateManagement() {
  const [tab, setTab] = useState<Tab>("leads");
  const [leadForm, setLeadForm] = useState({
    company_name: "",
    contact_name: "",
    email: "",
    phone: "",
    service_interest: "",
    source: "website",
    estimated_value: "0",
    currency: "KES",
    next_follow_up_at: "",
    notes: "",
  });
  const [staffForm, setStaffForm] = useState({
    user_id: "",
    team: "sales",
    job_title: "",
  });
  const [customerForm, setCustomerForm] = useState({
    legal_name: "",
    contact_name: "",
    email: "",
    phone: "",
    country: "KE",
    notes: "",
  });
  const [contractForm, setContractForm] = useState({
    customer_id: "",
    contract_number: "",
    title: "",
    value: "0",
    currency: "KES",
    document_key: "",
    terms_summary: "",
  });
  const [projectForm, setProjectForm] = useState({
    customer_id: "",
    contract_id: "",
    name: "",
    description: "",
    budget: "0",
    currency: "KES",
  });
  const [documentForm, setDocumentForm] = useState({
    customer_id: "", project_id: "", contract_id: "", name: "", category: "general",
    private_storage_key: "", content_type: "application/pdf", content_sha256: "",
  });
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!getAccessToken()) {
      window.location.replace("/admin/login?next=%2Fadmin%2Fcorporate");
    }
  }, []);

  const activeTab = tabs.find((item) => item.id === tab)!;
  const query = useQuery({
    queryKey: ["corporate-suite", tab],
    queryFn: () => apiRequest<unknown>(activeTab.path),
    enabled: !!getAccessToken(),
    retry: false,
  });
  const dashboard = useQuery({
    queryKey: ["corporate-suite", "dashboard"],
    queryFn: () => apiRequest<Row>("/corporate/dashboard"),
    enabled: !!getAccessToken(),
    retry: false,
  });

  const rows: Row[] = Array.isArray(query.data) ? (query.data as Row[]) : [];
  const displayRows: Row[] =
    tab === "reports" && query.data && typeof query.data === "object"
      ? Object.entries(query.data as Row).map(([name, value]) => ({ name, value }))
      : rows;
  const stageCounts = (dashboard.data?.stage_counts ?? {}) as Record<string, unknown>;

  async function createRecord(path: string, body: unknown) {
    try {
      await apiRequest(path, { method: "POST", body });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Record saved");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save record");
    }
  }

  async function updateLeadStage(id: unknown, stage: string) {
    try {
      await apiRequest(`/corporate/leads/${id}`, {
        method: "PATCH",
        body: { stage },
      });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Lead stage updated");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not update lead");
    }
  }

  async function convertTicket(id: unknown) {
    try {
      await apiRequest(`/corporate/support-tickets/${id}/convert-to-lead`, {
        method: "POST",
      });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Enquiry assigned and added to the sales pipeline");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not convert enquiry");
    }
  }

  async function convertLead(id: unknown) {
    try {
      await apiRequest(`/corporate/leads/${id}/convert-to-customer`, {
        method: "POST",
      });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Won lead converted to customer");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not convert lead");
    }
  }

  async function completeFollowup(id: unknown) {
    try {
      await apiRequest(`/corporate/followups/${id}/complete`, {
        method: "POST",
      });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Follow-up completed");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not complete follow-up");
    }
  }

  function field(
    label: string,
    value: string,
    onChange: (next: string) => void,
    type = "text",
    required = true,
  ) {
    return (
      <label className="grid gap-1 text-sm">
        <span className="font-medium text-slate-700">{label}</span>
        <input
          className="min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900"
          type={type}
          value={value}
          required={required}
          onChange={(event) => onChange(event.target.value)}
        />
      </label>
    );
  }

  function submitLead(event: FormEvent) {
    event.preventDefault();
    void createRecord("/corporate/leads", {
      ...leadForm,
      estimated_value: Number(leadForm.estimated_value),
      next_follow_up_at: leadForm.next_follow_up_at
        ? new Date(leadForm.next_follow_up_at).toISOString()
        : null,
    });
  }

  function submitStaff(event: FormEvent) {
    event.preventDefault();
    void createRecord("/corporate/staff", {
      ...staffForm,
      user_id: Number(staffForm.user_id),
    });
  }

  function submitCustomer(event: FormEvent) {
    event.preventDefault();
    void createRecord("/corporate/customers", customerForm);
  }

  function submitContract(event: FormEvent) {
    event.preventDefault();
    void createRecord("/corporate/contracts", {
      ...contractForm,
      customer_id: Number(contractForm.customer_id),
      value: Number(contractForm.value),
    });
  }

  function submitProject(event: FormEvent) {
    event.preventDefault();
    void createRecord("/corporate/projects", {
      ...projectForm,
      customer_id: Number(projectForm.customer_id),
      contract_id: projectForm.contract_id ? Number(projectForm.contract_id) : null,
      budget: Number(projectForm.budget),
    });
  }

  function submitDocument(event: FormEvent) {
    event.preventDefault();
    void createRecord("/corporate/documents", {
      ...documentForm,
      customer_id: documentForm.customer_id ? Number(documentForm.customer_id) : null,
      project_id: documentForm.project_id ? Number(documentForm.project_id) : null,
      contract_id: documentForm.contract_id ? Number(documentForm.contract_id) : null,
      content_sha256: documentForm.content_sha256.trim().toLowerCase(),
    });
  }

  async function governanceAction(path: string, reason: string) {
    try {
      await apiRequest(path, { method: "POST" });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Governance action recorded");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Governance action was denied");
    }
  }

  async function contractSend(id: unknown) {
    try {
      await apiRequest(`/corporate/contracts/${id}/status?status=sent`, { method: "PATCH" });
      await queryClient.invalidateQueries({ queryKey: ["corporate-suite"] });
      toast.success("Signed contract marked as sent");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Contract could not be sent");
    }
  }

  async function verifyRecord(path: string) {
    try {
      const result = await apiRequest<{verified:boolean}>(path);
      toast[result.verified ? "success" : "error"](result.verified ? "Digital signature verified" : "Signature verification failed");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Verification could not be completed");
    }
  }

  const errorText =
    query.error instanceof Error
      ? query.error.message
      : dashboard.error instanceof Error
        ? dashboard.error.message
        : "";

  function metric(key: string) {
    return pretty(dashboard.data?.[key]);
  }

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 text-slate-900 md:px-8">
      <div className="mx-auto max-w-7xl space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-slate-950 p-6 text-white">
          <div>
            <p className="text-xs font-bold uppercase tracking-[.2em] text-rose-400">
              OneCore · Internal Operations
            </p>
            <h1 className="mt-2 text-2xl font-bold md:text-3xl">
              Corporate Management Suite
            </h1>
            <p className="mt-1 text-sm text-slate-300">
              Global sales, customer accounts, contracts, delivery and support.
            </p>
          </div>
          <a
            className="rounded-lg border border-white/30 px-4 py-2 text-sm font-semibold hover:bg-white/10"
            href="/superadmin"
          >
            Back to Superadmin
          </a>
        </header>

        {errorText && (
          <div
            role="alert"
            className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"
          >
            {errorText} — this workspace requires a platform administrator account with verified MFA.
          </div>
        )}

        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Total leads", metric("leads_total")],
            ["Customers", metric("customers")],
            ["Active contracts", metric("active_contracts")],
            ["Active projects", metric("active_projects")],
            ["Open pipeline", metric("open_pipeline_value")],
            ["Won sales value", metric("won_pipeline_value")],
            ["Active staff", metric("active_staff")],
            ["Open support tickets", metric("open_support_tickets")],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border bg-white p-4 shadow-sm">
              <p className="text-xs text-slate-500">{label}</p>
              <p className="mt-2 text-2xl font-bold tabular-nums">{value}</p>
            </div>
          ))}
        </section>

        <section className="rounded-xl border bg-white p-4 shadow-sm">
          <h2 className="font-semibold">Sales pipeline</h2>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            {Object.entries(stageCounts).map(([stage, count]) => (
              <div key={stage} className="rounded-lg bg-slate-50 p-3">
                <p className="text-xs capitalize text-slate-500">{stage}</p>
                <p className="text-xl font-bold">{pretty(count)}</p>
              </div>
            ))}
          </div>
        </section>

        <nav className="flex gap-2 overflow-x-auto pb-1">
          {tabs.map((item) => (
            <button
              key={item.id}
              onClick={() => setTab(item.id)}
              className={
                "whitespace-nowrap rounded-lg px-3 py-2 text-sm font-semibold " +
                (tab === item.id
                  ? "bg-rose-700 text-white"
                  : "border bg-white text-slate-700 hover:bg-slate-100")
              }
            >
              {item.label}
            </button>
          ))}
        </nav>

        {tab === "leads" && (
          <form
            onSubmit={submitLead}
            className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-4"
          >
            <h2 className="font-semibold sm:col-span-2 lg:col-span-4">
              Add sales lead · automatically assigned to the least-loaded sales team member
            </h2>
            {field("Company", leadForm.company_name, (value) =>
              setLeadForm({ ...leadForm, company_name: value }),
            )}
            {field("Contact name", leadForm.contact_name, (value) =>
              setLeadForm({ ...leadForm, contact_name: value }),
            )}
            {field("Email", leadForm.email, (value) =>
              setLeadForm({ ...leadForm, email: value }),
            "email")}
            {field("Phone", leadForm.phone, (value) =>
              setLeadForm({ ...leadForm, phone: value }),
            )}
            {field("Service interest", leadForm.service_interest, (value) =>
              setLeadForm({ ...leadForm, service_interest: value }),
            )}
            {field("Estimated value", leadForm.estimated_value, (value) =>
              setLeadForm({ ...leadForm, estimated_value: value }),
            "number")}
            {field("Currency", leadForm.currency, (value) =>
              setLeadForm({ ...leadForm, currency: value }),
            )}
            {field("Next follow-up", leadForm.next_follow_up_at, (value) =>
              setLeadForm({ ...leadForm, next_follow_up_at: value }),
            "datetime-local", false)}
            <label className="grid gap-1 text-sm sm:col-span-2">
              <span className="font-medium">Notes</span>
              <textarea
                className="rounded-lg border p-2"
                value={leadForm.notes}
                onChange={(event) =>
                  setLeadForm({ ...leadForm, notes: event.target.value })
                }
              />
            </label>
            <button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">
              Create lead
            </button>
          </form>
        )}

        {tab === "staff" && (
          <form
            onSubmit={submitStaff}
            className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"
          >
            <h2 className="font-semibold sm:col-span-3">
              Add an existing OneCore user to the corporate staff directory
            </h2>
            {field("Existing user ID", staffForm.user_id, (value) =>
              setStaffForm({ ...staffForm, user_id: value }),
            "number")}
            {field("Team", staffForm.team, (value) =>
              setStaffForm({ ...staffForm, team: value }),
            )}
            {field("Job title", staffForm.job_title, (value) =>
              setStaffForm({ ...staffForm, job_title: value }),
            )}
            <button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white sm:col-span-3">
              Add staff member
            </button>
          </form>
        )}

        {tab === "customers" && (
          <form
            onSubmit={submitCustomer}
            className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"
          >
            <h2 className="font-semibold sm:col-span-3">Register customer account</h2>
            {field("Legal name", customerForm.legal_name, (value) =>
              setCustomerForm({ ...customerForm, legal_name: value }),
            )}
            {field("Contact name", customerForm.contact_name, (value) =>
              setCustomerForm({ ...customerForm, contact_name: value }),
            )}
            {field("Email", customerForm.email, (value) =>
              setCustomerForm({ ...customerForm, email: value }),
            "email", false)}
            {field("Phone", customerForm.phone, (value) =>
              setCustomerForm({ ...customerForm, phone: value }),
            "text", false)}
            {field("Country code", customerForm.country, (value) =>
              setCustomerForm({ ...customerForm, country: value }),
            )}
            <button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">
              Create customer
            </button>
          </form>
        )}

        {tab === "contracts" && (
          <form
            onSubmit={submitContract}
            className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"
          >
            <h2 className="font-semibold sm:col-span-3">Create customer contract</h2>
            {field("Customer ID", contractForm.customer_id, (value) =>
              setContractForm({ ...contractForm, customer_id: value }),
            "number")}
            {field("Contract number", contractForm.contract_number, (value) =>
              setContractForm({ ...contractForm, contract_number: value }),
            )}
            {field("Title", contractForm.title, (value) =>
              setContractForm({ ...contractForm, title: value }),
            )}
            {field("Value", contractForm.value, (value) =>
              setContractForm({ ...contractForm, value: value }),
            "number")}
            {field("Currency", contractForm.currency, (value) =>
              setContractForm({ ...contractForm, currency: value }),
            )}
            {field("Private document storage key", contractForm.document_key, (value) =>
              setContractForm({ ...contractForm, document_key: value }),
            "text", false)}
            <button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">
              Create contract
            </button>
          </form>
        )}

        {tab === "documents" && (
          <form onSubmit={submitDocument} className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3">
            <h2 className="font-semibold sm:col-span-3">Register a private corporate document</h2>
            {field("Document name", documentForm.name, value=>setDocumentForm({...documentForm,name:value}))}
            {field("Category", documentForm.category, value=>setDocumentForm({...documentForm,category:value}))}
            {field("Customer ID (optional)", documentForm.customer_id, value=>setDocumentForm({...documentForm,customer_id:value}),"number",false)}
            {field("Project ID (optional)", documentForm.project_id, value=>setDocumentForm({...documentForm,project_id:value}),"number",false)}
            {field("Contract ID (optional)", documentForm.contract_id, value=>setDocumentForm({...documentForm,contract_id:value}),"number",false)}
            {field("Private object-storage key", documentForm.private_storage_key, value=>setDocumentForm({...documentForm,private_storage_key:value}))}
            {field("Content type", documentForm.content_type, value=>setDocumentForm({...documentForm,content_type:value}))}
            {field("File SHA-256 (64 hex characters)", documentForm.content_sha256, value=>setDocumentForm({...documentForm,content_sha256:value}))}
            <p className="text-xs text-slate-500 sm:col-span-3">Register the exact file already stored under platform/corporate-documents/. The API verifies its bytes against this SHA-256 before CEO signing. Branding is snapshotted at registration.</p>
            <button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">Register document draft</button>
          </form>
        )}

        {tab === "projects" && (
          <form
            onSubmit={submitProject}
            className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"
          >
            <h2 className="font-semibold sm:col-span-3">Create service delivery project</h2>
            {field("Customer ID", projectForm.customer_id, (value) =>
              setProjectForm({ ...projectForm, customer_id: value }),
            "number")}
            {field("Contract ID", projectForm.contract_id, (value) =>
              setProjectForm({ ...projectForm, contract_id: value }),
            "number", false)}
            {field("Project name", projectForm.name, (value) =>
              setProjectForm({ ...projectForm, name: value }),
            )}
            {field("Budget", projectForm.budget, (value) =>
              setProjectForm({ ...projectForm, budget: value }),
            "number")}
            {field("Currency", projectForm.currency, (value) =>
              setProjectForm({ ...projectForm, currency: value }),
            )}
            <button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">
              Create project
            </button>
          </form>
        )}

        <section className="overflow-hidden rounded-xl border bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b p-4">
            <div>
              <h2 className="font-semibold">{activeTab.label}</h2>
              <p className="text-xs text-slate-500">
                {displayRows.length} records shown · data from OneCore API
              </p>
            </div>
            <button
              onClick={() => {
                void query.refetch();
                void dashboard.refetch();
              }}
              className="rounded-lg border px-3 py-2 text-sm"
            >
              Refresh
            </button>
          </div>
          {query.isLoading ? (
            <p className="p-6 text-sm text-slate-500">Loading records…</p>
          ) : displayRows.length === 0 ? (
            <p className="p-6 text-sm text-slate-500">No records found.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    {columns[tab].map((column) => (
                      <th key={column} className="px-3 py-3">
                        {column.replaceAll("_", " ")}
                      </th>
                    ))}
                    {(tab === "leads" || tab === "support" || tab === "followups" || tab === "contracts" || tab === "documents") && (
                      <th className="px-3 py-3">Action</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {displayRows.map((row, index) => (
                    <tr key={String(row.id ?? index)} className="hover:bg-slate-50">
                      {columns[tab].map((column) => (
                        <td key={column} className="max-w-[220px] truncate px-3 py-3">
                          {tab === "leads" && column === "stage" ? (
                            <select
                              className="rounded border p-1"
                              value={String(row.stage)}
                              onChange={(event) =>
                                void updateLeadStage(row.id, event.target.value)
                              }
                            >
                              {["new", "qualified", "proposal", "negotiation", "won", "lost"].map(
                                (stage) => (
                                  <option key={stage}>{stage}</option>
                                ),
                              )}
                            </select>
                          ) : (
                            pretty(row[column])
                          )}
                        </td>
                      ))}
                      {tab === "support" && (
                        <td className="px-3 py-3">
                          <button
                            onClick={() => void convertTicket(row.id)}
                            className="rounded bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white"
                          >
                            Convert to lead
                          </button>
                        </td>
                      )}
                      {tab === "leads" && row.stage === "won" && (
                        <td className="px-3 py-3">
                          <button
                            onClick={() => void convertLead(row.id)}
                            className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white"
                          >
                            Convert to customer
                          </button>
                        </td>
                      )}
                      {tab === "followups" && (
                        <td className="px-3 py-3">
                          <button
                            onClick={() => void completeFollowup(row.id)}
                            className="rounded border px-3 py-1.5 text-xs"
                          >
                            Complete
                          </button>
                        </td>
                      )}
                      {tab === "contracts" && (
                        <td className="px-3 py-3"><div className="flex flex-wrap gap-1">
                          {row.status === "draft" && <button onClick={()=>void governanceAction(`/corporate/contracts/${row.id}/approve?reason=Independent%20contract%20review`,"review")} className="rounded border px-2 py-1 text-xs">Approve</button>}
                          {row.status === "approved" && !row.signature && <button onClick={()=>void governanceAction(`/corporate/contracts/${row.id}/sign?reason=CEO%20authorised%20contract%20signature`,"sign")} className="rounded bg-rose-700 px-2 py-1 text-xs text-white">CEO sign</button>}
                          {row.status === "approved" && !!row.signature && <button onClick={()=>void contractSend(row.id)} className="rounded bg-emerald-700 px-2 py-1 text-xs text-white">Mark sent</button>}
                          {!!row.signature && <button onClick={()=>void verifyRecord(`/corporate/contracts/${row.id}/verify`)} className="rounded border px-2 py-1 text-xs">Verify</button>}
                        </div></td>
                      )}
                      {tab === "documents" && (
                        <td className="px-3 py-3"><div className="flex flex-wrap gap-1">
                          {row.status === "draft" && <button onClick={()=>void governanceAction(`/corporate/documents/${row.id}/approve?reason=Independent%20document%20review`,"approve")} className="rounded border px-2 py-1 text-xs">Approve</button>}
                          {row.status === "approved" && !row.signature && <button onClick={()=>void governanceAction(`/corporate/documents/${row.id}/sign?reason=CEO%20authorised%20document%20signature`,"sign")} className="rounded bg-rose-700 px-2 py-1 text-xs text-white">CEO sign</button>}
                          {!!row.signature && <button onClick={()=>void verifyRecord(`/corporate/documents/${row.id}/verify`)} className="rounded border px-2 py-1 text-xs">Verify</button>}
                        </div></td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <p className="text-xs text-slate-500">
          Corporate records are restricted to platform administrators and are separate from each
          customer's tenant CRM. Document entries store private object references; this screen does
          not create public file links.
        </p>
      </div>
    </main>
  );
}
