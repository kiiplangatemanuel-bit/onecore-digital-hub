import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { toast } from "sonner";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Button } from "@/components/ui/button";
import { api, describeApiError } from "@/lib/api";

export const Route = createFileRoute("/support/track")({ component: TrackSupportTicket });

type Ticket = {
  ticket_number: string;
  subject: string;
  status: string;
  feedback_rating?: number | null;
  feedback_comment?: string | null;
  attachments?: Array<{ id: number; file_name: string; status: string }>;
  messages?: Array<{
    id: number;
    author_name: string;
    body: string;
    is_staff: boolean;
    created_at: string;
  }>;
};

function TrackSupportTicket() {
  const [reference, setReference] = useState("");
  const [accessKey, setAccessKey] = useState("");
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [reply, setReply] = useState("");
  const [attachment, setAttachment] = useState<File | null>(null);
  const [rating, setRating] = useState("5");
  const [feedbackComment, setFeedbackComment] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [rating, setRating] = useState(5);
  const [feedback, setFeedback] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [busy, setBusy] = useState(false);
  async function load(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const data = (await api.readPublicSupportTicket(
        reference.trim().toUpperCase(),
        accessKey.trim(),
      )) as Ticket;
      setTicket(data);
    } catch (error) {
      setTicket(null);
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  async function downloadAttachment(id: number) {
    if (!ticket) return;
    try {
      const result = await api.getPublicSupportAttachmentDownload(
        ticket.ticket_number,
        accessKey.trim(),
        id,
      );
      window.location.assign(result.download_url);
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function uploadAttachment() {
    if (!ticket || !attachment) return;
    setBusy(true);
    try {
      const intent = await api.createPublicSupportAttachment(
        ticket.ticket_number,
        accessKey.trim(),
        attachment,
      );
      const uploaded = await fetch(intent.upload_url, {
        method: intent.method,
        headers: intent.required_headers,
        body: attachment,
      });
      if (!uploaded.ok)
        throw new Error(
          "The private file upload failed. Check storage configuration and try again.",
        );
      await api.completePublicSupportAttachment(ticket.ticket_number, accessKey.trim(), intent.id);
      const data = (await api.readPublicSupportTicket(
        ticket.ticket_number,
        accessKey.trim(),
      )) as Ticket;
      setTicket(data);
      setAttachment(null);
      toast.success(
        data.attachments?.find((item) => item.id === intent.id)?.status === "available"
          ? "Attachment uploaded and passed security scanning."
          : "Attachment uploaded and quarantined until security scanning is complete.",
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  async function submitFeedback() {
    if (!ticket) return;
    setBusy(true);
    try {
      const data = (await api.submitPublicSupportFeedback(
        ticket.ticket_number,
        accessKey.trim(),
        rating,
        feedback,
      )) as Ticket;
      setTicket(data);
      toast.success("Thank you for your feedback.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  async function reopenTicket() {
    if (!ticket || reopenReason.trim().length < 5) return;
    setBusy(true);
    try {
      const data = (await api.reopenPublicSupportTicket(
        ticket.ticket_number,
        accessKey.trim(),
        reopenReason.trim(),
      )) as Ticket;
      setTicket(data);
      setReopenReason("");
      toast.success("Ticket reopened.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  async function submitFeedback(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ticket) return;
    setBusy(true);
    try {
      const data = (await api.submitPublicSupportFeedback(
        ticket.ticket_number,
        accessKey.trim(),
        Number(rating),
        feedbackComment.trim(),
      )) as Ticket;
      setTicket(data);
      toast.success("Thank you for your feedback.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  async function reopenTicket(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ticket || reopenReason.trim().length < 4) return;
    setBusy(true);
    try {
      const data = (await api.reopenPublicSupportTicket(
        ticket.ticket_number,
        accessKey.trim(),
        reopenReason.trim(),
      )) as Ticket;
      setTicket(data);
      setReopenReason("");
      toast.success("Your ticket has been reopened.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  async function sendReply(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ticket || !reply.trim()) return;
    setBusy(true);
    try {
      const data = (await api.replyPublicSupportTicket(
        ticket.ticket_number,
        accessKey.trim(),
        reply.trim(),
      )) as Ticket;
      setTicket(data);
      setReply("");
      toast.success("Reply added to your support ticket.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <SiteLayout>
      <main className="container-page max-w-3xl py-14">
        <section className="rounded-xl border bg-card p-6">
          <h1 className="text-2xl font-semibold">Track a support ticket</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Enter the reference and private access key returned after email verification. The key
            grants access to this ticket only.
          </p>
          <form onSubmit={load} className="mt-5 grid gap-3 sm:grid-cols-2">
            <label className="text-sm">
              Ticket reference
              <input
                required
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3 font-mono"
              />
            </label>
            <label className="text-sm">
              Private access key
              <input
                required
                value={accessKey}
                onChange={(e) => setAccessKey(e.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3 font-mono"
              />
            </label>
            <Button
              type="submit"
              disabled={busy || !reference.trim() || !accessKey.trim()}
              className="sm:col-span-2"
            >
              {busy ? "Checking…" : "View ticket"}
            </Button>
          </form>
          {ticket && (
            <div className="mt-8 space-y-4">
              <div className="rounded-lg bg-muted/40 p-4">
                <h2 className="font-semibold">{ticket.subject}</h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  {ticket.ticket_number} · {ticket.status.replaceAll("_", " ")}
                </p>
              </div>
              <div className="space-y-3">
                {(ticket.messages ?? []).map((message) => (
                  <article key={message.id} className="rounded-lg border p-3">
                    <p className="text-xs font-medium text-muted-foreground">
                      {message.author_name}
                      {message.is_staff ? " · OneCore Support" : " · You"}
                    </p>
                    <p className="mt-2 whitespace-pre-wrap text-sm">{message.body}</p>
                  </article>
                ))}
              </div>
              {(ticket.attachments ?? []).length > 0 && (
                <div className="rounded-lg border p-3">
                  <h3 className="text-sm font-semibold">Attachments</h3>
                  {ticket.attachments?.map((file) => (
                    <div
                      key={file.id}
                      className="mt-1 flex items-center justify-between gap-2 text-xs text-muted-foreground"
                    >
                      <span>
                        {file.file_name} · {file.status.replaceAll("_", " ")}
                      </span>
                      {file.status === "available" && (
                        <button
                          className="text-primary underline"
                          onClick={async () => {
                            try {
                              const result = await api.downloadPublicSupportAttachment(
                                ticket.ticket_number,
                                accessKey.trim(),
                                file.id,
                              );
                              window.open(result.download_url, "_blank", "noopener,noreferrer");
                            } catch (error) {
                              toast.error(describeApiError(error));
                            }
                          }}
                        >
                          Download
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
              {["resolved", "closed"].includes(ticket.status) && (
                <div className="space-y-3 rounded-lg border p-3">
                  <h3 className="text-sm font-semibold">Was your issue resolved?</h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="text-sm">
                      Rating
                      <select
                        value={rating}
                        onChange={(e) => setRating(Number(e.target.value))}
                        className="ml-2 h-9 rounded-md border bg-background px-2"
                      >
                        {[5, 4, 3, 2, 1].map((x) => (
                          <option key={x} value={x}>
                            {x} / 5
                          </option>
                        ))}
                      </select>
                    </label>
                    <input
                      value={feedback}
                      onChange={(e) => setFeedback(e.target.value)}
                      placeholder="Optional feedback"
                      className="h-9 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      onClick={submitFeedback}
                      disabled={busy}
                    >
                      Submit feedback
                    </Button>
                  </div>
                  <label className="block text-sm">
                    Need more help? Reopen reason
                    <textarea
                      value={reopenReason}
                      onChange={(e) => setReopenReason(e.target.value)}
                      rows={2}
                      className="mt-1 w-full rounded-md border bg-background p-2"
                    />
                  </label>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={reopenTicket}
                    disabled={busy || reopenReason.trim().length < 5}
                  >
                    Request reopening
                  </Button>
                </div>
              )}
              {["resolved", "closed"].includes(ticket.status) && !ticket.feedback_rating && (
                <form onSubmit={submitFeedback} className="space-y-3 rounded-lg border p-4">
                  <h3 className="font-semibold">Confirm resolution and leave feedback</h3>
                  <label className="block text-sm">
                    Support rating
                    <select
                      value={rating}
                      onChange={(e) => setRating(e.target.value)}
                      className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                    >
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={n}>
                          {n} / 5
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-sm">
                    Feedback (optional)
                    <textarea
                      rows={3}
                      maxLength={2000}
                      value={feedbackComment}
                      onChange={(e) => setFeedbackComment(e.target.value)}
                      className="mt-1 w-full rounded-md border bg-background p-3"
                    />
                  </label>
                  <Button type="submit" disabled={busy}>
                    Submit feedback
                  </Button>
                </form>
              )}
              {ticket.feedback_rating && (
                <p className="text-sm text-muted-foreground">
                  Your feedback: {ticket.feedback_rating}/5
                </p>
              )}
              {["resolved", "closed"].includes(ticket.status) && (
                <form onSubmit={reopenTicket} className="space-y-2 rounded-lg border p-4">
                  <h3 className="font-semibold">Need more help?</h3>
                  <label className="block text-sm">
                    Reason for reopening
                    <textarea
                      required
                      minLength={4}
                      maxLength={2000}
                      value={reopenReason}
                      onChange={(e) => setReopenReason(e.target.value)}
                      className="mt-1 w-full rounded-md border bg-background p-3"
                    />
                  </label>
                  <Button
                    type="submit"
                    variant="outline"
                    disabled={busy || reopenReason.trim().length < 4}
                  >
                    Request reopening
                  </Button>
                </form>
              )}
              {!["resolved", "closed", "rejected"].includes(ticket.status) && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="file"
                      accept=".pdf,.jpg,.jpeg,.png,.txt,.csv"
                      onChange={(e) => setAttachment(e.target.files?.[0] ?? null)}
                      className="min-w-0 flex-1 text-xs"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      disabled={busy || !attachment}
                      onClick={uploadAttachment}
                    >
                      Upload attachment
                    </Button>
                  </div>
                  <form onSubmit={sendReply} className="space-y-2">
                    <label className="block text-sm font-medium">
                      Your reply
                      <textarea
                        required
                        minLength={2}
                        maxLength={10000}
                        rows={4}
                        value={reply}
                        onChange={(e) => setReply(e.target.value)}
                        className="mt-1 w-full rounded-md border bg-background p-3"
                      />
                    </label>
                    <Button type="submit" disabled={busy || !reply.trim()}>
                      Send reply
                    </Button>
                  </form>
                </div>
              )}
            </div>
          )}
        </section>
      </main>
    </SiteLayout>
  );
}
