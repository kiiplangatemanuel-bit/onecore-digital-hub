import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Plan = {
  id: number;
  code: string;
  name: string;
  description: string;
  amount: string;
  currency: string;
  interval: string;
  entitlements: Record<string, unknown>;
};
type Subscription = {
  id: number;
  plan_id: number;
  plan: Plan | null;
  amount: string;
  currency: string;
  billing_interval: string;
  status: string;
  starts_at: string | null;
  ends_at: string | null;
  auto_renew: boolean;
  created_at: string;
};
type Payment = {
  id: number;
  subscription_id: number;
  amount: string;
  currency: string;
  method: string;
  external_reference: string;
  status: string;
  review_note: string | null;
  created_at: string;
  verified_at: string | null;
};
type Change = {
  id: number;
  subscription_id: number;
  current_plan_name: string | null;
  requested_plan_name: string | null;
  change_type: string;
  status: string;
  request_reason: string;
  decision_note: string | null;
  created_at: string;
};
export const Route = createFileRoute("/app/billing")({
  head: () =>
    pageHead({
      title: "Billing and subscriptions",
      description: "Manage organisation subscriptions, plan changes and payment references.",
      path: "/app/billing",
      noindex: true,
    }),
  component: BillingWorkspace,
});
function BillingWorkspace() {
  const qc = useQueryClient();
  const [planId, setPlanId] = useState("");
  const [paymentFor, setPaymentFor] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<"mpesa" | "bank_transfer" | "card" | "cash">(
    "mpesa",
  );
  const [paymentReference, setPaymentReference] = useState("");
  const [changePlanId, setChangePlanId] = useState("");
  const [changeReason, setChangeReason] = useState("");
  const plans = useQuery({
    queryKey: ["subscription-plans"],
    queryFn: () => apiRequest<Plan[]>("/subscription-plans"),
    retry: false,
  });
  const subscriptions = useQuery({
    queryKey: ["subscriptions-current"],
    queryFn: () => apiRequest<Subscription[]>("/subscriptions/current"),
    retry: false,
  });
  const payments = useQuery({
    queryKey: ["subscription-payments"],
    queryFn: () => apiRequest<Payment[]>("/subscriptions/payments"),
    retry: false,
  });
  const changes = useQuery({
    queryKey: ["subscription-change-requests"],
    queryFn: () => apiRequest<Change[]>("/subscriptions/change-requests"),
    retry: false,
  });
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["subscriptions-current"] }),
      qc.invalidateQueries({ queryKey: ["subscription-payments"] }),
      qc.invalidateQueries({ queryKey: ["subscription-change-requests"] }),
      qc.invalidateQueries({ queryKey: ["workspace-access"] }),
    ]);
  };
  const start = useMutation({
    mutationFn: () =>
      apiRequest<Subscription>("/subscriptions", {
        method: "POST",
        body: { plan_id: Number(planId), auto_renew: false },
      }),
    onSuccess: async (result) => {
      toast.success("Subscription created. Submit its payment reference for verification.");
      setPaymentFor(String(result.id));
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const submitPayment = useMutation({
    mutationFn: () =>
      apiRequest("/subscriptions/" + paymentFor + "/payments", {
        method: "POST",
        body: {
          method: paymentMethod,
          external_reference: paymentReference.trim(),
          idempotency_key: "OCSUB-" + paymentFor + "-" + crypto.randomUUID(),
        },
      }),
    onSuccess: async () => {
      toast.success(
        "Payment reference submitted. The subscription remains pending until settlement is verified.",
      );
      setPaymentReference("");
      setPaymentFor("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const change = useMutation({
    mutationFn: () =>
      apiRequest("/subscriptions/" + activeSubscription!.id + "/change-requests", {
        method: "POST",
        body: { requested_plan_id: Number(changePlanId), reason: changeReason.trim() },
      }),
    onSuccess: async () => {
      toast.success("Plan change request submitted for Superadmin review");
      setChangeReason("");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const cancel = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/subscriptions/" + id + "/cancel", { method: "POST", body: {} }),
    onSuccess: async () => {
      toast.success("Subscription cancelled");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const activeSubscription = subscriptions.data?.find((item) =>
    ["active", "trialing", "past_due"].includes(item.status),
  );
  const pendingSubscription = subscriptions.data?.find((item) => item.status === "pending_payment");
  const busy =
    plans.isPending || subscriptions.isPending || payments.isPending || changes.isPending;
  const errors = [plans, subscriptions, payments, changes].filter((query) => query.isError);
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Organisation billing"
        title="Subscriptions and billing."
        intro="View your organisation's subscription, request plan changes and submit payment references. Subscription activation and entitlement changes require verified settlement and authorised review."
      />
      <Section className="max-w-5xl">
        {busy && <p className="text-sm text-muted-foreground">Loading subscription records…</p>}
        {errors.map((query, index) => (
          <p key={index} role="alert" className="mb-3 text-sm text-destructive">
            {describeApiError(query.error)}
          </p>
        ))}
        <section className="rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">Current subscription</h2>
          {(subscriptions.data ?? []).length ? (
            <div className="mt-4 space-y-3">
              {subscriptions.data?.map((item) => (
                <article key={item.id} className="rounded-lg border p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="font-semibold">{item.plan?.name ?? "Subscription plan"}</p>
                      <p className="text-sm text-muted-foreground">
                        {item.currency} {item.amount} · {item.billing_interval}
                      </p>
                    </div>
                    <span className="rounded-full border px-3 py-1 text-xs capitalize">
                      {item.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-muted-foreground">
                    Started:{" "}
                    {item.starts_at ? new Date(item.starts_at).toLocaleDateString() : "Pending"} ·
                    Ends:{" "}
                    {item.ends_at
                      ? new Date(item.ends_at).toLocaleDateString()
                      : "Not yet activated"}{" "}
                    · Automatic renewal: disabled
                  </p>
                  {["active", "trialing", "past_due", "pending_payment"].includes(item.status) && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {item.status === "pending_payment" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setPaymentFor(String(item.id))}
                        >
                          Submit payment reference
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => cancel.mutate(item.id)}
                        disabled={cancel.isPending}
                      >
                        Cancel subscription
                      </Button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-sm text-muted-foreground">
              No subscription records are available for this organisation.
            </p>
          )}
        </section>
        {!activeSubscription && !pendingSubscription && (
          <section className="mt-5 rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Start a subscription</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Choose an active plan. Only an organisation administrator can start a subscription.
            </p>
            <form
              className="mt-4 flex flex-wrap gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                start.mutate();
              }}
            >
              <select
                required
                value={planId}
                onChange={(event) => setPlanId(event.target.value)}
                className="h-10 min-w-60 flex-1 rounded-md border bg-background px-3"
              >
                <option value="">Choose a plan</option>
                {(plans.data ?? []).map((plan) => (
                  <option key={plan.id} value={plan.id}>
                    {plan.name} · {plan.currency} {plan.amount} / {plan.interval}
                  </option>
                ))}
              </select>
              <Button disabled={!planId || start.isPending}>Start subscription</Button>
            </form>
          </section>
        )}
        {pendingSubscription && (
          <section className="mt-5 rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Payment for pending subscription</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Subscription #{pendingSubscription.id} · {pendingSubscription.currency}{" "}
              {pendingSubscription.amount}. Submit an external payment reference for verification.
            </p>
            <Button
              className="mt-3"
              variant="outline"
              onClick={() => setPaymentFor(String(pendingSubscription.id))}
            >
              Enter payment reference
            </Button>
          </section>
        )}
        {activeSubscription && (
          <section className="mt-5 rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Request a plan change</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Upgrade and downgrade requests are reviewed by Superadmin. Current access remains
              unchanged until approval and any required settlement.
            </p>
            <form
              className="mt-4 grid gap-3 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                change.mutate();
              }}
            >
              <select
                required
                value={changePlanId}
                onChange={(event) => setChangePlanId(event.target.value)}
                className="h-10 rounded-md border bg-background px-3"
              >
                <option value="">Select requested plan</option>
                {(plans.data ?? [])
                  .filter(
                    (plan) =>
                      plan.id !== activeSubscription.plan_id &&
                      plan.currency === activeSubscription.currency,
                  )
                  .map((plan) => (
                    <option key={plan.id} value={plan.id}>
                      {plan.name} · {plan.currency} {plan.amount} / {plan.interval}
                    </option>
                  ))}
              </select>
              <input
                required
                minLength={3}
                maxLength={500}
                value={changeReason}
                onChange={(event) => setChangeReason(event.target.value)}
                placeholder="Reason for plan change"
                className="h-10 rounded-md border bg-background px-3"
              />
              <Button
                className="sm:col-span-2"
                disabled={!changePlanId || changeReason.trim().length < 3 || change.isPending}
              >
                Submit plan change request
              </Button>
            </form>
          </section>
        )}
        {paymentFor && (
          <section className="mt-5 rounded-xl border bg-card p-5">
            <h2 className="text-lg font-semibold">Payment reference submission</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Enter the payment reference for the selected pending subscription. Do not submit the
              same payment under a different idempotency key.
            </p>
            <PaymentForm
              method={paymentMethod}
              setMethod={setPaymentMethod}
              reference={paymentReference}
              setReference={setPaymentReference}
              submit={submitPayment}
            />
          </section>
        )}
        <section className="mt-5 rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">Payment history</h2>
          <div className="mt-3 space-y-2">
            {(payments.data ?? []).map((payment) => (
              <div
                key={payment.id}
                className="flex flex-wrap justify-between gap-2 rounded-lg border p-3 text-sm"
              >
                <span>
                  #{payment.id} · {payment.currency} {payment.amount} · {payment.method} ·{" "}
                  {payment.external_reference}
                </span>
                <span className="capitalize">{payment.status.replaceAll("_", " ")}</span>
              </div>
            ))}
            {!payments.isPending && !payments.data?.length && (
              <p className="text-sm text-muted-foreground">
                No subscription payments submitted yet.
              </p>
            )}
          </div>
        </section>
        <section className="mt-5 rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">Plan change requests</h2>
          <div className="mt-3 space-y-2">
            {(changes.data ?? []).map((item) => (
              <div key={item.id} className="rounded-lg border p-3 text-sm">
                <p className="font-medium">
                  {item.change_type} · {item.current_plan_name} → {item.requested_plan_name}
                </p>
                <p className="text-muted-foreground">{item.request_reason}</p>
                <p className="mt-1 text-xs capitalize">{item.status.replaceAll("_", " ")}</p>
                {item.decision_note && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    Decision: {item.decision_note}
                  </p>
                )}
              </div>
            ))}
            {!changes.isPending && !changes.data?.length && (
              <p className="text-sm text-muted-foreground">No plan change requests.</p>
            )}
          </div>
        </section>
        <p className="mt-5 text-xs text-muted-foreground">
          This release records external payment references only. It does not initiate recurring card
          charges or M-Pesa STK Push for existing subscriptions. The platform provider must verify
          settlement before activation or renewal; plan changes do not alter entitlements until
          approved.
        </p>
      </Section>
    </SiteLayout>
  );
}
function PaymentForm({
  method,
  setMethod,
  reference,
  setReference,
  submit,
}: {
  method: "mpesa" | "bank_transfer" | "card" | "cash";
  setMethod: (value: "mpesa" | "bank_transfer" | "card" | "cash") => void;
  reference: string;
  setReference: (value: string) => void;
  submit: { mutate: () => void; isPending: boolean };
}) {
  return (
    <form
      className="mt-4 grid gap-3 sm:grid-cols-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit.mutate();
      }}
    >
      <select
        value={method}
        onChange={(event) => setMethod(event.target.value as typeof method)}
        className="h-10 rounded-md border bg-background px-3"
      >
        <option value="mpesa">M-Pesa</option>
        <option value="bank_transfer">Bank transfer</option>
        <option value="card">Card</option>
        <option value="cash">Cash</option>
      </select>
      <input
        required
        minLength={4}
        maxLength={120}
        value={reference}
        onChange={(event) => setReference(event.target.value)}
        placeholder="External payment reference"
        className="h-10 rounded-md border bg-background px-3"
      />
      <Button type="submit" disabled={submit.isPending || !reference.trim()}>
        {submit.isPending ? "Submitting…" : "Submit payment reference"}
      </Button>
    </form>
  );
}
