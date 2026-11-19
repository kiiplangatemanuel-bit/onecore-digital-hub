import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, LifeBuoy, ShieldAlert, Receipt, Activity, MessageCircle, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, PageHero, Section } from "@/components/site/blocks";
import { Field, TextareaField, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, getAccessToken, isApiConfigured } from "@/lib/api";
import { supportSchema } from "@/lib/validation";
import { pageHead, type StaticPath } from "@/lib/site";

export const Route = createFileRoute("/support")({
  head: () =>
    pageHead({
      title: "Support and help centre",
      description: "Get help from OneCore: submit a support request, report a security issue, check system status or find billing help.",
      path: "/support",
    }),
  component: Support,
});

const helpCards: { icon: typeof LifeBuoy; t: string; b: string; to: StaticPath; cta: string }[] = [
  { icon: LifeBuoy, t: "Existing customers", b: "Log in to raise tickets and follow their progress.", to: "/login", cta: "Log in" },
  { icon: Activity, t: "Service availability", b: "Check current platform status before reporting an outage.", to: "/status", cta: "System status" },
  { icon: Receipt, t: "Pricing questions", b: "See how our engagements are priced.", to: "/pricing", cta: "Pricing" },
  { icon: ShieldAlert, t: "Security issues", b: "Read how to report a vulnerability responsibly.", to: "/trust", cta: "Trust and security" },
];

const topics = ["General enquiry", "New project or quote", "Technical issue", "Billing", "Integrations", "Security report", "Partnerships", "Careers"];
const controlClass = "h-10 w-full rounded-md border border-input bg-background px-3 text-sm shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-ring";
const textAreaClass = "min-h-28 w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-ring";

function Support() {
  const token = getAccessToken();
  const session = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  useEffect(() => {
    if (token && session.isSuccess) window.location.replace("/app/support");
  }, [token, session.isSuccess]);
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [topic, setTopic] = useState("");
  const [ticketNumber, setTicketNumber] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [submittedEmail, setSubmittedEmail] = useState("");
  const [reply, setReply] = useState("");
  const mutation = useMutation({
    mutationFn: api.createSupportRequest,
    onError: (e) => toast.error(describeApiError(e)),
  });
  const lookupMutation = useMutation({
    mutationFn: ({ number, token }: { number: string; token: string }) => api.getPublicSupportTicket(number, token),
    onError: (e) => toast.error(describeApiError(e)),
  });
  const replyMutation = useMutation({
    mutationFn: ({ number, token, message }: { number: string; token: string; message: string }) =>
      api.replyPublicSupportTicket(number, token, message),
    onSuccess: () => { setReply(""); toast.success("Your reply was added to the ticket."); },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const guestTicket = replyMutation.data ?? lookupMutation.data;

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = supportSchema.safeParse({ name: fd.get("name"), email: fd.get("email"), topic, message: fd.get("message") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    setSubmittedEmail(parsed.data.email.trim().toLowerCase());
    mutation.mutate(parsed.data);
  };

  const onLookup = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!ticketNumber.trim() || accessToken.trim().length < 32) {
      toast.error("Enter your ticket reference and the private access key issued with it.");
      return;
    }
    replyMutation.reset();
    lookupMutation.mutate({ number: ticketNumber.trim(), token: accessToken.trim() });
  };

  const onReply = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (reply.trim().length < 2) return toast.error("Your reply must contain at least 2 characters.");
    replyMutation.mutate({ number: ticketNumber.trim(), token: accessToken.trim(), message: reply.trim() });
  };

  if (token && session.isPending) return <SiteLayout><div className="container-page py-16 text-sm text-muted-foreground">Opening your organization support centre…</div></SiteLayout>;

  return (
    <SiteLayout>
      <PageHero eyebrow="Support" title="How can we help?" intro="Customers can raise and track tickets in their workspace. Everyone else can reach us here." />
      <Section className="grid gap-12 lg:grid-cols-[1fr_1.3fr]">
        <div className="space-y-4">
          {helpCards.map((c) => (
            <div key={c.t} className="flex gap-4 rounded-xl border bg-card p-5">
              <c.icon className="mt-0.5 size-5 shrink-0 text-primary" />
              <div>
                <h2 className="font-semibold">{c.t}</h2>
                <p className="mt-1 text-sm text-muted-foreground">{c.b}</p>
                <Link to={c.to} className="mt-2 inline-block text-sm font-medium text-primary hover:underline">{c.cta} →</Link>
              </div>
            </div>
          ))}
        </div>

        <div className="space-y-8">
          <div className="rounded-xl border bg-card p-6 shadow-elevated md:p-8">
            <h2 className="text-2xl font-semibold">Send us a request</h2>
            {mutation.isSuccess ? (
              <div role="status" className="mt-6 flex flex-col items-center py-10 text-center">
                <CheckCircle2 className="size-10 text-success" />
                <p className="mt-4 text-lg font-semibold">Request recorded</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {mutation.data?.verification_required
                    ? mutation.data.verification_delivery_status === "queued"
                      ? "We have recorded your request. A verification email has been queued. Check your inbox and spam folder; verify your email before tracking or replying."
                      : "We have recorded your request, but the verification email could not be queued because support email delivery is not configured correctly. You can retry below or contact OneCore through another published contact channel."
                    : "Your request has been received."}
                </p>
                {mutation.data?.ticket_number && <div className="mt-4 w-full space-y-3 rounded-lg border bg-secondary/50 p-4 text-left">
                  <p className="text-sm font-semibold">Your ticket reference</p>
                  <p className="font-mono text-sm">{mutation.data.ticket_number}</p>
                  {mutation.data.verification_required && <>
                    <p className="text-xs leading-5 text-muted-foreground">The private access key is issued only after you verify ownership of your email address. Do not expect a tracking key before verification.</p>
                    <Button type="button" variant="outline" className="w-full" disabled={!submittedEmail || mutation.isPending} onClick={async () => {
                      try {
                        await api.resendPublicSupportVerification(mutation.data!.ticket_number, submittedEmail);
                        toast.success("If the ticket reference and email match, a fresh verification email will be sent. Check your inbox and spam folder.");
                      } catch (error) { toast.error(describeApiError(error)); }
                    }}>Resend verification email</Button>
                  </>}
                  {mutation.data.access_token && <>
                    <p className="text-sm font-semibold">Your private access key</p>
                    <p className="break-all rounded-md bg-background p-3 font-mono text-xs">{mutation.data.access_token}</p>
                    <p className="text-xs leading-5 text-muted-foreground">This key is shown only once. Keep it private: anyone with it can read and reply to this ticket. Use it in the ticket lookup section below.</p>
                  </>}
                </div>}
                <Button variant="outline" className="mt-6" onClick={() => mutation.reset()}>Send another</Button>
              </div>
            ) : (
              <form onSubmit={onSubmit} noValidate className="mt-6 space-y-4">
                {!configured && <ApiPendingNotice feature="The support request form" />}
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field id="name" label="Full name" autoComplete="name" error={errors["name"]} />
                  <Field id="email" label="Email" type="email" autoComplete="email" error={errors["email"]} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="topic">Topic</Label>
                  <Select value={topic} onValueChange={setTopic}>
                    <SelectTrigger id="topic" className="h-10" aria-invalid={!!errors["topic"]}><SelectValue placeholder="Choose a topic" /></SelectTrigger>
                    <SelectContent>{topics.map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                  </Select>
                  {errors["topic"] && <p className="text-xs text-destructive">{errors["topic"]}</p>}
                </div>
                <TextareaField id="message" label="How can we help?" rows={6} error={errors["message"]} />
                <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || mutation.isPending}>
                  {mutation.isPending ? "Sending…" : "Send request"}
                </Button>
              </form>
            )}
          </div>

          <div className="rounded-xl border bg-card p-6 shadow-elevated md:p-8">
            <div className="flex items-center gap-3">
              <Search className="size-5 text-primary" />
              <div>
                <h2 className="text-xl font-semibold">Find an existing guest ticket</h2>
                <p className="mt-1 text-sm text-muted-foreground">Enter the ticket reference and private access key you received when you submitted your request.</p>
              </div>
            </div>
            <form onSubmit={onLookup} className="mt-5 space-y-4">
              {!configured && <ApiPendingNotice feature="Guest ticket lookup and replies" />}
              <div className="space-y-1.5">
                <Label htmlFor="guest-ticket-number">Ticket reference</Label>
                <input id="guest-ticket-number" autoComplete="off" required value={ticketNumber} onChange={(e) => setTicketNumber(e.target.value)} placeholder="OCS-XXXXXXXXXXXX" disabled={!!guestTicket} className={controlClass} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="guest-ticket-key">Private access key</Label>
                <input id="guest-ticket-key" type="password" autoComplete="off" required minLength={32} value={accessToken} onChange={(e) => setAccessToken(e.target.value)} placeholder="Paste your one-time access key" disabled={!!guestTicket} className={controlClass} />
                <p className="text-xs text-muted-foreground">The key is sent only in the X-Support-Access-Token request header. It is not saved in browser storage.</p>
              </div>
              <Button type="submit" variant="outline" className="w-full" disabled={!configured || lookupMutation.isPending}>
                {lookupMutation.isPending ? "Checking ticket…" : "Find ticket"}
              </Button>
            </form>

            {guestTicket && (
              <div className="mt-6 border-t pt-5" aria-live="polite">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-mono text-sm text-muted-foreground">{guestTicket.ticket_number}</p>
                    <h3 className="mt-1 text-lg font-semibold">{guestTicket.subject}</h3>
                    <p className="mt-1 text-sm text-muted-foreground">Status: <span className="font-medium capitalize text-foreground">{guestTicket.status.replaceAll("_", " ")}</span> · Priority: {guestTicket.priority}</p>
                  </div>
                  <span className="rounded-full bg-secondary px-3 py-1 text-xs capitalize">{guestTicket.category}</span>
                </div>
                <div className="mt-5 space-y-3">
                  <h4 className="text-sm font-semibold">Conversation</h4>
                  {guestTicket.messages.map((item) => (
                    <article key={item.id} className="rounded-lg border p-4">
                      <div className="flex flex-wrap justify-between gap-2 text-xs text-muted-foreground">
                        <span className="font-medium text-foreground">{item.author_name}{item.is_staff ? " · OneCore Support" : ""}</span>
                        <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
                      </div>
                      <p className="mt-2 whitespace-pre-wrap text-sm">{item.body}</p>
                    </article>
                  ))}
                </div>
                {["resolved", "closed"].includes(guestTicket.status) ? (
                  <p className="mt-5 rounded-lg bg-secondary p-3 text-sm text-muted-foreground">This ticket is closed. Please submit a new request if you need further assistance.</p>
                ) : (
                  <form onSubmit={onReply} className="mt-5 space-y-3">
                    <Label htmlFor="guest-ticket-reply">Your reply</Label>
                    <textarea id="guest-ticket-reply" required minLength={2} maxLength={10000} rows={4} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Write a reply to the support team…" className={textAreaClass} />
                    <Button type="submit" className="w-full" disabled={replyMutation.isPending || !reply.trim()}>
                      <MessageCircle className="mr-2 size-4" />{replyMutation.isPending ? "Sending reply…" : "Send reply"}
                    </Button>
                  </form>
                )}
                <Button type="button" variant="outline" className="w-full" onClick={() => {
                  lookupMutation.reset();
                  replyMutation.reset();
                  setTicketNumber("");
                  setAccessToken("");
                  setReply("");
                }}>Look up another ticket</Button>
              </div>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
