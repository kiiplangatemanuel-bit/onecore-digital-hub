import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, LifeBuoy, MessageSquare, RefreshCw, Send } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { api, apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";

type TicketMessage = { id: number; author_name: string; body: string; is_staff: boolean; created_at: string };
type Ticket = {
  ticket_number: string; subject: string; category: string; status: string; priority: string;
  contact_name: string; contact_email: string; organization_id: number | null;
  created_at: string; updated_at: string; messages?: TicketMessage[];
};

const statusLabel = (status: string) => status.replaceAll("_", " ");

export const Route = createFileRoute("/app/support")({
  head: () => pageHead({ title: "Organization support centre", description: "Create and track support requests for your organization.", path: "/app/support", noindex: true }),
  component: OrganizationSupport,
});

function OrganizationSupport() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const client = useQueryClient();
  const me = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  const [selected, setSelected] = useState("");
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState("technical");
  const [message, setMessage] = useState("");
  const [contactName, setContactName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [reply, setReply] = useState("");

  const tickets = useQuery({
    queryKey: ["organization-support-tickets", organizationId],
    queryFn: () => apiRequest<Ticket[]>("/support/tickets"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const detail = useQuery({
    queryKey: ["organization-support-ticket", organizationId, selected],
    queryFn: () => apiRequest<Ticket>(`/support/tickets/${encodeURIComponent(selected)}`),
    enabled: !!token && !!organizationId && !!selected,
    retry: false,
  });
  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["organization-support-tickets", organizationId] }),
      client.invalidateQueries({ queryKey: ["organization-support-ticket", organizationId, selected] }),
    ]);
  };
  const create = useMutation({
    mutationFn: () => apiRequest<Ticket>("/support/tickets", {
      method: "POST",
      body: {
        subject: subject.trim(), category, message: message.trim(),
        contact_name: (contactName.trim() || me.data?.full_name || me.data?.email || "").trim(), contact_email: (me.data?.email ?? "").trim().toLowerCase(),
        contact_phone: "", organization_id: organizationId,
      },
    }),
    onSuccess: async (ticket) => {
      toast.success("Support ticket created");
      setSubject(""); setMessage(""); setSelected(ticket.ticket_number);
      await refresh();
    },
    onError: error => toast.error(describeApiError(error)),
  });
  const sendReply = useMutation({
    mutationFn: () => apiRequest<Ticket>(`/support/tickets/${encodeURIComponent(selected)}/messages`, {
      method: "POST", body: { body: reply.trim() },
    }),
    onSuccess: async () => { setReply(""); toast.success("Reply sent"); await refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!organizationId) return toast.error("Select an organization first.");
    if (!me.data?.email || subject.trim().length < 4 || message.trim().length < 10 || (contactName.trim() || me.data?.full_name || me.data?.email || "").trim().length < 2) {
      return toast.error("Complete the contact details, a subject and a message of at least 10 characters.");
    }
    create.mutate();
  };
  const submitReply = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (reply.trim().length < 2) return toast.error("Write at least two characters.");
    sendReply.mutate();
  };

  if (!token) return <SiteLayout><Section><EmptyNotice title="Sign in required" body="Sign in to create and track organization support tickets." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /></Section></SiteLayout>;

  return <SiteLayout>
    <PageHero eyebrow="Organization support" title="Support centre" intro="Raise a request, follow its status and reply to the support team. Tickets are scoped to your organization membership.">
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4"/> Back to workspace</Link>
    </PageHero>
    <Section>
      {!organizationId ? <EmptyNotice title="Select an organization" body="Choose an organization before opening its support centre." action={<Link to="/app" className="text-primary underline">Open workspace</Link>}/> :
      <div className="grid gap-6">
        <div className="grid gap-6 xl:grid-cols-[minmax(260px,0.8fr)_minmax(0,1.2fr)]">
          <div className="space-y-5">
            <div className="flex items-center justify-between gap-2"><h2 className="font-semibold">Your organization tickets</h2><Button variant="outline" size="sm" onClick={() => void refresh()} disabled={tickets.isFetching}><RefreshCw className="mr-2 size-4"/>Refresh</Button></div>
            {tickets.isError && <p role="alert" className="rounded-md border p-3 text-sm text-destructive">{describeApiError(tickets.error)}</p>}
            {tickets.isPending ? <p className="text-sm text-muted-foreground">Loading tickets…</p> : (tickets.data ?? []).length === 0 ? <p className="rounded-lg border p-4 text-sm text-muted-foreground">No tickets are visible to this account yet.</p> :
              <div className="space-y-2">{(tickets.data ?? []).map(ticket => <button key={ticket.ticket_number} type="button" onClick={() => setSelected(ticket.ticket_number)} className={`w-full rounded-lg border p-3 text-left transition hover:bg-muted/50 ${selected === ticket.ticket_number ? "border-primary bg-muted/40" : ""}`}>
                <div className="flex items-start justify-between gap-2"><span className="font-medium">{ticket.subject}</span><span className="rounded-full bg-muted px-2 py-1 text-xs capitalize">{statusLabel(ticket.status)}</span></div>
                <p className="mt-1 text-xs text-muted-foreground">{ticket.ticket_number} · {new Date(ticket.updated_at).toLocaleString()}</p>
              </button>)}</div>}
            <form onSubmit={submit} className="space-y-3 rounded-xl border p-4">
              <div className="flex items-center gap-2"><LifeBuoy className="size-5"/><h3 className="font-semibold">Create a support ticket</h3></div>
              <label className="block text-sm">Your name<input required minLength={2} value={contactName || me.data?.full_name || ""} onChange={e=>setContactName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
              <label className="block text-sm">Signed-in work email<input required type="email" readOnly value={me.data?.email ?? ""} className="mt-1 h-10 w-full rounded-md border bg-muted px-3" />{me.isPending && <span className="text-xs text-muted-foreground">Loading account email…</span>}</label>
              <label className="block text-sm">Subject<input required minLength={4} value={subject} onChange={e=>setSubject(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
              <label className="block text-sm">Category<select value={category} onChange={e=>setCategory(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="technical">Technical issue</option><option value="account">Account access</option><option value="billing">Billing</option><option value="integration">Integration</option><option value="general">General</option><option value="security">Security</option></select></label>
              <label className="block text-sm">Describe the issue<textarea required minLength={10} rows={4} value={message} onChange={e=>setMessage(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3" /></label>
              <Button type="submit" disabled={create.isPending || me.isPending || !me.data?.email} className="w-full">{create.isPending ? "Creating…" : "Submit ticket"}</Button>
            </form>
          </div>
          <div className="min-w-0 rounded-xl border p-4 md:p-5">
            {!selected ? <div className="flex min-h-64 flex-col items-center justify-center text-center text-muted-foreground"><MessageSquare className="mb-3 size-8"/><p className="font-medium">Select a ticket to view its conversation</p><p className="mt-1 text-sm">Replies and status updates appear here.</p></div> :
              detail.isPending ? <p className="text-sm text-muted-foreground">Loading conversation…</p> :
              detail.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(detail.error)}</p> :
              <div className="space-y-4">
                <div className="border-b pb-3"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-semibold">{detail.data.subject}</h2><span className="rounded-full bg-muted px-2 py-1 text-xs capitalize">{statusLabel(detail.data.status)}</span></div><p className="mt-1 text-xs text-muted-foreground">{detail.data.ticket_number} · {detail.data.priority} priority</p></div>
                <div className="max-h-[520px] space-y-3 overflow-y-auto">{(detail.data.messages ?? []).map(item => <div key={item.id} className={`max-w-[92%] rounded-lg p-3 ${item.is_staff ? "ml-auto bg-primary/10" : "bg-muted"}`}><div className="flex justify-between gap-3 text-xs text-muted-foreground"><span>{item.is_staff ? "OneCore Support" : item.author_name}</span><span>{new Date(item.created_at).toLocaleString()}</span></div><p className="mt-2 whitespace-pre-wrap text-sm">{item.body}</p></div>)}</div>
                {["resolved","closed"].includes(detail.data.status) ? <p className="rounded-md bg-muted p-3 text-sm text-muted-foreground">This ticket is closed. Create a new ticket if you need further help.</p> :
                  <form onSubmit={submitReply} className="flex items-end gap-2 border-t pt-4"><label className="min-w-0 flex-1 text-sm">Your reply<textarea rows={3} value={reply} onChange={e=>setReply(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3" placeholder="Add information for the support team…" /></label><Button type="submit" disabled={sendReply.isPending || !reply.trim()}><Send className="mr-2 size-4"/>Send</Button></form>}
              </div>}
          </div>
        </div>
      </div>}
    </Section>
  </SiteLayout>;
}
