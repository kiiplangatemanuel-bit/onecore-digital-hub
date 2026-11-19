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
  const [moduleKey,setModuleKey] = useState("general");
  const [recoveryEmail,setRecoveryEmail] = useState("");
  const [recoveryReference,setRecoveryReference] = useState("");
  const [recoverySent,setRecoverySent] = useState(false);
  const [reopenReason,setReopenReason] = useState("");
  const [feedbackRating,setFeedbackRating] = useState(5);
  const [feedbackComment,setFeedbackComment] = useState("");
  const [ticketNumber, setTicketNumber] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [reply, setReply] = useState("");
  const [guestAttachmentFile, setGuestAttachmentFile] = useState<File|null>(null);
  const [attachmentBusy, setAttachmentBusy] = useState(false);
  const mutation = useMutation({
    mutationFn: api.createSupportRequest,
    onError: (e) => toast.error(describeApiError(e)),
  });
  const lookupMutation = useMutation({
    mutationFn: ({ number, token }: { number: string; token: string }) => api.getPublicSupportTicket(number, token),
    onError: (e) => toast.error(describeApiError(e)),
  });
  const resendMutation = useMutation({mutationFn:({number,email}:{number:string;email:string})=>api.resendPublicSupportVerification(number,email),onSuccess:()=>{setRecoverySent(true);toast.success("If the ticket and email match, verification instructions have been sent.");},onError:e=>toast.error(describeApiError(e))});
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
    const parsed = supportSchema.safeParse({ name: fd.get("name"), email: fd.get("email"), phone: fd.get("phone"), topic, message: fd.get("message") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    mutation.mutate({...parsed.data,module_key:moduleKey});
  };

  const onRecover = (e:FormEvent<HTMLFormElement>)=>{e.preventDefault();if(!recoveryReference.trim()||!recoveryEmail.trim())return;resendMutation.mutate({number:recoveryReference.trim(),email:recoveryEmail.trim()});};
  const onLookup = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!ticketNumber.trim() || accessToken.trim().length < 32) {
      toast.error("Enter your ticket reference and the private access key issued with it.");
      return;
    }
    replyMutation.reset();
    lookupMutation.mutate({ number: ticketNumber.trim(), token: accessToken.trim() });
  };

  const uploadGuestAttachment = async () => {
    if(!guestTicket||!guestAttachmentFile)return;
    if(guestAttachmentFile.size>10*1024*1024){toast.error("Attachments must be 10 MB or smaller.");return;}
    if(!["application/pdf","image/jpeg","image/png","text/plain","text/csv"].includes(guestAttachmentFile.type)){toast.error("Upload a PDF, JPG, PNG, TXT or CSV file.");return;}
    setAttachmentBusy(true);
    try{
      await api.createPublicSupportAttachment(guestTicket.ticket_number,accessToken,guestAttachmentFile);
      setGuestAttachmentFile(null);
      replyMutation.reset();
      await lookupMutation.mutateAsync({number:ticketNumber.trim(),token:accessToken.trim()});
      toast.success("Attachment uploaded and submitted for security scanning.");
    }catch(error){toast.error(describeApiError(error));}
    finally{setAttachmentBusy(false);}
  };
  const onPublicFeedback = async (e:FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    try {
      await api.submitPublicSupportFeedback(ticketNumber.trim(),accessToken.trim(),feedbackRating,feedbackComment.trim());
      replyMutation.reset();
      await lookupMutation.mutateAsync({number:ticketNumber.trim(),token:accessToken.trim()});
      toast.success("Thank you for your feedback.");
    } catch(error) { toast.error(describeApiError(error)); }
  };
  const onPublicReopen = async (e:FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if(reopenReason.trim().length<5)return;
    try {
      await api.reopenPublicSupportTicket(ticketNumber.trim(),accessToken.trim(),reopenReason.trim());
      setReopenReason("");
      replyMutation.reset();
      await lookupMutation.mutateAsync({number:ticketNumber.trim(),token:accessToken.trim()});
      toast.success("Your ticket has been reopened.");
    } catch(error) { toast.error(describeApiError(error)); }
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
                <p className="mt-4 text-lg font-semibold">Request received</p>
                <p className="mt-1 text-sm text-muted-foreground">Save your ticket reference and private access key to check progress or reply later.</p>
                {mutation.data?.ticket_number && <div className="mt-4 w-full space-y-3 rounded-lg border bg-secondary/50 p-4 text-left">
                  <p className="text-sm font-semibold">Your ticket reference</p>
                  <p className="font-mono text-sm">{mutation.data.ticket_number}</p>
                  {mutation.data.verification_required ? <><p className="text-sm">We received your request. Check <strong>{(mutation.variables as any)?.email ?? "your email"}</strong> for a secure verification link. Your conversation remains private until you verify ownership.</p><p className="mt-2 text-xs text-muted-foreground">Ticket reference: <span className="font-mono">{mutation.data.ticket_number}</span></p><Link className="text-primary underline" to="/support/verify">Open verification page</Link></> : mutation.data.access_token && <>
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
                  <Field id="phone" label="Contact number (optional)" type="tel" autoComplete="tel" error={errors["phone"]} />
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
                <p className="text-xs text-muted-foreground">To protect private files, verify your email first, then upload supporting attachments from your ticket tracker.</p>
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
            <form onSubmit={onRecover} className="mt-5 space-y-3 rounded-lg border border-dashed p-3"><p className="text-sm font-medium">Lost your access key or need to verify your email?</p><div className="grid gap-3 sm:grid-cols-2"><input aria-label="Recovery ticket reference" placeholder="Ticket reference" value={recoveryReference} onChange={e=>setRecoveryReference(e.target.value)} className={controlClass}/><input aria-label="Recovery email" type="email" placeholder="Requester email" value={recoveryEmail} onChange={e=>setRecoveryEmail(e.target.value)} className={controlClass}/></div><Button type="submit" variant="outline" disabled={!configured||resendMutation.isPending}> {resendMutation.isPending?"Sending…":"Send verification / recover access"}</Button>{recoverySent&&<p className="text-xs text-muted-foreground">If the reference and email match, a secure link will arrive shortly.</p>}</form>\n            <form onSubmit={onLookup} className="mt-5 space-y-4">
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
                {!!guestTicket.attachments?.length&&<div className="mt-4 rounded-lg border p-3"><h4 className="text-sm font-semibold">Attachments</h4>{guestTicket.attachments.map(file=><div key={file.id} className="mt-2 flex items-center justify-between gap-2 text-xs"><span>{file.file_name} · {file.status.replaceAll("_"," ")}</span>{file.status==="available"&&<button className="text-primary underline" onClick={async()=>{try{const result=await api.downloadPublicSupportAttachment(guestTicket.ticket_number,accessToken,file.id);window.open(result.download_url,"_blank","noopener,noreferrer");}catch(error){toast.error(describeApiError(error));}}}>Download</button>}</div>)}</div>}
                {!["resolved","closed","rejected"].includes(guestTicket.status)&&<div className="mt-4 space-y-3 rounded-lg border p-4"><h4 className="text-sm font-semibold">Add a supporting attachment</h4><p className="text-xs text-muted-foreground">PDF, JPG, PNG, TXT or CSV · maximum 10 MB. Files remain private until security scanning completes.</p><input type="file" accept=".pdf,.jpg,.jpeg,.png,.txt,.csv,application/pdf,image/jpeg,image/png,text/plain,text/csv" onChange={event=>setGuestAttachmentFile(event.target.files?.[0]??null)} className="block w-full text-xs"/><Button type="button" variant="outline" disabled={!guestAttachmentFile||attachmentBusy} onClick={uploadGuestAttachment}>{attachmentBusy?"Uploading and scanning…":"Upload attachment"}</Button></div>}
                {["resolved", "closed", "rejected"].includes(guestTicket.status) ? (
                  <div className="mt-5 space-y-4 rounded-lg border p-4">
                    <p className="text-sm text-muted-foreground">This ticket is {guestTicket.status}. Feedback and reopening are subject to the support policy.</p>
                    {["resolved","closed"].includes(guestTicket.status)&&!guestTicket.feedback_rating&&<form onSubmit={onPublicFeedback} className="space-y-3"><h4 className="font-semibold">Rate your support experience</h4><label className="block text-sm">Rating<select value={feedbackRating} onChange={event=>setFeedbackRating(Number(event.target.value))} className={controlClass}>{[5,4,3,2,1].map(value=><option key={value} value={value}>{value} / 5</option>)}</select></label><label className="block text-sm">Feedback (optional)<textarea rows={3} maxLength={2000} value={feedbackComment} onChange={event=>setFeedbackComment(event.target.value)} className={textAreaClass}/></label><Button type="submit" variant="outline">Submit feedback</Button></form>}
                    {guestTicket.feedback_rating&&<p className="text-sm text-muted-foreground">Your feedback rating: {guestTicket.feedback_rating}/5</p>}
                    {["resolved","closed"].includes(guestTicket.status)&&<form onSubmit={onPublicReopen} className="space-y-3 border-t pt-4"><h4 className="font-semibold">Need more help?</h4><label className="block text-sm">Reason for reopening<textarea required minLength={5} maxLength={2000} value={reopenReason} onChange={event=>setReopenReason(event.target.value)} className={textAreaClass}/></label><Button type="submit" variant="outline" disabled={reopenReason.trim().length<5}>Request reopening</Button></form>}
                  </div>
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
                  setReopenReason("");
                  setFeedbackComment("");
                }}>Look up another ticket</Button>
              </div>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
