import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Row = Record<string, any>;
type Source = "organization" | "authenticated" | "public";
const sources: { id: Source; label: string }[] = [
  { id: "organization", label: "Organization users" },
  { id: "authenticated", label: "Signed-in users" },
  { id: "public", label: "Public visitors" },
];
const statuses = [
  "pending_verification",
  "open",
  "assigned",
  "in_progress",
  "waiting_on_customer",
  "waiting_on_internal",
  "escalated",
  "resolved",
  "closed",
  "reopened",
  "rejected",
];

export function SupportInbox({ canManage = false }: { canManage?: boolean }) {
  const qc = useQueryClient();
  const [source, setSource] = useState<Source>("organization");
  const [selected, setSelected] = useState("");
  const [reply, setReply] = useState("");
  const [internalNote, setInternalNote] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [search, setSearch] = useState("");
  const [assignee, setAssignee] = useState("");
  const queue = useQuery({
    queryKey: [
      "superadmin-support-tickets",
      source,
      statusFilter,
      priorityFilter,
      categoryFilter,
      search,
    ],
    queryFn: () =>
      apiRequest<Row[]>(
        `/support/admin/tickets?source=${source}&limit=250${statusFilter ? `&status=${statusFilter}` : ""}${priorityFilter ? `&priority=${priorityFilter}` : ""}${categoryFilter ? `&category=${categoryFilter}` : ""}${search.trim() ? `&search=${encodeURIComponent(search.trim())}` : ""}`,
      ),
    retry: false,
  });
  const notifications = useQuery({
    queryKey: ["superadmin-support-notifications"],
    queryFn: () =>
      apiRequest<{ unread_count: number; items: Row[] }>("/support/admin/notifications"),
    retry: false,
  });
  const failedEmails = useQuery({
    queryKey: ["superadmin-support-email-failures"],
    queryFn: () => apiRequest<Row[]>("/support/admin/email-outbox?status=failed&limit=20"),
    retry: false,
  });
  const report = useQuery({
    queryKey: ["superadmin-support-report"],
    queryFn: () => apiRequest<Row>("/support/admin/reports/summary"),
    retry: false,
  });
  const events = useQuery({
    queryKey: ["superadmin-support-events", selected],
    queryFn: () =>
      apiRequest<Row[]>(`/support/admin/tickets/${encodeURIComponent(selected)}/events`),
    enabled: !!selected,
    retry: false,
  });
  const ticket = useQuery({
    queryKey: ["superadmin-support-ticket", selected],
    queryFn: () => apiRequest<Row>(`/support/admin/tickets/${encodeURIComponent(selected)}`),
    enabled: !!selected,
    retry: false,
  });
  async function refresh() {
    await qc.invalidateQueries({ queryKey: ["superadmin-support-tickets"] });
    if (selected) {
      await qc.invalidateQueries({ queryKey: ["superadmin-support-ticket", selected] });
      await qc.invalidateQueries({ queryKey: ["superadmin-support-events", selected] });
    }
    await qc.invalidateQueries({ queryKey: ["superadmin-support-notifications"] });
  }
  async function sendReply(e: React.FormEvent) {
    if (!canManage) {
      toast.error("Your support role is read-only.");
      return;
    }
    e.preventDefault();
    if (reply.trim().length < 2) return;
    try {
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}/messages`, {
        method: "POST",
        body: { body: reply.trim() },
      });
      setReply("");
      toast.success("Support reply sent");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function addInternalNote(e: React.FormEvent) {
    if (!canManage) {
      toast.error("Your support role is read-only.");
      return;
    }
    e.preventDefault();
    if (internalNote.trim().length < 2) return;
    try {
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}/notes`, {
        method: "POST",
        body: { body: internalNote.trim() },
      });
      setInternalNote("");
      toast.success("Internal note added");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function changePriority(priority: string) {
    if (!canManage) {
      toast.error("Your support role is read-only.");
      return;
    }
    if (!selected || !ticket.data) return;
    const entered = window.prompt("Reason for priority change (minimum four characters):");
    if (!entered || entered.trim().length < 4) {
      toast.error("A meaningful reason is required.");
      return;
    }
    try {
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}`, {
        method: "PATCH",
        body: { status: ticket.data.status, priority, reason: entered.trim() },
      });
      toast.success("Ticket priority updated");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function assignTicket() {
    if (!canManage) {
      toast.error("Your support role is read-only.");
      return;
    }
    if (!selected || !assignee.trim()) return;
    const entered = window.prompt("Reason for ticket assignment (minimum four characters):");
    if (!entered || entered.trim().length < 4) {
      toast.error("A meaningful reason is required.");
      return;
    }
    try {
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}`, {
        method: "PATCH",
        body: {
          status: ticket.data?.status,
          assigned_to_user_id: Number(assignee),
          reason: entered.trim(),
        },
      });
      toast.success("Ticket assigned");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function retryEmail(id: number) {
    if (!canManage) {
      toast.error("Your support role is read-only.");
      return;
    }
    try {
      await apiRequest(`/support/admin/email-outbox/${id}/retry`, { method: "POST" });
      toast.success("Email delivery requeued");
      await qc.invalidateQueries({ queryKey: ["superadmin-support-email-failures"] });
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function markNotificationRead(id: number) {
    try {
      await apiRequest(`/support/admin/notifications/${id}/read`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["superadmin-support-notifications"] });
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function changeStatus(status: string) {
    if (!canManage) {
      toast.error("Your support role is read-only.");
      return;
    }
    if (!selected) return;
    const entered = window.prompt("Enter the reason for this status change:");
    if (!entered || entered.trim().length < 4) {
      toast.error("A reason of at least four characters is required.");
      return;
    }
    const reason = entered.trim();
    try {
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}`, {
        method: "PATCH",
        body: { status, reason },
      });
      toast.success("Ticket status updated");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
      <section className="rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Support inbox</h2>
            <p className="text-xs text-muted-foreground">
              {notifications.data?.unread_count ?? 0} unread support notifications
            </p>
          </div>
          <Button size="sm" variant="outline" onClick={refresh} disabled={queue.isFetching}>
            Refresh
          </Button>
        </div>
        {report.data && (
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Total tickets</p>
              <p className="text-xl font-semibold">{report.data.total_tickets}</p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Open tickets</p>
              <p className="text-xl font-semibold">{report.data.open_tickets}</p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Response SLA breaches</p>
              <p className="text-xl font-semibold">{report.data.first_response_sla_breaches}</p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Resolution SLA breaches</p>
              <p className="text-xl font-semibold">{report.data.resolution_sla_breaches}</p>
            </div>
          </div>
        )}
        {!!failedEmails.data?.length && (
          <div className="mt-3 rounded-lg border border-destructive/30 p-3">
            <h3 className="text-sm font-semibold">
              Failed support emails · {failedEmails.data.length}
            </h3>
            <div className="mt-2 space-y-2">
              {failedEmails.data.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 text-xs"
                >
                  <span>
                    Ticket #{item.ticket_id} · {item.recipient_email} · {item.attempts} attempts ·{" "}
                    {item.last_error}
                  </span>
                  {canManage && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => retryEmail(Number(item.id))}
                    >
                      Retry
                    </Button>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
        {notifications.data?.items?.length ? (
          <div className="mt-3 max-h-40 space-y-1 overflow-y-auto rounded-lg bg-muted/30 p-2">
            {notifications.data.items.slice(0, 8).map((item) => (
              <div key={item.id} className="flex items-center justify-between gap-2 text-xs">
                <span className={item.is_read ? "text-muted-foreground" : "font-semibold"}>
                  {item.title}: {item.message}
                </span>
                {!item.is_read && (
                  <button
                    className="shrink-0 underline"
                    onClick={() => markNotificationRead(item.id)}
                  >
                    Mark read
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : null}
        <div
          className="mt-4 flex flex-wrap gap-2"
          role="tablist"
          aria-label="Support ticket source"
        >
          {sources.map((item) => (
            <button
              key={item.id}
              role="tab"
              aria-selected={source === item.id}
              onClick={() => {
                setSource(item.id);
                setSelected("");
              }}
              className={
                "rounded-md border px-3 py-2 text-xs " +
                (source === item.id
                  ? "border-primary bg-primary text-primary-foreground"
                  : "bg-background")
              }
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="mt-3 grid gap-2 sm:grid-cols-4">
          <input
            aria-label="Search tickets"
            placeholder="Search reference, subject or email"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-9 rounded-md border bg-background px-2 text-xs"
          />
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-md border bg-background px-2 text-xs"
          >
            <option value="">All statuses</option>
            {statuses.map((x) => (
              <option key={x} value={x}>
                {x.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="h-9 rounded-md border bg-background px-2 text-xs"
          >
            <option value="">All priorities</option>
            {["low", "normal", "high", "urgent"].map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="h-9 rounded-md border bg-background px-2 text-xs"
          >
            <option value="">All categories</option>
            {["technical", "account", "billing", "integration", "security", "general"].map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
        </div>
        {queue.isPending ? (
          <p className="py-6 text-sm text-muted-foreground">Loading tickets…</p>
        ) : queue.isError ? (
          <p role="alert" className="py-6 text-sm text-destructive">
            {describeApiError(queue.error)}
          </p>
        ) : !queue.data?.length ? (
          <p className="py-6 text-sm text-muted-foreground">No tickets in this queue.</p>
        ) : (
          <div className="mt-3 max-h-[680px] space-y-2 overflow-y-auto">
            {queue.data.map((row) => (
              <button
                key={row.ticket_number}
                onClick={() => setSelected(String(row.ticket_number))}
                className={
                  "w-full rounded-lg border p-3 text-left " +
                  (selected === row.ticket_number
                    ? "border-primary bg-primary/5"
                    : "hover:bg-muted/50")
                }
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-mono text-xs">{row.ticket_number}</span>
                  <span className="text-[11px] capitalize text-muted-foreground">
                    {String(row.status).replaceAll("_", " ")}
                  </span>
                </div>
                <p className="mt-1 text-sm font-semibold">{row.subject}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {row.contact_name} · {row.contact_email}
                </p>
                {row.organization_id && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    Organization ID: {row.organization_id}
                  </p>
                )}
              </button>
            ))}
          </div>
        )}
      </section>
      <section className="rounded-xl border bg-card p-4">
        {!selected ? (
          <p className="py-10 text-center text-sm text-muted-foreground">
            Select a ticket to review its conversation and respond.
          </p>
        ) : ticket.isPending ? (
          <p className="py-10 text-sm text-muted-foreground">Loading ticket conversation…</p>
        ) : ticket.isError ? (
          <p role="alert" className="py-10 text-sm text-destructive">
            {describeApiError(ticket.error)}
          </p>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-mono text-xs text-muted-foreground">
                  {ticket.data.ticket_number}
                </p>
                <h2 className="mt-1 text-lg font-semibold">{ticket.data.subject}</h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  {ticket.data.contact_name} · {ticket.data.contact_email}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Module: {ticket.data.module_key ?? "general"} · Branch:{" "}
                  {ticket.data.branch_id ?? "All branches"}
                </p>
              </div>
              <span className="rounded-full border px-2 py-1 text-xs capitalize">
                {ticket.data.source}
              </span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm">
                Status
                <select
                  value={ticket.data.status}
                  onChange={(e) => changeStatus(e.target.value)}
                  disabled={!canManage}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                >
                  {statuses.map((value) => (
                    <option key={value} value={value}>
                      {value.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
              <div className="text-sm">
                <span className="block">Category / priority</span>
                <p className="mt-1 text-xs text-muted-foreground">{ticket.data.category}</p>
                <select
                  aria-label="Ticket priority"
                  value={ticket.data.priority}
                  onChange={(e) => changePriority(e.target.value)}
                  disabled={!canManage}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                >
                  {["low", "normal", "high", "urgent"].map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-xs text-muted-foreground">
                  SLA due:{" "}
                  {ticket.data.sla_due_at
                    ? new Date(ticket.data.sla_due_at).toLocaleString()
                    : "Not configured"}{" "}
                  {ticket.data.sla_breached ? "· BREACHED" : ""}
                </p>
              </div>
              {canManage && (
                <div className="flex gap-2">
                  <input
                    aria-label="Support agent user ID"
                    inputMode="numeric"
                    placeholder="Agent user ID"
                    value={assignee || String(ticket.data.assigned_to_user_id ?? "")}
                    onChange={(e) => setAssignee(e.target.value)}
                    className="h-10 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    onClick={assignTicket}
                    disabled={!assignee.trim()}
                  >
                    Assign
                  </Button>
                </div>
              )}
            </div>
            <div className="max-h-[430px] space-y-3 overflow-y-auto rounded-lg border p-3">
              {(ticket.data.messages ?? []).map((message: Row) => (
                <article key={message.id} className="rounded-md bg-muted/50 p-3">
                  <div className="flex justify-between gap-2 text-xs text-muted-foreground">
                    <span>
                      {message.author_name}
                      {message.is_internal
                        ? " · INTERNAL NOTE"
                        : message.is_staff
                          ? " · OneCore Support"
                          : ""}
                    </span>
                    <time>{new Date(message.created_at).toLocaleString()}</time>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-sm">{message.body}</p>
                </article>
              ))}
            </div>
            {canManage && (
              <form onSubmit={sendReply} className="space-y-2">
                <label className="block text-sm font-medium" htmlFor="support-admin-reply">
                  Reply to requester
                </label>
                <textarea
                  id="support-admin-reply"
                  required
                  minLength={2}
                  rows={4}
                  value={reply}
                  onChange={(e) => setReply(e.target.value)}
                  className="w-full rounded-md border bg-background p-3 text-sm"
                />
                <Button type="submit" disabled={!reply.trim() || ticket.isFetching}>
                  Send reply
                </Button>
              </form>
            )}
            <div className="rounded-lg border p-3">
              <h3 className="text-sm font-semibold">Ticket activity</h3>
              <div className="mt-2 space-y-1">
                {(events.data ?? []).map((event: Row) => (
                  <p key={event.id} className="text-xs text-muted-foreground">
                    {event.event_type}: {event.previous_value} → {event.new_value} ·{" "}
                    {new Date(event.created_at).toLocaleString()}{" "}
                    {event.reason ? `· ${event.reason}` : ""}
                  </p>
                ))}
              </div>
            </div>
            {canManage && (
              <form
                onSubmit={addInternalNote}
                className="space-y-2 rounded-lg border border-dashed p-3"
              >
                <label className="block text-sm font-medium" htmlFor="support-admin-note">
                  Internal note (visible only to authorised support staff)
                </label>
                <textarea
                  id="support-admin-note"
                  minLength={2}
                  rows={3}
                  value={internalNote}
                  onChange={(e) => setInternalNote(e.target.value)}
                  className="w-full rounded-md border bg-background p-3 text-sm"
                />
                <Button
                  type="submit"
                  variant="outline"
                  disabled={!internalNote.trim() || ticket.isFetching}
                >
                  Add internal note
                </Button>
              </form>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
