import { useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import {
  api,
  apiRequest,
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type SupportMessage = {
  id: number;
  author_name: string;
  body: string;
  is_staff: boolean;
  created_at: string;
};

type SupportAttachment = {
  id: number;
  file_name: string;
  content_type: string;
  size_bytes: number;
  status: string;
  scan_result?: string | null;
};

type SupportTicket = {
  ticket_number: string;
  subject: string;
  category: string;
  status: string;
  priority: string;
  contact_name: string;
  contact_email: string;
  organization_id: number | null;
  branch_id?: string | null;
  module_key?: string | null;
  created_at: string;
  updated_at: string;
  messages?: SupportMessage[];
  attachments?: SupportAttachment[];
};

export const Route = createFileRoute("/app/support")({
  head: () =>
    pageHead({
      title: "Support centre",
      description: "Submit and track support tickets.",
      path: "/app/support",
      noindex: true,
    }),
  component: SupportWorkspace,
});

function SupportWorkspace() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const queryClient = useQueryClient();
  const session = useQuery({
    queryKey: ["current-user"],
    queryFn: api.me,
    enabled: !!token,
    retry: false,
  });
  const notifications = useQuery({
    queryKey: ["my-support-notifications", organizationId],
    queryFn: api.mySupportNotifications,
    enabled: !!token && session.isSuccess,
    retry: false,
  });
  const branches = useQuery({
    queryKey: ["support-branches", organizationId],
    queryFn: () => apiRequest<Array<{ id: string; code: string; name: string }>>("/branches"),
    enabled: !!token && !!organizationId && session.isSuccess,
    retry: false,
  });
  const tickets = useQuery({
    queryKey: ["my-support-tickets", organizationId],
    queryFn: api.mySupportTickets,
    enabled: !!token && session.isSuccess,
    retry: false,
  });

  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState("technical");
  const [priority, setPriority] = useState("normal");
  const [moduleKey, setModuleKey] = useState("general");
  const [branchId, setBranchId] = useState("");
  const [message, setMessage] = useState("");
  const [selectedTicket, setSelectedTicket] = useState("");
  const [reply, setReply] = useState("");
  const [attachmentFile, setAttachmentFile] = useState<File | null>(null);
  const [attachmentBusy, setAttachmentBusy] = useState(false);
  const [feedbackRating, setFeedbackRating] = useState(5);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [reopenReason, setReopenReason] = useState("");

  const detail = useQuery({
    queryKey: ["my-support-ticket", organizationId, selectedTicket],
    queryFn: () =>
      apiRequest<SupportTicket>(`/support/tickets/${encodeURIComponent(selectedTicket)}`),
    enabled: !!token && session.isSuccess && !!selectedTicket,
    retry: false,
  });

  const create = useMutation({
    mutationFn: () =>
      apiRequest<SupportTicket>("/support/tickets", {
        method: "POST",
        body: {
          subject: subject.trim(),
          category,
          priority,
          module_key: moduleKey,
          branch_id: branchId || null,
          message: message.trim(),
          contact_name: session.data?.full_name || session.data?.email || "Customer",
          contact_email: session.data?.email || "",
          contact_phone: "",
          organization_id: organizationId ? Number(organizationId) : null,
        },
      }),
    onSuccess: async (ticket) => {
      setSubject("");
      setMessage("");
      setSelectedTicket(ticket.ticket_number);
      toast.success("Support request submitted");
      await queryClient.invalidateQueries({
        queryKey: ["my-support-tickets"],
      });
      await queryClient.invalidateQueries({
        queryKey: ["my-support-ticket"],
      });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  async function uploadAttachment() {
    if (!detail.data || !attachmentFile) return;
    if (attachmentFile.size > 10 * 1024 * 1024) {
      toast.error("Attachments must be 10 MB or smaller.");
      return;
    }
    if (
      !["application/pdf", "image/jpeg", "image/png", "text/plain", "text/csv"].includes(
        attachmentFile.type,
      )
    ) {
      toast.error("Upload a PDF, JPG, PNG, TXT or CSV file.");
      return;
    }
    setAttachmentBusy(true);
    try {
      const intent = await apiRequest<{
        id: number;
        upload_url: string;
        method: "PUT";
        required_headers: Record<string, string>;
      }>(`/support/tickets/${encodeURIComponent(detail.data.ticket_number)}/attachments`, {
        method: "POST",
        body: {
          file_name: attachmentFile.name,
          content_type: attachmentFile.type,
          size_bytes: attachmentFile.size,
        },
      });
      const uploaded = await fetch(intent.upload_url, {
        method: intent.method,
        headers: intent.required_headers,
        body: attachmentFile,
      });
      if (!uploaded.ok)
        throw new Error(
          "Private attachment upload failed. Check storage configuration and try again.",
        );
      await apiRequest(
        `/support/tickets/${encodeURIComponent(detail.data.ticket_number)}/attachments/${intent.id}/complete`,
        { method: "POST" },
      );
      setAttachmentFile(null);
      await queryClient.invalidateQueries({
        queryKey: ["my-support-ticket", organizationId, selectedTicket],
      });
      toast.success("Attachment uploaded and submitted for security scanning.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setAttachmentBusy(false);
    }
  }
  async function downloadAttachment(id: number) {
    if (!detail.data) return;
    try {
      const result = await apiRequest<{ download_url: string; expires_in: number }>(
        `/support/tickets/${encodeURIComponent(detail.data.ticket_number)}/attachments/${id}/download`,
      );
      window.location.assign(result.download_url);
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  const sendReply = useMutation({
    mutationFn: () =>
      apiRequest<SupportTicket>(`/support/tickets/${encodeURIComponent(selectedTicket)}/messages`, {
        method: "POST",
        body: { body: reply.trim() },
      }),
    onSuccess: async (ticket) => {
      setReply("");
      queryClient.setQueryData(["my-support-ticket", organizationId, selectedTicket], ticket);
      await queryClient.invalidateQueries({
        queryKey: ["my-support-tickets"],
      });
      toast.success("Reply sent");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  async function markNotificationRead(id: number) {
    try {
      await api.markMySupportNotificationRead(id);
      await queryClient.invalidateQueries({
        queryKey: ["my-support-notifications", organizationId],
      });
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function submitFeedback() {
    if (!currentTicket) return;
    try {
      const updated = (await api.submitMySupportFeedback(
        currentTicket.ticket_number,
        feedbackRating,
        feedbackComment,
      )) as SupportTicket;
      queryClient.setQueryData(["my-support-ticket", organizationId, selectedTicket], updated);
      toast.success("Thank you for your feedback.");
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function reopenTicket() {
    if (!currentTicket || reopenReason.trim().length < 5) return;
    try {
      const updated = (await api.reopenMySupportTicket(
        currentTicket.ticket_number,
        reopenReason.trim(),
      )) as SupportTicket;
      queryClient.setQueryData(["my-support-ticket", organizationId, selectedTicket], updated);
      setReopenReason("");
      toast.success("Ticket reopened.");
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (subject.trim().length < 4 || message.trim().length < 20) {
      toast.error("Enter a subject and at least 20 characters describing the issue.");
      return;
    }
    create.mutate();
  }

  function submitReply(e: FormEvent) {
    e.preventDefault();
    if (reply.trim().length < 2) {
      toast.error("Enter a reply before sending.");
      return;
    }
    sendReply.mutate();
  }

  const currentTicket = detail.data;
  const isClosed =
    currentTicket?.status === "resolved" ||
    currentTicket?.status === "closed" ||
    currentTicket?.status === "rejected";

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Customer workspace"
        title="Support centre"
        intro="Submit a request, follow every update and reply to the support team."
      />
      <Section>
        {!token ? (
          <div className="rounded-xl border p-6">
            Sign in is required to access organization support tickets.{" "}
            <a className="text-primary underline" href="/login">
              Sign in
            </a>
          </div>
        ) : session.isPending ? (
          <p role="status" className="rounded-xl border p-6 text-sm text-muted-foreground">
            Verifying your account…
          </p>
        ) : session.isError ? (
          <div
            role="alert"
            className="rounded-xl border border-destructive/40 p-6 text-sm text-destructive"
          >
            {describeApiError(session.error)}
          </div>
        ) : (
          <div className="grid gap-6 xl:grid-cols-[minmax(280px,0.8fr)_minmax(0,1.2fr)]">
            <div className="space-y-6">
              {!!notifications.data?.unread_count && (
                <section className="rounded-xl border bg-card p-4">
                  <h2 className="font-semibold">
                    Support notifications · {notifications.data.unread_count} unread
                  </h2>
                  <div className="mt-2 space-y-2">
                    {notifications.data.items
                      .filter((item) => !item.is_read)
                      .slice(0, 5)
                      .map((item) => (
                        <div
                          key={String(item.id)}
                          className="flex items-start justify-between gap-2 text-sm"
                        >
                          <span>
                            {String(item.title)} — {String(item.message)}
                          </span>
                          <button
                            className="shrink-0 text-xs text-primary underline"
                            onClick={() => markNotificationRead(Number(item.id))}
                          >
                            Mark read
                          </button>
                        </div>
                      ))}
                  </div>
                </section>
              )}
              <form onSubmit={submit} className="space-y-4 rounded-xl border bg-card p-5">
                <div>
                  <h2 className="font-semibold">Create a support ticket</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Tell us what happened. Your request is linked to your selected organization.
                  </p>
                </div>
                <label className="block text-sm">
                  Subject
                  <input
                    required
                    minLength={4}
                    maxLength={180}
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="mt-1 h-11 w-full rounded-lg border bg-background px-3"
                  />
                </label>
                <label className="block text-sm">
                  Priority (subject to your role permissions)
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                    className="mt-1 h-11 w-full rounded-lg border bg-background px-3"
                  >
                    {["low", "normal", "high", "urgent"].map((x) => (
                      <option key={x} value={x}>
                        {x}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm">
                  Affected module
                  <select
                    value={moduleKey}
                    onChange={(e) => setModuleKey(e.target.value)}
                    className="mt-1 h-11 w-full rounded-lg border bg-background px-3"
                  >
                    {[
                      "general",
                      "billing",
                      "subscriptions",
                      "invoices",
                      "payments",
                      "finance",
                      "accounting",
                      "payroll",
                      "pos",
                      "inventory",
                      "procurement",
                      "school",
                      "healthcare",
                      "pharmacy",
                      "laboratory",
                      "sacco",
                      "property",
                      "hotel",
                      "restaurant",
                      "services",
                      "developer",
                    ].map((x) => (
                      <option key={x} value={x}>
                        {x.replaceAll("-", " ")}
                      </option>
                    ))}
                  </select>
                </label>
                {!!organizationId && (
                  <label className="block text-sm">
                    Affected branch (optional)
                    <select
                      value={branchId}
                      onChange={(e) => setBranchId(e.target.value)}
                      className="mt-1 h-11 w-full rounded-lg border bg-background px-3"
                    >
                      <option value="">All branches / not branch-specific</option>
                      {(branches.data ?? []).map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.code} · {b.name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="block text-sm">
                  Category
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="mt-1 h-11 w-full rounded-lg border bg-background px-3"
                  >
                    <option value="technical">Technical issue</option>
                    <option value="account">Account and access</option>
                    <option value="billing">Billing and payments</option>
                    <option value="integration">Integrations</option>
                    <option value="security">Security</option>
                    <option value="general">General enquiry</option>
                  </select>
                </label>
                <label className="block text-sm">
                  Description
                  <textarea
                    required
                    minLength={20}
                    maxLength={10000}
                    rows={5}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    className="mt-1 w-full rounded-lg border bg-background p-3"
                    placeholder="Describe the issue and any error messages."
                  />
                </label>
                <p className="text-xs text-muted-foreground">
                  Submitting as {session.data.email}
                  {organizationId ? " · selected organization" : " · personal account"}.
                </p>
                <Button type="submit" disabled={create.isPending} className="w-full">
                  {create.isPending ? "Submitting…" : "Submit support request"}
                </Button>
              </form>

              <section className="rounded-xl border bg-card p-5">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h2 className="font-semibold">Your support requests</h2>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Select a request to view its conversation and reply.
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => tickets.refetch()}
                    disabled={tickets.isFetching}
                  >
                    {tickets.isFetching ? "Refreshing…" : "Refresh"}
                  </Button>
                </div>
                {tickets.isPending ? (
                  <p className="mt-4 text-sm text-muted-foreground">Loading tickets…</p>
                ) : tickets.isError ? (
                  <div role="alert" className="mt-4 text-sm text-destructive">
                    {describeApiError(tickets.error)}{" "}
                    <button onClick={() => tickets.refetch()} className="underline">
                      Retry
                    </button>
                  </div>
                ) : !tickets.data?.length ? (
                  <p className="mt-5 rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
                    No support requests yet.
                  </p>
                ) : (
                  <div className="mt-4 space-y-2">
                    {tickets.data.map((ticket) => {
                      const item = ticket as unknown as SupportTicket;
                      const active = item.ticket_number === selectedTicket;
                      return (
                        <button
                          key={item.ticket_number}
                          type="button"
                          onClick={() => setSelectedTicket(item.ticket_number)}
                          aria-pressed={active}
                          className={`w-full rounded-lg border p-3 text-left transition hover:border-primary/60 ${active ? "border-primary bg-primary/5" : "bg-background"}`}
                        >
                          <span className="flex items-start justify-between gap-3">
                            <strong className="text-sm">{item.subject}</strong>
                            <span className="shrink-0 rounded-full border px-2 py-0.5 text-xs">
                              {item.status.replaceAll("_", " ")}
                            </span>
                          </span>
                          <span className="mt-1 block text-xs text-muted-foreground">
                            {item.ticket_number} · {item.category} · Updated{" "}
                            {new Date(item.updated_at).toLocaleString()}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>

            <section className="min-h-[360px] rounded-xl border bg-card p-5">
              {!selectedTicket ? (
                <div className="grid min-h-[320px] place-items-center text-center">
                  <div>
                    <h2 className="font-semibold">Ticket conversation</h2>
                    <p className="mt-2 max-w-sm text-sm text-muted-foreground">
                      Choose one of your support requests to see its messages, status and
                      attachments.
                    </p>
                  </div>
                </div>
              ) : detail.isPending ? (
                <p role="status" className="text-sm text-muted-foreground">
                  Loading ticket conversation…
                </p>
              ) : detail.isError ? (
                <div role="alert" className="text-sm text-destructive">
                  {describeApiError(detail.error)}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="ml-3"
                    onClick={() => detail.refetch()}
                  >
                    Retry
                  </Button>
                </div>
              ) : currentTicket ? (
                <div className="space-y-5">
                  <header className="border-b pb-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                          {currentTicket.ticket_number}
                        </p>
                        <h2 className="mt-1 text-xl font-semibold">{currentTicket.subject}</h2>
                        <p className="mt-1 text-sm text-muted-foreground">
                          {currentTicket.category} · {currentTicket.priority} priority
                        </p>
                      </div>
                      <span className="rounded-full border px-3 py-1 text-xs font-medium">
                        {currentTicket.status.replaceAll("_", " ")}
                      </span>
                    </div>
                  </header>

                  <div className="space-y-3">
                    {(currentTicket.messages || []).map((entry) => (
                      <article
                        key={entry.id}
                        className={`max-w-[92%] rounded-xl border p-3 ${entry.is_staff ? "mr-auto bg-muted/50" : "ml-auto bg-primary/5"}`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <strong className="text-xs">
                            {entry.is_staff ? "Support team" : entry.author_name}
                          </strong>
                          <time className="text-[11px] text-muted-foreground">
                            {new Date(entry.created_at).toLocaleString()}
                          </time>
                        </div>
                        <p className="mt-2 whitespace-pre-wrap text-sm">{entry.body}</p>
                      </article>
                    ))}
                  </div>

                  {!!currentTicket.attachments?.length && (
                    <div className="rounded-lg border p-3">
                      <h3 className="text-sm font-semibold">Attachments</h3>
                      <ul className="mt-2 space-y-2">
                        {currentTicket.attachments.map((attachment) => (
                          <li
                            key={attachment.id}
                            className="flex flex-wrap justify-between gap-2 text-sm"
                          >
                            <span>{attachment.file_name}</span>
                            {attachment.status === "available" ? (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => downloadAttachment(attachment.id)}
                              >
                                Download
                              </Button>
                            ) : (
                              <span className="text-xs text-muted-foreground">
                                {attachment.status.replaceAll("_", " ")}
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {!isClosed && (
                    <div className="space-y-2 rounded-lg border p-3">
                      <h3 className="text-sm font-semibold">Add a supporting attachment</h3>
                      <p className="text-xs text-muted-foreground">
                        PDF, JPG, PNG, TXT or CSV · maximum 10 MB. Files remain private until
                        security scanning completes.
                      </p>
                      <input
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,.txt,.csv,application/pdf,image/jpeg,image/png,text/plain,text/csv"
                        onChange={(e) => setAttachmentFile(e.target.files?.[0] ?? null)}
                        className="block w-full text-xs"
                      />
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={!attachmentFile || attachmentBusy}
                        onClick={uploadAttachment}
                      >
                        {attachmentBusy ? "Uploading and scanning…" : "Upload attachment"}
                      </Button>
                    </div>
                  )}

                  {isClosed ? (
                    <div className="space-y-3 rounded-lg border p-4">
                      <p className="text-sm text-muted-foreground">
                        This ticket is {currentTicket.status}. You can rate the resolution or
                        request reopening within the configured support window.
                      </p>
                      <div className="flex flex-wrap gap-2">
                        <select
                          value={feedbackRating}
                          onChange={(e) => setFeedbackRating(Number(e.target.value))}
                          className="h-10 rounded-md border bg-background px-2 text-sm"
                        >
                          {[5, 4, 3, 2, 1].map((x) => (
                            <option key={x} value={x}>
                              {x} / 5
                            </option>
                          ))}
                        </select>
                        <input
                          value={feedbackComment}
                          onChange={(e) => setFeedbackComment(e.target.value)}
                          placeholder="Optional feedback"
                          className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3 text-sm"
                        />
                        <Button type="button" variant="outline" onClick={submitFeedback}>
                          Submit feedback
                        </Button>
                      </div>
                      <label className="block text-sm">
                        Reopening reason
                        <textarea
                          value={reopenReason}
                          onChange={(e) => setReopenReason(e.target.value)}
                          rows={2}
                          className="mt-1 w-full rounded-md border bg-background p-3"
                        />
                      </label>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={reopenTicket}
                        disabled={reopenReason.trim().length < 5}
                      >
                        Request reopening
                      </Button>
                    </div>
                  ) : (
                    <form onSubmit={submitReply} className="space-y-3 border-t pt-4">
                      <label className="block text-sm font-medium">
                        Reply to this ticket
                        <textarea
                          required
                          minLength={2}
                          maxLength={10000}
                          rows={4}
                          value={reply}
                          onChange={(e) => setReply(e.target.value)}
                          className="mt-1 w-full rounded-lg border bg-background p-3 font-normal"
                          placeholder="Add information or answer the support team's question…"
                        />
                      </label>
                      <div className="flex justify-end">
                        <Button type="submit" disabled={sendReply.isPending}>
                          {sendReply.isPending ? "Sending…" : "Send reply"}
                        </Button>
                      </div>
                    </form>
                  )}
                </div>
              ) : null}
            </section>
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
