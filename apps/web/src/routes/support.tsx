import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, LifeBuoy, ShieldAlert, Receipt, Activity } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, PageHero, Section } from "@/components/site/blocks";
import { Field, TextareaField, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured, type PublicSupportTicket } from "@/lib/api";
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

function Support() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [topic, setTopic] = useState("");
  const [guestTicket, setGuestTicket] = useState<PublicSupportTicket | null>(null);
  const [guestAccessToken, setGuestAccessToken] = useState("");
  const lookupMutation = useMutation({
    mutationFn: ({ ticketNumber, accessToken }: { ticketNumber: string; accessToken: string }) => api.getPublicSupportTicket(ticketNumber, accessToken),
    onSuccess: (ticket, variables) => { setGuestTicket(ticket); setGuestAccessToken(variables.accessToken); },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const replyMutation = useMutation({
    mutationFn: ({ ticketNumber, accessToken, body }: { ticketNumber: string; accessToken: string; body: string }) => api.replyPublicSupportTicket(ticketNumber, accessToken, body),
    onSuccess: (ticket) => { setGuestTicket(ticket); toast.success("Your reply was sent."); },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const mutation = useMutation({
    mutationFn: api.createSupportRequest,
    onError: (e) => toast.error(describeApiError(e)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = supportSchema.safeParse({ name: fd.get("name"), email: fd.get("email"), topic, message: fd.get("message") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    mutation.mutate(parsed.data);
  };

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

        <div className="rounded-xl border bg-card p-6 shadow-elevated md:p-8">
          <h2 className="text-2xl font-semibold">Send us a request</h2>
          {mutation.isSuccess ? (
            <div role="status" className="mt-6 flex flex-col items-center py-10 text-center">
              <CheckCircle2 className="size-10 text-success" />
              <p className="mt-4 text-lg font-semibold">Request received</p>
              <p className="mt-1 text-sm text-muted-foreground">Our team will reply to the email you provided.</p>
              {mutation.data?.ticket_number && <div className="mt-4 w-full space-y-3 rounded-lg border bg-secondary/50 p-4 text-left">
                <p className="text-sm font-semibold">Your ticket reference</p>
                <p className="font-mono text-sm">{mutation.data.ticket_number}</p>
                {mutation.data.access_token && <>
                  <p className="text-sm font-semibold">Your private access key</p>
                  <p className="break-all rounded-md bg-background p-3 font-mono text-xs">{mutation.data.access_token}</p>
                  <p className="text-xs leading-5 text-muted-foreground">Save this access key somewhere safe. It is shown only once and is required to retrieve this guest ticket or send a reply. Anyone with the key can access the ticket.</p>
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
      </Section>
      <Section eyebrow="Guest ticket access" title="Already contacted support?" intro="Look up a request submitted without signing in. You need the ticket reference and the private access key shown when the request was created.">
        <div className="grid gap-8 lg:grid-cols-[0.9fr_1.1fr]">
          <form
            className="space-y-4 rounded-xl border bg-card p-6"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              const ticketNumber = String(fd.get("ticketNumber") ?? "").trim();
              const accessToken = String(fd.get("accessToken") ?? "").trim();
              if (!ticketNumber || accessToken.length < 32) {
                toast.error("Enter your ticket reference and the complete private access key.");
                return;
              }
              lookupMutation.mutate({ ticketNumber, accessToken });
            }}
          >
            <h2 className="text-lg font-semibold">Find your ticket</h2>
            <Field id="ticketNumber" label="Ticket reference" placeholder="OCS-XXXXXXXXXXXX" autoComplete="off" />
            <Field id="accessToken" label="Private access key" type="password" placeholder="Paste the access key saved after submission" autoComplete="off" />
            <p className="text-xs leading-5 text-muted-foreground">The access key is a private credential. Do not share it with anyone. It is kept only in this page's memory while you view and reply to the ticket.</p>
            <Button type="submit" className="w-full" disabled={!configured || lookupMutation.isPending}>
              {lookupMutation.isPending ? "Looking up…" : "Retrieve ticket"}
            </Button>
            {lookupMutation.isError && <p role="alert" className="text-sm text-destructive">{describeApiError(lookupMutation.error)}</p>}
          </form>
          <div className="min-w-0 rounded-xl border bg-card p-6">
            {!guestTicket ? (
              <div className="flex h-full min-h-40 flex-col justify-center">
                <h2 className="font-semibold">Your conversation will appear here</h2>
                <p className="mt-2 text-sm text-muted-foreground">Enter your ticket reference and access key to view replies from the OneCore support team and continue the conversation.</p>
              </div>
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-mono text-sm">{guestTicket.ticket_number}</p>
                    <h2 className="mt-1 text-lg font-semibold">{guestTicket.subject}</h2>
                    <p className="mt-1 text-xs capitalize text-muted-foreground">{guestTicket.status.replaceAll("_", " ")} · {guestTicket.priority}</p>
                  </div>
                  <Button type="button" variant="outline" size="sm" onClick={() => { setGuestTicket(null); setGuestAccessToken(""); lookupMutation.reset(); replyMutation.reset(); }}>Close ticket view</Button>
                </div>
                <div className="max-h-96 space-y-3 overflow-y-auto rounded-lg bg-muted/30 p-3">
                  {guestTicket.messages.map((message) => (
                    <article key={message.id} className="rounded-lg border bg-background p-3">
                      <div className="flex flex-wrap justify-between gap-2 text-xs text-muted-foreground">
                        <span className="font-medium">{message.is_staff ? "OneCore Support" : message.author_name}</span>
                        <time dateTime={message.created_at}>{new Date(message.created_at).toLocaleString()}</time>
                      </div>
                      <p className="mt-2 whitespace-pre-wrap text-sm leading-6">{message.body}</p>
                    </article>
                  ))}
                </div>
                {["resolved", "closed"].includes(guestTicket.status) ? (
                  <p className="rounded-lg border p-3 text-sm text-muted-foreground">This ticket is closed. Please submit a new support request if you need further assistance.</p>
                ) : (
                  <form className="space-y-3" onSubmit={(e) => {
                    e.preventDefault();
                    const fd = new FormData(e.currentTarget);
                    const body = String(fd.get("reply") ?? "").trim();
                    if (!body) return;
                    replyMutation.mutate({ ticketNumber: guestTicket.ticket_number, accessToken: guestAccessToken, body });
                    e.currentTarget.reset();
                  }}>
                    <TextareaField id="reply" label="Your reply" rows={4} />
                    <Button type="submit" className="w-full" disabled={replyMutation.isPending}>
                      {replyMutation.isPending ? "Sending reply…" : "Send reply"}
                    </Button>
                    {replyMutation.isError && <p role="alert" className="text-sm text-destructive">{describeApiError(replyMutation.error)}</p>}
                  </form>
                )}
              </div>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
