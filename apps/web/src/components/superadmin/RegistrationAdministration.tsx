import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, XCircle, ShieldCheck, MailCheck, CreditCard, Building2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import { toast } from "sonner";

type Row = Record<string, any>;
type Props = { can: (permission: string) => boolean };

export function RegistrationAdministration({ can }: Props) {
  const qc = useQueryClient();
  const [status, setStatus] = useState("all");
  const [reason, setReason] = useState("");
  const applications = useQuery({
    queryKey: ["superadmin-company-verifications", status],
    queryFn: () => apiRequest<Row[]>(`/admin/platform/registrations?status=${status}`),
    enabled: can("organizations.manage"),
    retry: false,
  });

  async function review(row: Row, decision: "verified" | "rejected") {
    const note = reason.trim();
    if (note.length < 5) {
      toast.error("Enter a review reason of at least five characters.");
      return;
    }
    const action = decision === "verified" ? "verify" : "reject";
    if (!window.confirm(`Are you sure you want to ${action} ${String(row.organization_name)}?`)) return;
    try {
      const result = await apiRequest<{ organization_activated: boolean; message: string }>(
        `/admin/platform/organizations/${Number(row.organization_id)}/company-verification`,
        { method: "POST", body: { decision, reason: note } },
      );
      toast.success(result.message);
      setReason("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["superadmin-company-verifications"] }),
        qc.invalidateQueries({ queryKey: ["superadmin-organizations"] }),
        qc.invalidateQueries({ queryKey: ["superadmin-subscriptions"] }),
      ]);
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  if (!can("organizations.manage")) {
    return <section className="rounded-xl border p-5 text-sm text-muted-foreground">You do not have permission to review company registrations.</section>;
  }

  return <div className="space-y-5">
    <section className="rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold">Company registrations</h2>
          <p className="mt-1 text-sm text-muted-foreground">Review legal registration details alongside the email and provider-payment activation gates. Approval alone never activates an organisation.</p>
        </div>
        <label className="text-sm">Application status
          <select value={status} onChange={event => setStatus(event.target.value)} className="ml-2 h-10 rounded-md border bg-background px-3">
            <option value="all">All registrations</option>
            <option value="pending_review">Company review pending</option>
            <option value="verified">Company verified</option>
            <option value="rejected">Company rejected</option>
            <option value="payment_pending">Payment pending</option>
            <option value="email_verification_pending">Email verification pending</option>
            <option value="awaiting_company_documents">Awaiting company documents</option>
            <option value="ready_to_activate">Ready to activate</option>
            <option value="active">Active organisations</option>
          </select>
        </label>
      </div>
      <label className="mt-4 block text-sm">Review reason (required for a decision)
        <input value={reason} onChange={event => setReason(event.target.value)} minLength={5} maxLength={500} placeholder="Explain the evidence reviewed and decision" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/>
      </label>
    </section>

    {applications.isPending ? <p className="text-sm text-muted-foreground">Loading company applications…</p>
    : applications.isError ? <section role="alert" className="rounded-xl border border-destructive/30 p-4 text-sm text-destructive">{describeApiError(applications.error)} <Button size="sm" variant="outline" className="ml-2" onClick={() => void applications.refetch()}>Retry</Button></section>
    : !applications.data?.length ? <section className="rounded-xl border p-6 text-sm text-muted-foreground">No company applications match this status.</section>
    : <div className="space-y-3">{applications.data.map(row => {
      const gates = row.activation_gates ?? {};
      const canDecide = row.company_verification_status === "pending_review";
      return <article key={String(row.organization_id)} className="space-y-4 rounded-xl border bg-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-semibold">{String(row.organization_name)} <span className="font-normal text-muted-foreground">· {String(row.organization_slug)}</span></h3>
            <p className="mt-1 text-sm text-muted-foreground">Registration {String(row.registration_number || "not supplied")} · {String(row.country || "—")} · Company review: {String(row.company_verification_status || "not submitted").replaceAll("_", " ")}</p>
            <p className="mt-1 text-xs text-muted-foreground">Owner: {String(row.owner_name || "Unknown")} · {String(row.owner_email || "No email")}</p>
          </div>
          <span className="rounded-full border px-3 py-1 text-xs font-medium">{String(row.registration_status || row.company_verification_status).replaceAll("_", " ")}</span>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border p-3 text-sm"><div className="flex items-center gap-2 font-medium"><Building2 className="size-4"/> Company review</div><p className="mt-2">{gates.company_review ? "Verified" : "Awaiting review"}</p></div>
          <div className="rounded-lg border p-3 text-sm"><div className="flex items-center gap-2 font-medium"><MailCheck className="size-4"/> Email verification</div><p className="mt-2">{gates.email_verification ? "Verified" : "Not verified"}</p></div>
          <div className="rounded-lg border p-3 text-sm"><div className="flex items-center gap-2 font-medium"><CreditCard className="size-4"/> Provider payment</div><p className="mt-2">{String(row.payment_status || "missing")} · {row.payment_amount ? `${row.payment_currency} ${row.payment_amount}` : "No payment record"}{row.payment_receipt ? ` · Receipt ${row.payment_receipt}` : ""}</p></div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <div className="text-muted-foreground">Package: {String(row.package_snapshot?.package_code || row.commercial_snapshot?.package_code || "—")} · {String(row.billing_interval || "—")} · Subscription {String(row.subscription_status || "missing")} · Order #{String(row.registration_order_id)}</div>
          <div className="flex items-center gap-2">{row.activation_ready ? <span className="flex items-center gap-1 text-sm"><ShieldCheck className="size-4"/> All activation gates passed</span> : <span className="text-xs text-muted-foreground">Activation waits for all three checks</span>}</div>
        </div>
        {row.review_reason ? <p className="text-xs text-muted-foreground">Review note: {String(row.review_reason)}</p> : null}
        {canDecide ? <div className="flex flex-wrap gap-2 border-t pt-3">
          <Button size="sm" disabled={reason.trim().length < 5} onClick={() => void review(row, "verified")}><CheckCircle2 className="mr-1 size-4"/> Verify company</Button>
          <Button size="sm" variant="destructive" disabled={reason.trim().length < 5} onClick={() => void review(row, "rejected")}><XCircle className="mr-1 size-4"/> Reject application</Button>
        </div> : null}
      </article>;
    })}</div>}
  </div>;
}
