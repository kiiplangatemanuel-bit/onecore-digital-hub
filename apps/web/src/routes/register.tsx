import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { registerSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/register")({
  head: () =>
    pageHead({
      title: "Register your organisation",
      description:
        "Choose an integrated OneCore solution package and create your organisation workspace.",
      path: "/register",
    }),
  component: Register,
});

function Register() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [planCode, setPlanCode] = useState<"starter" | "custom" | "enterprise">("starter");
  const [solutionCategories, setSolutionCategories] = useState<string[]>([]);
  const [billingInterval, setBillingInterval] = useState<"monthly" | "annual">("monthly");
  const options = useQuery({
    queryKey: ["public-registration-options", solutionCategories],
    queryFn: () => api.registrationOptions(solutionCategories),
    enabled: configured,
    retry: 1,
  });
  const mutation = useMutation({ mutationFn: api.register });
  const plans = options.data?.plans ?? [];
  const selectedPlan = plans.find((item) => item.code === planCode);
  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = registerSchema.safeParse({
      name: fd.get("name"),
      organization: fd.get("organization"),
      email: fd.get("email"),
      password: fd.get("password"),
    });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    const phone = String(fd.get("phone") ?? "").trim();
    const companyRegistrationNumber = String(fd.get("company_registration_number") ?? "").trim();
    if (companyRegistrationNumber.length < 2 || companyRegistrationNumber.length > 100) {
      setErrors({
        company_registration_number: "Enter a valid company or business registration number.",
      });
      return;
    }
    if (!/^\\+?[0-9]{9,15}$/.test(phone.replace(/[\\s()-]/g, ""))) {
      setErrors({
        phone: "Enter a valid mobile number including country code, for example +254712345678.",
      });
      return;
    }
    if (planCode === "custom" && solutionCategories.length === 0) {
      setErrors({ solutions: "Select at least one integrated solution category." });
      return;
    }
    if (!selectedPlan) {
      setErrors({
        solutions: "This package is not currently available. Refresh the catalogue and try again.",
      });
      return;
    }
    setErrors({});
    mutation.mutate({
      ...parsed.data,
      phone,
      companyRegistrationNumber,
      planCode,
      solutionCategories: planCode === "custom" ? solutionCategories : [],
      billingInterval,
      industry: String(fd.get("industry") || "general"),
      country: String(fd.get("country") || "KE"),
      timezone: String(fd.get("timezone") || "Africa/Nairobi"),
    });
  };
  const toggleCategory = (key: string) =>
    setSolutionCategories((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key],
    );

  return (
    <AuthShell
      title="Register your organisation"
      subtitle="One organisation. One connected operating system."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Organisation sign in
          </Link>
          <span className="mx-2">·</span>
          <Link to="/registration/recover" className="font-medium text-primary hover:underline">
            Recover an incomplete registration
          </Link>
        </>
      }
    >
      {mutation.isSuccess ? (
        <div role="status" className="space-y-4 rounded-xl border bg-card p-6">
          <div className="flex items-center gap-3">
            <CheckCircle2 className="size-8 text-success" />
            <div>
              <p className="font-semibold">Organisation application created</p>
              <p className="text-sm text-muted-foreground">{mutation.data.message}</p>
            </div>
          </div>
          <div className="rounded-lg bg-muted p-4 text-sm">
            <p className="font-medium">{mutation.data.organization.name}</p>
            <p className="mt-1">
              Initial subscription: KES {mutation.data.amount} / {mutation.data.billing_interval}
            </p>
            <p className="mt-1 text-muted-foreground">
              Your workspace remains inactive until email verification, company registration review
              and provider-confirmed subscription payment are complete.
            </p>
          </div>
          <Button asChild className="w-full">
            <a href={mutation.data.payment_url}>
              Continue to secure payment <ArrowRight className="ml-2 size-4" />
            </a>
          </Button>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-5">
          {!configured && <ApiPendingNotice feature="Organisation registration" />}
          {mutation.isError && (
            <div
              role="alert"
              className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 size-4 shrink-0" />
              {describeApiError(mutation.error)}
            </div>
          )}
          <section className="space-y-3">
            <h2 className="font-semibold">1. Choose your package</h2>
            <p className="text-sm text-muted-foreground">
              Starter has a fixed set of integrated solutions. Custom lets you select complete
              solution categories. Enterprise includes all configured categories.
            </p>
            <div className="grid gap-3 sm:grid-cols-3">
              {(["starter", "custom", "enterprise"] as const).map((code) => {
                const packageData = plans.find((item) => item.code === code);
                return (
                  <button
                    key={code}
                    type="button"
                    onClick={() => setPlanCode(code)}
                    className={`rounded-xl border p-4 text-left transition ${planCode === code ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:border-primary/50"}`}
                  >
                    <span className="font-semibold">
                      {code === "starter" ? "Starter" : code === "custom" ? "Custom" : "Enterprise"}
                    </span>
                    <span className="mt-1 block text-xs text-muted-foreground">
                      {code === "starter"
                        ? "Fixed essentials"
                        : code === "custom"
                          ? "Choose your solutions"
                          : "Complete configured portfolio"}
                    </span>
                    {packageData && (
                      <span className="mt-3 block text-sm font-semibold">
                        KES{" "}
                        {billingInterval === "monthly"
                          ? packageData.monthly_amount
                          : packageData.annual_amount}{" "}
                        / {billingInterval}
                      </span>
                    )}
                    {!packageData && code !== "custom" && (
                      <span className="mt-3 block text-xs text-muted-foreground">
                        Not currently available
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  checked={billingInterval === "monthly"}
                  onChange={() => setBillingInterval("monthly")}
                />{" "}
                Monthly
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="radio"
                  checked={billingInterval === "annual"}
                  onChange={() => setBillingInterval("annual")}
                />{" "}
                Annual
              </label>
            </div>
          </section>
          {planCode === "custom" && (
            <section className="space-y-3 rounded-xl border p-4">
              <h2 className="font-semibold">Select integrated solution categories</h2>
              <p className="text-sm text-muted-foreground">
                Each selection is a complete connected business system, not an individual module.
              </p>
              {options.isPending && (
                <p className="text-sm text-muted-foreground">Loading solution catalogue…</p>
              )}
              {options.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {describeApiError(options.error)}
                </p>
              )}
              <div className="grid gap-2 sm:grid-cols-2">
                {(options.data?.solutions ?? []).map((solution) => (
                  <label
                    key={solution.key}
                    className="flex items-start gap-3 rounded-lg border p-3"
                  >
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={solutionCategories.includes(solution.key)}
                      disabled={!solution.available || solution.settings?.enabled === false}
                      onChange={() => toggleCategory(solution.key)}
                    />
                    <span>
                      <span className="block text-sm font-medium">{solution.name}</span>
                      <span className="block text-xs text-muted-foreground">
                        {solution.settings?.enabled === false
                          ? "Disabled by Superadmin"
                          : solution.available
                            ? `${solution.modules.length} configured capabilities`
                            : "Not yet configured for online subscription"}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
              {errors.solutions && <p className="text-sm text-destructive">{errors.solutions}</p>}
              {selectedPlan && (
                <p className="text-sm font-semibold">
                  Selected package: KES{" "}
                  {billingInterval === "monthly"
                    ? selectedPlan.monthly_amount
                    : selectedPlan.annual_amount}{" "}
                  / {billingInterval}
                </p>
              )}
            </section>
          )}
          {planCode !== "custom" && selectedPlan && (
            <section className="rounded-xl border p-4">
              <h2 className="font-semibold">Included integrated solutions</h2>
              <ul className="mt-2 space-y-1 text-sm">
                {selectedPlan.category_names.map((name) => (
                  <li key={name}>✓ {name}</li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-muted-foreground">
                Included solutions are fixed and cannot be individually removed.
              </p>
            </section>
          )}
          {options.isError && (
            <p role="alert" className="text-sm text-destructive">
              {describeApiError(options.error)}
            </p>
          )}
          <section className="space-y-3">
            <h2 className="font-semibold">2. Organisation details</h2>
            <Field
              id="organization"
              label="Legal or trading name"
              autoComplete="organization"
              error={errors["organization"]}
            />
            <Field id="industry" label="Industry / business type" error={errors["industry"]} />
            <Field
              id="company_registration_number"
              label="Company / business registration number"
              error={errors["company_registration_number"]}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <Field
                id="country"
                label="Country code"
                defaultValue="KE"
                error={errors["country"]}
              />
              <Field
                id="timezone"
                label="Timezone"
                defaultValue="Africa/Nairobi"
                error={errors["timezone"]}
              />
            </div>
          </section>
          <section className="space-y-3">
            <h2 className="font-semibold">3. Authorised representative</h2>
            <Field id="name" label="Full name" autoComplete="name" error={errors["name"]} />
            <Field
              id="email"
              label="Work email"
              type="email"
              autoComplete="email"
              error={errors["email"]}
            />
            <Field
              id="phone"
              label="Mobile number (used for M-Pesa)"
              type="tel"
              autoComplete="tel"
              error={errors["phone"]}
            />
            <Field
              id="password"
              label="Password"
              type="password"
              autoComplete="new-password"
              error={errors["password"]}
            />
            <p className="text-xs text-muted-foreground">
              Use at least 12 characters, including letters and numbers. We will send an email
              verification link.
            </p>
          </section>
          <Button
            type="submit"
            variant="hero"
            size="lg"
            className="w-full"
            disabled={!configured || mutation.isPending || options.isPending || !selectedPlan}
          >
            {mutation.isPending ? "Submitting application…" : "Create organisation and continue"}
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            By continuing, you confirm that you are authorised to register this organisation and
            accept the applicable OneCore terms.
          </p>
        </form>
      )}
    </AuthShell>
  );
}
