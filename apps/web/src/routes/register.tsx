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
  const starterPlan = useMemo(() => catalogue.data?.plans.find(plan => plan.code === "starter"), [catalogue.data]);
  const allModules = useMemo(() => (catalogue.data?.products ?? []).flatMap(product => product.modules), [catalogue.data]);
  const selectedRows = useMemo(() => allModules.filter(module => selectedModules.includes(module.module_key)), [allModules, selectedModules]);
  const total = planMode === "starter"
    ? Number(billingInterval === "annual" ? starterPlan?.annual_amount ?? 0 : starterPlan?.monthly_amount ?? 0)
    : selectedRows.reduce((sum, module) => sum + Number(billingInterval === "annual" ? module.annual_amount : module.monthly_amount), 0);
  const money = (value: number) => new Intl.NumberFormat("en-KE", { style: "currency", currency: "KES", maximumFractionDigits: 0 }).format(value);
  const money = (value: number) => new Intl.NumberFormat("en-KE", { style: "currency", currency: "KES", maximumFractionDigits: 0 }).format(value);\n  const mutation = useMutation({ mutationFn: api.register, onSettled: () => { submissionGuard.current = false; } });
  useEffect(() => { if (mutation.isSuccess && mutation.data.payment_url) window.location.assign(mutation.data.payment_url); }, [mutation.isSuccess, mutation.data]);

  const submitRegistration = () => {
    if (submissionGuard.current || mutation.isPending) return;
    const parsed = registerSchema.safeParse({ name, organization, email, phone, password });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    if (planMode === "starter" && !starterPlan) return setErrors({ plan: "The Starter package is currently unavailable. Please contact OneCore." });
    if (planMode === "custom" && !selectedModules.length) return setErrors({ plan: "Select at least one module to continue." });
    submissionGuard.current = true;
    setErrors({});
    if (planMode === "starter") mutation.mutate({ ...parsed.data, plan_code: "starter", billing_interval: billingInterval });
    else mutation.mutate({ ...parsed.data, module_keys: selectedModules, billing_interval: billingInterval });
  };
  const handleFieldKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") { event.preventDefault(); submitRegistration(); }
  };

  return (
    <AuthShell title="Get started" subtitle="Choose a Starter package or build a Custom package for your organisation."
      footer={<>Already have an account? <Link to="/login" className="font-medium text-primary hover:underline">Log in</Link></>}>
      {mutation.isSuccess ? (
        <div role="status" className="flex flex-col items-center rounded-xl border bg-card p-8 text-center">
          <CheckCircle2 className="size-10 text-success" />
          <p className="mt-4 text-lg font-semibold">Your business account request has been received</p>
          <p className="mt-2 text-sm text-muted-foreground">{mutation.data.message}</p>
          <p className="mt-3 text-sm font-semibold">{planMode === "starter" ? starterPlan?.name ?? "Starter" : "Custom package"} · {money(total)} / {billingInterval === "annual" ? "year" : "month"}</p>
          <p className="mt-2 text-xs text-muted-foreground">We will send the M-Pesa payment prompt to the phone number you registered. Your account stays inactive until payment is confirmed and your email is verified.</p>
        </div>
      ) : (
        <div role="form" aria-label="Create a business account" aria-busy={mutation.isPending} className="space-y-5">
          {!configured && <ApiPendingNotice feature="Registration" />}
          {mutation.isError && <div role="alert" className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"><AlertCircle className="mt-0.5 size-4 shrink-0" />{describeApiError(mutation.error)}</div>}
          <section className="space-y-4 rounded-xl border p-4">
            <div><h2 className="font-semibold">1. Choose your startup plan</h2><p className="text-xs text-muted-foreground">Starter includes a fixed set of modules. Choose Custom to select modules and see individual prices.</p></div>
            {catalogue.isPending && <p className="text-sm text-muted-foreground">Loading available plans and module prices…</p>}
            {catalogue.isError && <p role="alert" className="text-sm text-destructive">{describeApiError(catalogue.error)}</p>}
            <div className="grid gap-3 sm:grid-cols-2">
              <button type="button" aria-pressed={planMode === "starter"} onClick={() => setPlanMode("starter")} className={`rounded-xl border p-4 text-left transition-colors ${planMode === "starter" ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-muted/50"}`}>
                <span className="block font-semibold">Starter</span>
                <span className="mt-1 block text-xs text-muted-foreground">{starterPlan?.description ?? "A ready-to-use package for getting your business started."}</span>
                <span className="mt-3 block text-xs font-semibold uppercase tracking-wide text-muted-foreground">Included modules</span>
                <ul className="mt-2 grid gap-2 sm:grid-cols-2">{(starterPlan?.modules ?? []).map(module => <li key={module.module_key} className="rounded-lg bg-muted/50 p-2"><span className="block text-sm font-medium">{module.name}</span><span className="block text-xs text-muted-foreground">{money(Number(billingInterval === "annual" ? module.annual_amount : module.monthly_amount))} / {billingInterval === "annual" ? "year" : "month"}</span></li>)}</ul>
                <span className="mt-3 block text-lg font-bold">{money(Number(billingInterval === "annual" ? starterPlan?.annual_amount ?? 0 : starterPlan?.monthly_amount ?? 0))}<span className="text-xs font-normal text-muted-foreground"> / {billingInterval === "annual" ? "year" : "month"}</span></span>
                <span className="mt-1 block text-xs text-muted-foreground">Included modules are fixed and cannot be individually removed.</span>
              </button>
              <button type="button" aria-pressed={planMode === "custom"} onClick={() => setPlanMode("custom")} className={`rounded-xl border p-4 text-left transition-colors ${planMode === "custom" ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-muted/50"}`}>
                <span className="block font-semibold">Custom</span>
                <span className="mt-1 block text-xs text-muted-foreground">Build a tailored package by selecting only the modules your organisation needs.</span>
                <span className="mt-3 block text-sm font-semibold text-primary">Choose modules below</span>
              </button>
            </div>
            {planMode === "custom" && <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3"><div><h3 className="font-semibold">Custom module selection</h3><p className="text-xs text-muted-foreground">Prices are loaded from the live OneCore catalogue.</p></div>
                <Button type="button" size="sm" variant="outline" disabled={!allModules.length} onClick={() => setSelectedModules(selectedModules.length === allModules.length ? [] : allModules.map(module => module.module_key))}>{selectedModules.length === allModules.length ? "Clear all" : "Select all"}</Button>
              </div>
              {(catalogue.data?.products ?? []).map(product => <div key={product.product_key} className="space-y-2 border-t pt-3 first:border-0 first:pt-0">
                <div className="flex items-center gap-2"><Layers3 className="size-4 text-primary"/><div><h4 className="font-medium">{product.name}</h4>{product.description && <p className="text-xs text-muted-foreground">{product.description}</p>}</div></div>
                <div className="grid gap-2 sm:grid-cols-2">{product.modules.map(module => <label key={module.module_key} className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 hover:bg-muted/50">
                  <input type="checkbox" className="mt-1 size-4" checked={selectedModules.includes(module.module_key)} onChange={() => setSelectedModules(current => current.includes(module.module_key) ? current.filter(key => key !== module.module_key) : [...current, module.module_key])}/>
                  <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{module.name}</span>{module.description && <span className="mt-0.5 block text-xs text-muted-foreground">{module.description}</span>}<span className="mt-1 block text-xs font-semibold">{money(Number(billingInterval === "annual" ? module.annual_amount : module.monthly_amount))} / {billingInterval === "annual" ? "year" : "month"}</span></span>
                </label>)}</div>
              </div>)}
              {errors.plan && <p className="text-xs text-destructive">{errors.plan}</p>}
            </>}
            {errors.plan && planMode === "starter" && <p className="text-xs text-destructive">{errors.plan}</p>}
          </section>
          <section className="space-y-3 rounded-xl border p-4">
            <h2 className="font-semibold">2. Billing and total</h2>
            <div className="grid grid-cols-2 gap-2">
              <button type="button" aria-pressed={billingInterval === "monthly"} onClick={() => setBillingInterval("monthly")} className={`rounded-lg border p-3 text-sm ${billingInterval === "monthly" ? "border-primary bg-primary/5 font-semibold" : ""}`}>Monthly</button>
              <button type="button" aria-pressed={billingInterval === "annual"} onClick={() => setBillingInterval("annual")} className={`rounded-lg border p-3 text-sm ${billingInterval === "annual" ? "border-primary bg-primary/5 font-semibold" : ""}`}>Annual</button>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-muted p-3"><span className="text-sm text-muted-foreground">{planMode === "starter" ? starterPlan?.modules.length ?? 0 : selectedRows.length} {planMode === "starter" ? "included" : "selected"} modules</span><span className="text-lg font-semibold">{money(total)} <span className="text-xs font-normal text-muted-foreground">/ {billingInterval === "annual" ? "year" : "month"}</span></span></div>
            {planMode === "custom" && selectedRows.map(module => <div key={module.module_key} className="flex justify-between gap-3 text-xs text-muted-foreground"><span>{module.product_name} · {module.name}</span><span>{money(Number(billingInterval === "annual" ? module.annual_amount : module.monthly_amount))}</span></div>)}\n            <p className="text-xs text-muted-foreground">OneCore recalculates and validates the final amount before creating the payment request.</p>
          </section>
          <section className="space-y-3">
            <h2 className="font-semibold">3. Business account details</h2>
            <Field id="name" label="Full name" autoComplete="name" value={name} onChange={(event) => { setName(event.target.value); setErrors((current) => ({ ...current, name: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["name"]} />
            <Field id="organization" label="Organisation" autoComplete="organization" value={organization} onChange={(event) => { setOrganization(event.target.value); setErrors((current) => ({ ...current, organization: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["organization"]} />
            <Field id="email" label="Work email" type="email" autoComplete="email" value={email} onChange={(event) => { setEmail(event.target.value); setErrors((current) => ({ ...current, email: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["email"]} />
            <Field id="phone" label="M-Pesa phone number" type="tel" autoComplete="tel" value={phone} onChange={(event) => { setPhone(event.target.value); setErrors((current) => ({ ...current, phone: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["phone"]} placeholder="07XXXXXXXX or 2547XXXXXXXX" />
            <Field id="password" label="Password" type="password" autoComplete="new-password" value={password} onChange={(event) => { setPassword(event.target.value); setErrors((current) => ({ ...current, password: undefined })); }} onKeyDown={handleFieldKeyDown} error={errors["password"]} />
            <p className="text-xs text-muted-foreground">Use at least 12 characters, including letters and numbers. The M-Pesa prompt will be sent to your registered phone after you continue.</p>
          </section>
          <Button type="button" variant="hero" size="lg" className="w-full" onClick={submitRegistration} disabled={!configured || mutation.isPending || catalogue.isPending || (planMode === "starter" ? !starterPlan : !selectedModules.length)}>{mutation.isPending ? "Submitting request…" : "Submit business account request"}</Button>
        </div>
      )}
    </AuthShell>
  );
}
