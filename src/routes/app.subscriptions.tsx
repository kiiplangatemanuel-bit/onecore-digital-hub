import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CreditCard, RefreshCw, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Plan = { id: number; code: string; name: string; description: string; amount: string; currency: string; interval: string; entitlements: Record<string, unknown>; is_active: boolean };
type Subscription = { id: number; plan_id: number; plan?: Plan | null; amount: string; currency: string; billing_interval: string; status: string; starts_at?: string | null; ends_at?: string | null; auto_renew: boolean; created_at: string };
type Payment = { id: number; subscription_id: number; amount: string; currency: string; method: string; external_reference: string; status: string; review_note?: string; created_at: string; verified_at?: string | null };

export const Route = createFileRoute("/app/subscriptions")({
  head: () => pageHead({ title: "Subscriptions", description: "Manage OneCore subscription plans, payment references and subscription status.", path: "/app/subscriptions", noindex: true }),
  component: SubscriptionWorkspace,
});

function SubscriptionWorkspace() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const [planId, setPlanId] = useState("");
  const [method, setMethod] = useState("mpesa");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const plans = useQuery({ queryKey: ["subscription-plans"], queryFn: () => apiRequest<Plan[]>("/subscription-plans"), enabled: !!token, retry: false });
  const current = useQuery({ queryKey: ["subscriptions-current"], queryFn: () => apiRequest<Subscription[]>("/subscriptions/current"), enabled: !!token, retry: false });
  const payments = useQuery({ queryKey: ["subscription-payments"], queryFn: () => apiRequest<Payment[]>("/subscriptions/payments"), enabled: !!token, retry: false });
  const subscriptions = current.data ?? [];
  const active = subscriptions.find(x => ["pending_payment", "active", "past_due"].includes(x.status));
  const canStart = !active;

  async function refresh() {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["subscription-plans"] }),
      qc.invalidateQueries({ queryKey: ["subscriptions-current"] }),
      qc.invalidateQueries({ queryKey: ["subscription-payments"] }),
    ]);
  }

  async function startSubscription(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!planId) return;
    setBusy(true);
    try {
      await apiRequest("/subscriptions", { method: "POST", body: { plan_id: Number(planId), auto_renew: false } });
      toast.success("Subscription request created. Submit a payment reference to continue.");
      await refresh();
    } catch (error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }

  async function submitPayment(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!active || reference.trim().length < 4) return;
    setBusy(true);
    try {
      await apiRequest(`/subscriptions/${active.id}/payments`, { method: "POST", body: {
        method, external_reference: reference.trim(), idempotency_key: `sub-pay-${crypto.randomUUID()}`,
      }});
      setReference("");
      toast.success("Payment reference recorded. Subscription activation requires OneCore settlement verification.");
      await refresh();
    } catch (error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }

  async function cancelSubscription() {
    if (!active) return;
    setBusy(true);
    try {
      await apiRequest(`/subscriptions/${active.id}/cancel`, { method: "POST" });
      toast.success("Subscription cancelled");
      await refresh();
    } catch (error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }

  if (!token) return <SiteLayout><Section><EmptyNotice title="Sign in required" body="Subscription management is available to authenticated organization members." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /></Section></SiteLayout>;

  return <SiteLayout>
    <PageHero eyebrow="Organization billing" title="Subscriptions" intro="View available plans, manage your organization subscription and submit payment references for verification.">
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4"/> Back to workspace</Link>
    </PageHero>
    <Section>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><p className="flex items-center gap-2 text-sm text-muted-foreground"><ShieldCheck className="size-4"/> Organization access and payment verification are enforced by the OneCore API.</p><Button variant="outline" onClick={()=>void refresh()}><RefreshCw className="mr-2 size-4"/> Refresh</Button></div>
        {current.isError && <ErrorMessage message={describeApiError(current.error)}/>}
        {current.isPending ? <Loading label="Loading current subscription…"/> : active ? <div className="rounded-xl border bg-card p-5">
          <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-sm text-muted-foreground">Current subscription</p><h2 className="mt-1 text-xl font-semibold">{active.plan?.name ?? `Plan #${active.plan_id}`}</h2><p className="mt-1 text-sm text-muted-foreground">{active.currency} {active.amount} · {active.billing_interval}</p></div><span className="rounded-full bg-muted px-3 py-1 text-xs font-semibold uppercase">{active.status.replaceAll("_"," ")}</span></div>
          <div className="mt-4 grid gap-3 text-sm sm:grid-cols-3"><Info label="Starts" value={active.starts_at ? new Date(active.starts_at).toLocaleDateString() : "Pending verification"}/><Info label="Ends" value={active.ends_at ? new Date(active.ends_at).toLocaleDateString() : "Not activated"}/><Info label="Auto renewal" value={active.auto_renew ? "Enabled" : "Off"}/></div>
          {["pending_payment","active"].includes(active.status) && <form onSubmit={submitPayment} className="mt-5 grid gap-3 rounded-lg bg-muted/40 p-4 md:grid-cols-[1fr_1.5fr_auto]"><label className="text-sm">Payment method<select value={method} onChange={e=>setMethod(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="mpesa">M-Pesa</option><option value="bank_transfer">Bank transfer</option><option value="card">Card</option><option value="cash">Cash</option></select></label><label className="text-sm">External payment reference<input required minLength={4} maxLength={120} value={reference} onChange={e=>setReference(e.target.value)} placeholder="Enter the payment confirmation/reference" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><div className="flex items-end"><Button disabled={busy || reference.trim().length<4}><CreditCard className="mr-2 size-4"/> Submit reference</Button></div></form>}
          <p className="mt-3 text-xs text-muted-foreground">Submitting a reference does not execute a charge. A OneCore platform administrator must verify settlement before the subscription becomes active or renews. Automatic renewal is unavailable until a recurring mandate is configured.</p>
          {["pending_payment","active","past_due"].includes(active.status) && <Button variant="outline" className="mt-4" disabled={busy} onClick={()=>void cancelSubscription()}>Cancel subscription</Button>}
        </div> : <div className="rounded-xl border bg-card p-5"><h2 className="text-lg font-semibold">No active subscription</h2><p className="mt-1 text-sm text-muted-foreground">Choose an available plan to create a subscription request.</p>
          {plans.isPending ? <Loading label="Loading available plans…"/> : plans.isError ? <ErrorMessage message={describeApiError(plans.error)}/> : plans.data.length === 0 ? <p className="mt-4 text-sm text-muted-foreground">No active subscription plans are currently published.</p> :
          <form onSubmit={startSubscription} className="mt-4 grid gap-3 md:grid-cols-[1fr_auto]"><label className="text-sm">Available plan<select required value={planId} onChange={e=>setPlanId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="">Select a plan</option>{plans.data.map(plan=><option key={plan.id} value={plan.id}>{plan.name} — {plan.currency} {plan.amount} / {plan.interval}</option>)}</select></label><div className="flex items-end"><Button disabled={busy || !planId}>Request subscription</Button></div></form>}
          <p className="mt-3 text-xs text-muted-foreground">Subscription requests are limited to organization administrators. Payment verification is handled by OneCore; this page does not claim automated M-Pesa, card or bank execution.</p>
        </div>}
        <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">Subscription payment history</h2>{payments.isPending ? <Loading label="Loading payment history…"/> : payments.isError ? <ErrorMessage message={describeApiError(payments.error)}/> : (payments.data ?? []).length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No subscription payment references have been submitted.</p> : <div className="mt-3 overflow-x-auto"><table className="w-full min-w-[620px] text-left text-sm"><thead><tr className="border-b text-muted-foreground"><th className="py-2">Date</th><th>Method</th><th>Reference</th><th>Amount</th><th>Status</th></tr></thead><tbody>{payments.data.map(payment=><tr key={payment.id} className="border-b last:border-0"><td className="py-3">{new Date(payment.created_at).toLocaleDateString()}</td><td>{payment.method}</td><td>{payment.external_reference}</td><td>{payment.currency} {payment.amount}</td><td className="capitalize">{payment.status.replaceAll("_"," ")}</td></tr>)}</tbody></table></div>}</div>
      </div>
    </Section>
  </SiteLayout>;
}
function Loading({label}:{label:string}) { return <p className="mt-4 text-sm text-muted-foreground">{label}</p>; }
function ErrorMessage({message}:{message:string}) { return <p role="alert" className="mt-3 text-sm text-destructive">{message}</p>; }
function Info({label,value}:{label:string;value:string}) { return <div className="rounded-lg bg-muted/40 p-3"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-1 font-medium">{value}</p></div>; }
