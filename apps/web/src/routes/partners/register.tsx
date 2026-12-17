import { useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { partnerRegisterSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/partners/register")({
  head: () =>
    pageHead({
      title: "Partner application",
      description: "Apply to join the OneCore partner programme.",
      path: "/partners/register",
      noindex: true,
    }),
  component: PartnerRegister,
});

function PartnerRegister() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const mutation = useMutation({ mutationFn: api.registerPartner });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fd = new FormData(event.currentTarget);
    const parsed = partnerRegisterSchema.safeParse({
      name: fd.get("name"),
      organization: fd.get("organization"),
      email: fd.get("email"),
      password: fd.get("password"),
      partnerType: fd.get("partnerType"),
      website: fd.get("website"),
      overview: fd.get("overview"),
    });
    if (!parsed.success) {
      setErrors(fieldErrors(parsed.error.issues));
      return;
    }
    setErrors({});
    mutation.mutate(parsed.data);
  };
  return (
    <AuthShell
      title="Apply for a partner account"
      subtitle="Submit your organization details. Verify your email, then your partnership application will be reviewed."
      footer={
        <>
          Already applied?{" "}
          <a href="/partners/login" className="font-medium text-primary hover:underline">
            Partner sign in
          </a>
        </>
      }
    >
      {mutation.isSuccess ? (
        <div
          role="status"
          className="flex flex-col items-center rounded-xl border bg-card p-8 text-center"
        >
          <CheckCircle2 className="size-10 text-success" />
          <p className="mt-4 text-lg font-semibold">Verify your email</p>
          <p className="mt-1 text-sm text-muted-foreground">{mutation.data.message}</p>
          <a href="/partners/login" className="mt-4 text-sm font-semibold text-primary underline">
            Continue to partner sign in
          </a>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-4">
          {!configured && (
            <p role="alert" className="rounded-lg border p-3 text-sm text-destructive">
              The OneCore API is not connected.
            </p>
          )}
          {mutation.isError && (
            <div
              role="alert"
              className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 size-4 shrink-0" />
              {describeApiError(mutation.error)}
            </div>
          )}
          <Field id="name" label="Full name" autoComplete="name" error={errors["name"]} />
          <Field
            id="organization"
            label="Business or organization name"
            autoComplete="organization"
            error={errors["organization"]}
          />
          <Field
            id="email"
            label="Work email"
            type="email"
            autoComplete="email"
            error={errors["email"]}
          />
          <Field
            id="password"
            label="Password"
            type="password"
            autoComplete="new-password"
            error={errors["password"]}
          />
          <label className="block space-y-1 text-sm font-medium" htmlFor="partnerType">
            Partner type
            <select
              id="partnerType"
              name="partnerType"
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            >
              <option value="referral">Referral</option>
              <option value="reseller">Reseller</option>
              <option value="implementation">Implementation</option>
              <option value="integration">Integration</option>
              <option value="technology">Technology</option>
            </select>
          </label>
          <Field
            id="website"
            label="Website (optional)"
            type="url"
            autoComplete="url"
            error={errors["website"]}
          />
          <label className="block space-y-1 text-sm font-medium" htmlFor="overview">
            Tell us about your organization
            <textarea
              id="overview"
              name="overview"
              rows={4}
              className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              placeholder="Describe your services, customers and proposed partnership."
            />
            {errors["overview"] && (
              <span className="text-xs text-destructive">{errors["overview"]}</span>
            )}
          </label>
          <p className="text-xs text-muted-foreground">
            Use at least 12 characters for your password. Partner access and dashboard permissions
            are granted only after review and approval.
          </p>
          <Button
            type="submit"
            variant="hero"
            size="lg"
            className="w-full"
            disabled={!configured || mutation.isPending}
          >
            {mutation.isPending ? "Submitting application…" : "Submit partner application"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
