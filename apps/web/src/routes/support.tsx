import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, LifeBuoy, ShieldAlert, Receipt, Activity } from "lucide-react";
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
      description: "Contact OneCore for a consultation, implementation proposal, quotation or customer support.",
      path: "/support",
    }),
  component: Support,
});

const helpCards: { icon: typeof LifeBuoy; t: string; b: string; to: StaticPath; cta: string }[] = [
  { icon: Receipt, t: "Pricing and quotations", b: "Tell us about your organisation and the systems you need. Our team will assess the scope and prepare a quotation.", to: "/pricing", cta: "View engagement options" },
  { icon: ShieldAlert, t: "Security and trust", b: "Learn how OneCore approaches security, privacy and responsible vulnerability reporting.", to: "/trust", cta: "Trust and security" },
];

const topics = ["General enquiry", "New project or quote", "Technical issue", "Billing", "Integrations", "Security report", "Partnerships", "Careers"];

function Support() {
  const token = getAccessToken();
  const session = useQuery({ queryKey: ["current-user"], queryFn: api.me, enabled: !!token, retry: false });
  useEffect(() => {
    if (token && session.isSuccess) window.location.replace("/app/support");
  }, [token, session.isSuccess]);
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [topic, setTopic] = useState("");
  const [moduleKey,setModuleKey] = useState("general");
  const [submittedEmail, setSubmittedEmail] = useState("");
  const [organisationDomain, setOrganisationDomain] = useState("");
  const mutation = useMutation({
    mutationFn: api.createSupportRequest,
    onError: (e) => toast.error(describeApiError(e)),
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = supportSchema.safeParse({ name: fd.get("name"), email: fd.get("email"), phone: fd.get("phone"), topic, message: fd.get("message") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    setSubmittedEmail(parsed.data.email);
    const domainNote = organisationDomain.trim() ? "\\n\\nOrganisation domain: " + organisationDomain.trim() : "";
    mutation.mutate({...parsed.data,message: parsed.data.message + domainNote,module_key:moduleKey});
  };

  if (token && session.isPending) return <SiteLayout><div className="container-page py-16 text-sm text-muted-foreground">Opening your organization support centre…</div></SiteLayout>;

  return (
    <SiteLayout>
      <PageHero eyebrow="Start a OneCore engagement" title="Tell us what your organisation needs." intro="OneCore works directly with schools, companies and institutions. Request a consultation or quotation; our team will assess your requirements, agree the scope and onboard your organisation. We do not offer public self-service customer registration." />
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
          <h2 className="text-2xl font-semibold">Request a consultation or quotation</h2>
          <p className="mt-2 text-sm text-muted-foreground">Share your organisation details, required systems and preferred domain. Our team will contact you to discuss requirements, pricing and implementation.</p>
          {mutation.isSuccess ? (
            <div role="status" className="mt-6 flex flex-col items-center py-10 text-center">
              <CheckCircle2 className="size-10 text-success" />
              <p className="mt-4 text-lg font-semibold">Request received</p>
              <p className="mt-1 text-sm text-muted-foreground">We have recorded your request. Verify your email address using the secure link sent to your inbox before accessing or replying to the ticket.</p>
              {mutation.data?.ticket_number && <div className="mt-4 w-full space-y-3 rounded-lg border bg-secondary/50 p-4 text-left">
                <div><p className="text-xs font-semibold text-muted-foreground">Ticket reference</p><p className="mt-1 font-mono text-sm">{mutation.data.ticket_number}</p></div>
                <p className="text-xs text-muted-foreground">{mutation.data.verification_delivery_status === "queued" ? "Your verification message is queued for email delivery. Check your inbox and spam folder shortly; you can request another link if it does not arrive." : "Email verification could not be queued. Please try again later or contact OneCore support."}</p>
                <Button type="button" variant="outline" size="sm" onClick={async () => { try { await api.resendSupportVerification(mutation.data.ticket_number, submittedEmail); toast.success("If the ticket and email match, verification instructions will be sent."); } catch (error) { toast.error(describeApiError(error)); } }}>Resend verification email</Button>
              </div>}
              <Button variant="outline" className="mt-6" onClick={() => mutation.reset()}>Send another</Button>
            </div>
          ) : (
            <form onSubmit={onSubmit} noValidate className="mt-6 space-y-4">
              {!configured && <ApiPendingNotice feature="The support request form" />}
              <div className="grid gap-4 sm:grid-cols-2">
                <Field id="name" label="Full name" autoComplete="name" error={errors["name"]} />
                <Field id="email" label="Email" type="email" autoComplete="email" error={errors["email"]} />
                <Field id="phone" label="Contact number (optional)" type="tel" autoComplete="tel" error={errors["phone"]} />
              </div>
              <Field id="organisation-domain" label="Organisation website or preferred domain (optional)" value={organisationDomain} onChange={(event) => setOrganisationDomain(event.target.value)} placeholder="e.g. www.yourschool.ac.ke" />
              <div className="space-y-1.5">
                <Label htmlFor="affected-module">What are you enquiring about?</Label>
                <select id="affected-module" value={moduleKey} onChange={e=>setModuleKey(e.target.value)} className="h-10 w-full rounded-md border bg-background px-3">{["general","education","enterprise","websites","cloud","integrations","security","support","other"].map(x=><option key={x} value={x}>{x.replaceAll("-"," ")}</option>)}</select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="topic">Topic</Label>
                <Select value={topic} onValueChange={setTopic}>
                  <SelectTrigger id="topic" className="h-10" aria-invalid={!!errors["topic"]}><SelectValue placeholder="Choose a topic" /></SelectTrigger>
                  <SelectContent>{topics.map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
                </Select>
                {errors["topic"] && <p className="text-xs text-destructive">{errors["topic"]}</p>}
              </div>
              <TextareaField id="message" label="Describe your organisation and what you need" rows={7} error={errors["message"]} />
                <p className="text-xs text-muted-foreground">To protect private files, verify your email first, then upload supporting attachments from your ticket tracker.</p>
              <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || mutation.isPending}>
                {mutation.isPending ? "Sending…" : "Send request"}
              </Button>
            </form>
          )}
        </div>
      </Section>
    </SiteLayout>
  );
}
