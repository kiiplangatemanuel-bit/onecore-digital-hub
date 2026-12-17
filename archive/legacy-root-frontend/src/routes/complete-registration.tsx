import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Smartphone } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/complete-registration")({
  head: () =>
    pageHead({
      title: "Complete business registration",
      description: "Pay for your selected OneCore modules using M-Pesa.",
      path: "/complete-registration",
      noindex: true,
    }),
  component: CompleteRegistration,
});

function CompleteRegistration() {
  const configured = isApiConfigured();
  const [token] = useState(() =>
    typeof window === "undefined"
      ? ""
      : (new URLSearchParams(window.location.search).get("token") ?? ""),
  );
  const qc = useQueryClient();
  const order = useQuery({
    queryKey: ["registration-payment", token],
    queryFn: () => api.registrationPaymentDetails(token),
    enabled: token.length >= 32,
    refetchInterval: (query) => (query.state.data?.status === "paid" ? false : 5000),
    retry: 1,
  });
  const payment = useMutation({
    mutationFn: () => api.initiateRegistrationPayment(token),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["registration-payment", token] });
    },
  });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    payment.mutate();
  };
  const details = order.data;
  return (
    <AuthShell
      title="Activate your business account"
      subtitle="Complete your first module subscription payment securely with M-Pesa."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Go to sign in
        </Link>
      }
    >
      {!configured && (
        <p className="rounded-lg border p-3 text-sm text-muted-foreground">
          The OneCore API is not connected.
        </p>
      )}
      {!token && (
        <p
          role="alert"
          className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive"
        >
          The payment link is missing its secure token. Use the complete link sent to your email.
        </p>
      )}
      {order.isPending && token && (
        <p className="text-sm text-muted-foreground">Loading your registration request…</p>
      )}
      {order.isError && (
        <p role="alert" className="flex gap-2 text-sm text-destructive">
          <AlertCircle className="size-4" />
          {describeApiError(order.error)}
        </p>
      )}
      {details && (
        <div className="space-y-4">
          <section className="rounded-xl border p-4">
            <p className="text-xs uppercase tracking-wide text-muted-foreground">
              Business account
            </p>
            <h2 className="mt-1 font-semibold">{details.organization_name}</h2>
            <div className="mt-3 divide-y">
              {details.modules.map((module, index) => (
                <div
                  key={module.module_name + index}
                  className="flex justify-between gap-3 py-2 text-sm"
                >
                  <span>
                    {module.product_name} · {module.module_name}
                  </span>
                  <span className="font-medium">
                    {module.currency} {module.amount}
                  </span>
                </div>
              ))}
            </div>
            <div className="mt-3 flex items-center justify-between border-t pt-3">
              <span className="font-semibold">Total · {details.billing_interval}</span>
              <span className="text-xl font-bold">
                {details.currency} {details.amount}
              </span>
            </div>
          </section>
          {details.status === "paid" ? (
            <div role="status" className="rounded-xl border border-success/40 bg-success/5 p-4">
              <CheckCircle2 className="mb-2 size-7 text-success" />
              <h2 className="font-semibold">Payment confirmed</h2>
              <p className="mt-1 text-sm">
                {details.message} If you have not verified your email yet, open the verification
                email sent during registration.
              </p>
              <Link
                to="/login"
                className="mt-3 inline-block text-sm font-medium text-primary underline"
              >
                Continue to sign in
              </Link>
            </div>
          ) : (
            <form onSubmit={submit} className="space-y-4 rounded-xl border p-4">
              <div>
                <h2 className="font-semibold">Pay using M-Pesa</h2>
                <p className="text-xs text-muted-foreground">
                  The STK Push will be sent to your registered number {details.phone_masked}. You do
                  not need to enter it again.
                </p>
              </div>
              {payment.isError && (
                <p role="alert" className="flex gap-2 text-sm text-destructive">
                  <AlertCircle className="size-4" />
                  {describeApiError(payment.error)}
                </p>
              )}
              {payment.data && (
                <p role="status" className="rounded-lg bg-muted p-3 text-sm">
                  {payment.data.customer_message ||
                    payment.data.message ||
                    "M-Pesa prompt requested. Check your phone and complete the payment."}{" "}
                  Payment status updates automatically.
                </p>
              )}
              {details.status === "failed" && (
                <p className="text-sm text-destructive">
                  The previous payment attempt failed. You can try again.
                </p>
              )}
              {details.status === "exception" && (
                <p className="text-sm text-destructive">
                  The previous provider response needs reconciliation. Contact OneCore support
                  before trying again.
                </p>
              )}
              <Button
                type="submit"
                className="w-full"
                disabled={
                  !configured ||
                  payment.isPending ||
                  ["initiating", "pending_provider", "exception"].includes(details.status)
                }
              >
                <Smartphone className="mr-2 size-4" />
                {payment.isPending
                  ? "Requesting M-Pesa prompt…"
                  : `Pay KES ${details.amount} with M-Pesa`}
              </Button>
              <p className="text-xs text-muted-foreground">
                Your account and selected modules activate only after a successful Safaricom
                callback and email verification. Do not share your M-Pesa PIN.
              </p>
            </form>
          )}
        </div>
      )}
    </AuthShell>
  );
}
