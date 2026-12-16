import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError, getActiveBranchId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Contact = {
  id: number;
  full_name: string;
  email: string | null;
  phone: string | null;
  company: string;
  branch_id: string | null;
};
type Lead = {
  id: number;
  title: string;
  contact_id: number | null;
  stage: string;
  currency: string;
  branch_id: string | null;
};
type Quote = {
  id: number;
  quote_number: string;
  contact_id: number;
  lead_id: number | null;
  currency: string;
  total: string;
  valid_until: string;
  status: string;
  branch_id: string | null;
};
export const Route = createFileRoute("/app/crm")({
  head: () =>
    pageHead({
      title: "CRM and quotations | OneCore",
      description: "Manage customer enquiries, leads, quotations and sales order conversion.",
      path: "/app/crm",
      noindex: true,
    }),
  component: CRMWorkspace,
});
function CRMWorkspace() {
  const qc = useQueryClient();
  const [contact, setContact] = useState({
    full_name: "",
    email: "",
    phone: "",
    company: "",
    notes: "",
  });
  const [lead, setLead] = useState({
    title: "",
    contact_id: "",
    estimated_value: "0",
    currency: "KES",
    source: "website",
    next_step: "",
  });
  const [quote, setQuote] = useState({
    contact_id: "",
    lead_id: "",
    quote_number: "OCQ-" + Date.now(),
    currency: "KES",
    issue_date: new Date().toISOString().slice(0, 10),
    valid_until: new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10),
    description: "OneCore product or service",
    quantity: "1",
    unit_price: "0",
    tax_rate: "0",
  });
  const contacts = useQuery({
    queryKey: ["crm-contacts"],
    queryFn: () => apiRequest<Contact[]>("/crm/contacts"),
    retry: false,
  });
  const leads = useQuery({
    queryKey: ["crm-leads"],
    queryFn: () => apiRequest<Lead[]>("/crm/leads"),
    retry: false,
  });
  const quotes = useQuery({
    queryKey: ["crm-quotes"],
    queryFn: () => apiRequest<Quote[]>("/crm/quotes"),
    retry: false,
  });
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["crm-contacts"] }),
      qc.invalidateQueries({ queryKey: ["crm-leads"] }),
      qc.invalidateQueries({ queryKey: ["crm-quotes"] }),
    ]);
  };
  const createContact = useMutation({
    mutationFn: () =>
      apiRequest<Contact>("/crm/contacts", {
        method: "POST",
        body: { ...contact, branch_id: getActiveBranchId() },
      }),
    onSuccess: async () => {
      toast.success("Customer contact created");
      setContact({ full_name: "", email: "", phone: "", company: "", notes: "" });
      await refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const createLead = useMutation({
    mutationFn: () => {
      const linkedContact = contacts.data?.find((item) => String(item.id) === lead.contact_id);
      return apiRequest<Lead>("/crm/leads", {
        method: "POST",
        body: {
          title: lead.title,
          contact_id: lead.contact_id ? Number(lead.contact_id) : null,
          branch_id: linkedContact ? linkedContact.branch_id : getActiveBranchId(),
          source: lead.source,
          stage: "new",
          estimated_value: lead.estimated_value,
          currency: lead.currency,
          next_step: lead.next_step,
        },
      });
    },
    onSuccess: async () => {
      toast.success("Lead added to the sales pipeline");
      setLead({
        title: "",
        contact_id: "",
        estimated_value: "0",
        currency: "KES",
        source: "website",
        next_step: "",
      });
      await refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const createQuote = useMutation({
    mutationFn: () => {
      const selectedContact = contacts.data?.find((item) => String(item.id) === quote.contact_id);
      if (!selectedContact) throw new Error("Select a customer contact");
      return apiRequest("/crm/quotes", {
        method: "POST",
        body: {
          contact_id: Number(quote.contact_id),
          lead_id: quote.lead_id ? Number(quote.lead_id) : null,
          branch_id: selectedContact.branch_id ?? null,
          quote_number: quote.quote_number,
          currency: quote.currency,
          issue_date: quote.issue_date,
          valid_until: quote.valid_until,
          lines: [
            {
              description: quote.description,
              quantity: quote.quantity,
              unit_price: quote.unit_price,
              tax_rate: quote.tax_rate,
            },
          ],
        },
      });
    },
    onSuccess: async () => {
      toast.success("Quotation saved as a draft");
      await refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const transition = useMutation({
    mutationFn: ({
      id,
      action,
    }: {
      id: number;
      action: "issue" | "accept" | "reject" | "convert-to-order";
    }) =>
      apiRequest(
        "/crm/quotes/" + id + (action === "convert-to-order" ? "/convert-to-order" : "/" + action),
        { method: "POST", body: {} },
      ),
    onSuccess: async (result, variables) => {
      toast.success(
        variables.action === "convert-to-order"
          ? "Accepted quotation converted to a sales order"
          : "Quotation status updated",
      );
      await refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const selectedContact = contacts.data?.find((item) => String(item.id) === quote.contact_id);
  const loading = contacts.isPending || leads.isPending || quotes.isPending;
  const errors = [contacts, leads, quotes].filter((query) => query.isError);
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Sales & customer operations"
        title="CRM and quotations."
        intro="Manage customer contacts, qualify leads and issue server-calculated quotations inside your existing organisation and branch permissions."
      />
      <Section className="max-w-6xl">
        {loading && <p className="text-sm text-muted-foreground">Loading your CRM records…</p>}
        {errors.map((query, index) => (
          <p key={index} role="alert" className="mb-3 text-sm text-destructive">
            {describeApiError(query.error)}
          </p>
        ))}
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Customer contacts</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Contacts are stored under the active organisation and branch.
            </p>
            <form
              className="mt-4 grid gap-3 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                createContact.mutate();
              }}
            >
              <label className="text-sm">
                Full name
                <input
                  required
                  minLength={2}
                  value={contact.full_name}
                  onChange={(event) => setContact({ ...contact, full_name: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm">
                Company
                <input
                  value={contact.company}
                  onChange={(event) => setContact({ ...contact, company: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm">
                Email
                <input
                  type="email"
                  value={contact.email}
                  onChange={(event) => setContact({ ...contact, email: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm">
                Phone
                <input
                  value={contact.phone}
                  onChange={(event) => setContact({ ...contact, phone: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <Button
                className="sm:col-span-2"
                disabled={createContact.isPending || !contact.full_name.trim()}
              >
                Add contact
              </Button>
            </form>
            <div className="mt-5 space-y-2">
              {(contacts.data ?? []).slice(0, 8).map((item) => (
                <div key={item.id} className="rounded-lg border p-3 text-sm">
                  <p className="font-medium">{item.full_name}</p>
                  <p className="text-muted-foreground">
                    {[item.company, item.email, item.phone].filter(Boolean).join(" · ")}
                  </p>
                </div>
              ))}
              {!contacts.isPending && !contacts.isError && !contacts.data?.length && (
                <p className="text-sm text-muted-foreground">No contacts yet.</p>
              )}
            </div>
          </section>
          <section className="rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Sales pipeline</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Create a lead linked to a customer contact.
            </p>
            <form
              className="mt-4 grid gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                createLead.mutate();
              }}
            >
              <label className="text-sm">
                Opportunity title
                <input
                  required
                  minLength={2}
                  value={lead.title}
                  onChange={(event) => setLead({ ...lead, title: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm">
                Customer contact
                <select
                  value={lead.contact_id}
                  onChange={(event) => setLead({ ...lead, contact_id: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                >
                  <option value="">No linked contact</option>
                  {(contacts.data ?? []).map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.full_name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="text-sm">
                  Estimated value
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={lead.estimated_value}
                    onChange={(event) => setLead({ ...lead, estimated_value: event.target.value })}
                    className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  />
                </label>
                <label className="text-sm">
                  Currency
                  <input
                    maxLength={3}
                    value={lead.currency}
                    onChange={(event) =>
                      setLead({ ...lead, currency: event.target.value.toUpperCase() })
                    }
                    className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  />
                </label>
              </div>
              <label className="text-sm">
                Next step
                <input
                  value={lead.next_step}
                  onChange={(event) => setLead({ ...lead, next_step: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <Button disabled={createLead.isPending || !lead.title.trim()}>Create lead</Button>
            </form>
            <div className="mt-5 space-y-2">
              {(leads.data ?? []).slice(0, 8).map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap justify-between gap-2 rounded-lg border p-3 text-sm"
                >
                  <span className="font-medium">{item.title}</span>
                  <span className="rounded-full border px-2 py-1 text-xs capitalize">
                    {item.stage}
                  </span>
                </div>
              ))}
              {!leads.isPending && !leads.isError && !leads.data?.length && (
                <p className="text-sm text-muted-foreground">No leads yet.</p>
              )}
            </div>
          </section>
        </div>
        <section className="mt-6 rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">Create quotation</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            The FastAPI service validates customer/lead/branch ownership and calculates totals using
            decimal arithmetic.
          </p>
          <form
            className="mt-4 grid gap-3 md:grid-cols-2"
            onSubmit={(event) => {
              event.preventDefault();
              createQuote.mutate();
            }}
          >
            <label className="text-sm">
              Customer contact
              <select
                required
                value={quote.contact_id}
                onChange={(event) =>
                  setQuote({
                    ...quote,
                    contact_id: event.target.value,
                    lead_id: "",
                    currency: "KES",
                  })
                }
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">Choose contact</option>
                {(contacts.data ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.full_name} · {item.company || "Individual"}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              Linked sales lead
              <select
                value={quote.lead_id}
                onChange={(event) => setQuote({ ...quote, lead_id: event.target.value })}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">No linked lead</option>
                {(leads.data ?? [])
                  .filter(
                    (item) =>
                      !quote.contact_id ||
                      !item.contact_id ||
                      String(item.contact_id) === quote.contact_id,
                  )
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.title}
                    </option>
                  ))}
              </select>
            </label>
            <label className="text-sm">
              Quote number
              <input
                required
                minLength={2}
                value={quote.quote_number}
                onChange={(event) => setQuote({ ...quote, quote_number: event.target.value })}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Currency
              <input
                required
                pattern="[A-Z]{3}"
                maxLength={3}
                value={quote.currency}
                onChange={(event) =>
                  setQuote({ ...quote, currency: event.target.value.toUpperCase() })
                }
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Issue date
              <input
                type="date"
                required
                value={quote.issue_date}
                onChange={(event) => setQuote({ ...quote, issue_date: event.target.value })}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Valid until
              <input
                type="date"
                required
                value={quote.valid_until}
                onChange={(event) => setQuote({ ...quote, valid_until: event.target.value })}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm md:col-span-2">
              Line description
              <input
                required
                minLength={2}
                value={quote.description}
                onChange={(event) => setQuote({ ...quote, description: event.target.value })}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <div className="grid gap-3 sm:grid-cols-3 md:col-span-2">
              <label className="text-sm">
                Quantity
                <input
                  type="number"
                  min="0.001"
                  step="0.001"
                  value={quote.quantity}
                  onChange={(event) => setQuote({ ...quote, quantity: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm">
                Unit price
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={quote.unit_price}
                  onChange={(event) => setQuote({ ...quote, unit_price: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="text-sm">
                Tax rate %
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  value={quote.tax_rate}
                  onChange={(event) => setQuote({ ...quote, tax_rate: event.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
            </div>
            {selectedContact && (
              <p className="text-xs text-muted-foreground md:col-span-2">
                Branch: {selectedContact.branch_id ?? "Organisation-wide"} · The quote must use this
                customer's branch and the organisation's configured base currency.
              </p>
            )}
            <Button
              className="md:col-span-2"
              disabled={
                createQuote.isPending ||
                !quote.contact_id ||
                Number(quote.unit_price) <= 0 ||
                new Date(quote.valid_until) < new Date(quote.issue_date)
              }
            >
              Save quotation draft
            </Button>
          </form>
        </section>
        <section className="mt-6 rounded-xl border bg-card p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">Quotation register</h2>
            <Button size="sm" variant="outline" onClick={() => void refresh()}>
              Refresh
            </Button>
          </div>
          <div className="mt-4 space-y-3">
            {(quotes.data ?? []).map((item) => (
              <article
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4"
              >
                <div>
                  <p className="font-semibold">{item.quote_number}</p>
                  <p className="text-sm text-muted-foreground">
                    {item.currency} {item.total} · Valid until {item.valid_until}
                  </p>
                  <span className="text-xs capitalize">{item.status.replaceAll("_", " ")}</span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {item.status === "draft" && (
                    <Button
                      size="sm"
                      onClick={() => transition.mutate({ id: item.id, action: "issue" })}
                    >
                      Issue
                    </Button>
                  )}
                  {item.status === "issued" && (
                    <>
                      <Button
                        size="sm"
                        onClick={() => transition.mutate({ id: item.id, action: "accept" })}
                      >
                        Accept
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => transition.mutate({ id: item.id, action: "reject" })}
                      >
                        Reject
                      </Button>
                    </>
                  )}
                  {item.status === "accepted" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => transition.mutate({ id: item.id, action: "convert-to-order" })}
                    >
                      Convert to order
                    </Button>
                  )}
                </div>
              </article>
            ))}
            {!quotes.isPending && !quotes.isError && !quotes.data?.length && (
              <p className="text-sm text-muted-foreground">No quotations created yet.</p>
            )}
          </div>
        </section>
        <p className="mt-4 text-xs text-muted-foreground">
          Issuing a quote changes its workflow status; it does not automatically email it.
          Converting an accepted quote creates an internal sales order, not inventory reservations,
          invoices or payment settlement. Those require the connected fulfilment and accounting
          workflows.
        </p>
      </Section>
    </SiteLayout>
  );
}
