import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Layers3 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { registerSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/register")({
  head: () => pageHead({ title: "Create a business account", description: "Choose a Starter or Custom OneCore package and register your organisation.", path: "/register" }),
  component: Register,
});

export function Register() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const submissionGuard = useRef(false);
  const [name, setName] = useState("");
  const [organization, setOrganization] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [planMode, setPlanMode] = useState<"starter" | "custom">("starter");
  const [selectedModules, setSelectedModules] = useState<string[]>([]);
  const [billingInterval, setBillingInterval] = useState<"monthly" | "annual">("monthly");
  const catalogue = useQuery({ queryKey: ["registration-options"], queryFn: ({signal}) => api.listRegistrationOptions(signal), staleTime: 60_000 });
  const allKeys = useMemo(() => (catalogue.data ?? []).flatMap(p => p.modules.map(m => m.module_key)), [catalogue.data]);
  const starterPreferredKeys = ["crm", "billing", "finance", "inventory"];
  const starterRows = useMemo(() => {
    const rows = (catalogue.data ?? []).flatMap(p => p.modules);
    const preferred = rows.filter(m => starterPreferredKeys.includes(m.module_key));
    return preferred.length ? preferred : rows.slice(0, Math.min(4, rows.length));
  }, [catalogue.data]);
  useEffect(() => {
    if (planMode === "starter" && catalogue.isSuccess) setSelectedModules(starterRows.map(m => m.module_key));
  }, [planMode, catalogue.isSuccess, starterRows]);
  const selectedRows = useMemo(() => (catalogue.data ?? []).flatMap(p => p.modules).filter(m => selectedModules.includes(m.module_key)), [catalogue.data, selectedModules]);
  const total = selectedRows.reduce((sum, m) => sum + Number(billingInterval === "annual" ? m.annual_amount : m.monthly_amount), 0);
  const mutation = useMutation({ mutationFn: api.register, onSettled: () => { submissionGuard.current = false; } });
  useEffect(() => { if (mutation.isSuccess && mutation.data.payment_url) window.location.assign(mutation.data.payment_url); }, [mutation.isSuccess, mutation.data]);
  const toggle = (key: string) => setSelectedModules(current => current.includes(key) ? current.filter(x => x !== key) : [...current, key]);
  const submitRegistration = () => {
    if (submissionGuard.current || mutation.isPending) return;
    const parsed = registerSchema.safeParse({ name, organization, email, phone, password });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    if (!selectedModules.length) return setErrors({ modules: planMode === "starter" ? "The Starter package has no currently available modules. Please choose Custom or contact OneCore." : "Select at least one module to continue." });
    submissionGuard.current = true;
    setErrors({});
    mutation.mutate({ ...parsed.data, module_keys: selectedModules, billing_interval: billingInterval });
  };
  const handleFieldKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      submitRegistration();
    }
  };
  const money = (value: number) => new Intl.NumberFormat("en-KE", { style: "currency", currency: "KES", maximumFractionDigits: 0 }).format(value);
  return (
    <AuthShell title="Get started" subtitle="Choose a Starter package or build a Custom package for your organisation."
      footer={<>Already have an account? <Link to="/login" className="font-medium text-primary hover:underline">Log in</Link></>}>
      {mutation.isSuccess ? (
        <div role="status" className="flex flex-col items-center rounded-xl border bg-card p-8 text-center">
          <CheckCircle2 className="size-10 text-success" />
          <p className="mt-4 text-lg font-semibold">Your business account request has been received</p>
          <p className="mt-2 text-sm text-muted-foreground">{mutation.data.message}</p>
          <p className="mt-3 text-sm font-semibold">Requested modules: {selectedModules.length} · {money(total)} / {billingInterval === "annual" ? "year" : "month"}</p>
          <p className="mt-2 text-xs text-muted-foreground">We will send the M-Pesa payment prompt to the phone number you registered. Your account stays inactive until payment is confirmed and your email is verified.</p>
        </div>
      ) : (
        <div role="form" aria-label="Create a business account" aria-busy={mutation.isPending} className="space-y-5">
          {!configured && <ApiPendingNotice feature="Registration" />}
          {mutation.isError && <div role="alert" className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"><AlertCircle className="mt-0.5 size-4 shrink-0" />{describeApiError(mutation.error)}</div>}
          <section className="space-y-4 rounded-xl border p-4">
            <div><h2 className="font-semibold">1. Choose your startup plan</h2><p className="text-xs text-muted-foreground">Start with the essential OneCore tools, or build a custom package.</p></div>
            <div className="grid gap-3 sm:grid-cols-2">
              <button type="button" aria-pressed={planMode === "starter"} onClick={() => setPlanMode("starter")} className={`rounded-xl border p-4 text-left transition ${planMode === "starter" ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-muted/50"}`}>
                <span className="flex items-center justify-between gap-2"><strong className="text-base">Starter</strong>{planMode === "starter" && <CheckCircle2 className="size-5 text-primary"/>}</span>
                <span className="mt-1 block text-xs text-muted-foreground">A ready-to-use package for getting your business started.</span>
                <span className="mt-3 block text-xs font-semibold uppercase tracking-wide text-muted-foreground">Included modules</span>
                <span className="mt-2 flex flex-wrap gap-1.5">{starterRows.map(m => <span key={m.module_key} className="rounded-full bg-muted px-2 py-1 text-xs">{m.name}</span>)}</span>
                <span className="mt-3 block text-lg font-bold">{money(starterRows.reduce((sum,m)=>sum+Number(billingInterval === "annual" ? m.annual_amount : m.monthly_amount),0))}<span className="text-xs font-normal text-muted-foreground"> / {billingInterval === "annual" ? "year" : "month"}</span></span>
              </button>
              <button type="button" aria-pressed={planMode === "custom"} onClick={() => setPlanMode("custom")} className={`rounded-xl border p-4 text-left transition ${planMode === "custom" ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-muted/50"}`}>
                <span className="flex items-center justify-between gap-2"><strong className="text-base">Custom</strong>{planMode === "custom" && <CheckCircle2 className="size-5 text-primary"/>}</span>
                <span className="mt-1 block text-xs text-muted-foreground">Choose only the products and modules your organisation needs.</span>
                <span className="mt-3 block text-sm font-semibold">Build your own package</span>
                <span className="mt-1 block text-xs text-muted-foreground">Pricing updates from the live catalogue.</span>
              </button>
            </div>
            {planMode === "custom" && <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
                <div><h3 className="font-semibold">Custom module selection</h3><p className="text-xs text-muted-foreground">Select modules across the product categories below.</p></div>
                <Button type="button" size="sm" variant="outline" disabled={!allKeys.length} onClick={() => setSelectedModules(selectedModules.length === allKeys.length ? [] : allKeys)}>{selectedModules.length === allKeys.length ? "Clear all" : "Select all"}</Button>
              </div>
              {catalogue.isPending && <p className="text-sm text-muted-foreground">Loading available products and module prices…</p>}
              {catalogue.isError && <p role="alert" className="text-sm text-destructive">{describeApiError(catalogue.error)}</p>}
              {(catalogue.data ?? []).map(product => <div key={product.product_key} className="space-y-2 border-t pt-3 first:border-0 first:pt-0">
                <div className="flex items-center gap-2"><Layers3 className="size-4 text-primary"/><div><h4 className="font-medium">{product.name}</h4>{product.description && <p className="text-xs text-muted-foreground">{product.description}</p>}</div></div>
                <div className="grid gap-2 sm:grid-cols-2">{product.modules.map(module => <label key={module.module_key} className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 hover:bg-muted/50">
                  <input type="checkbox" className="mt-1 size-4" checked={selectedModules.includes(module.module_key)} onChange={() => toggle(module.module_key)}/>
                  <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{module.name}</span>{module.description && <span className="mt-0.5 block text-xs text-muted-foreground">{module.description}</span>}<span className="mt-1 block text-xs font-semibold">{money(Number(billingInterval === "annual" ? module.annual_amount : module.monthly_amount))} / {billingInterval === "annual" ? "year" : "month"}</span></span>
                </label>)}</div>
              </div>)}
              {errors.modules && <p className="text-xs text-destructive">{errors.modules}</p>}
            </>}
          </section>
          <section className="space-y-3 rounded-xl border p-4">
            <h2 className="font-semibold">2. Billing and total</h2>
            <div className="grid grid-cols-2 gap-2">
              <button type="button" aria-pressed={billingInterval === "monthly"} onClick={() => setBillingInterval("monthly")} className={`rounded-lg border p-3 text-sm ${billingInterval === "monthly" ? "border-primary bg-primary/5 font-semibold" : ""}`}>Monthly</button>
              <button type="button" aria-pressed={billingInterval === "annual"} onClick={() => setBillingInterval("annual")} className={`rounded-lg border p-3 text-sm ${billingInterval === "annual" ? "border-primary bg-primary/5 font-semibold" : ""}`}>Annual</button>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-muted p-3"><span className="text-sm text-muted-foreground">{selectedRows.length} modules selected</span><span className="text-lg font-semibold">{money(total)} <span className="text-xs font-normal text-muted-foreground">/ {billingInterval === "annual" ? "year" : "month"}</span></span></div>
            {selectedRows.map(m => <div key={m.module_key} className="flex justify-between gap-3 text-xs text-muted-foreground"><span>{m.product_name} · {m.name}</span><span>{money(Number(billingInterval === "annual" ? m.annual_amount : m.monthly_amount))}</span></div>)}
            <p className="text-xs text-muted-foreground">The final amount is recalculated and validated by OneCore when you submit. M-Pesa payments are collected in whole Kenyan shillings.</p>
          </section>
          <section className="space-y-3">
            <h2 className="font-semibold">3. Business account details</h2>
            <Field id="name" label="Full name" autoComplete="name" value={name} onChange={(event) => { setName(event.target.value); setErrors((current) => ({ ...current, name: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["name"]} />
            <Field id="organization" label="Organisation" autoComplete="organization" value={organization} onChange={(event) => { setOrganization(event.target.value); setErrors((current) => ({ ...current, organization: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["organization"]} />
            <Field id="email" label="Work email" type="email" autoComplete="email" value={email} onChange={(event) => { setEmail(event.target.value); setErrors((current) => ({ ...current, email: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["email"]} />
            <Field id="phone" label="M-Pesa phone number" type="tel" autoComplete="tel" value={phone} onChange={(event) => { setPhone(event.target.value); setErrors((current) => ({ ...current, phone: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["phone"]} placeholder="07XXXXXXXX or 2547XXXXXXXX" />
            <Field id="password" label="Password" type="password" autoComplete="new-password" value={password} onChange={(event) => { setPassword(event.target.value); setErrors((current) => ({ ...current, password: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["password"]} />
            <p className="text-xs text-muted-foreground">Use at least 12 characters, including letters and numbers. We are opening the secure payment step. The M-Pesa prompt will be sent to your registered phone.</p>
          </section>
          <Button type="button" variant="hero" size="lg" className="w-full" onClick={submitRegistration} disabled={!configured || mutation.isPending || catalogue.isPending || !selectedModules.length}>{mutation.isPending ? "Submitting request…" : "Submit business account request"}</Button>
        </div>
      )}
    </AuthShell>
  );
}
