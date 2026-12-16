import { useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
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
  const mutation = useMutation({
    mutationFn: (body: {
      full_name: string;
      organization_name: string;
      email: string;
      password: string;
      partner_type: string;
      website: string;
      overview: string;
    }) =>
      api.registerPartner({
        name: body.full_name,
        organization: body.organization_name,
        email: body.email,
        password: body.password,
        partnerType: body.partner_type as
          "referral" | "reseller" | "implementation" | "integration" | "technology",
        website: body.website,
        overview: body.overview,
      }),
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    mutation.mutate({
      full_name: String(data.get("full_name") ?? ""),
      organization_name: String(data.get("organization_name") ?? ""),
      email: String(data.get("email") ?? ""),
      password: String(data.get("password") ?? ""),
      partner_type: String(data.get("partner_type") ?? ""),
      website: String(data.get("website") ?? ""),
      overview: String(data.get("overview") ?? ""),
    });
  };
  return (
    <AuthShell
      title="Apply to become a partner"
      subtitle="Create a separate partner applicant account. Your application must be reviewed and approved before partner services are enabled."
      footer={
        <>
          Already applied?{" "}
          <a href="/partners/login" className="font-medium text-primary hover:underline">
            Partner sign in
          </a>
        </>
      }
    >
      {!configured && <ApiPendingNotice feature="Partner registration" />}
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
          {mutation.isError && (
            <div
              role="alert"
              className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 size-4 shrink-0" />
              {describeApiError(mutation.error)}
            </div>
          )}
          <Field id="full_name" label="Full name" autoComplete="name" required />
          <Field
            id="organization_name"
            label="Organization or business name"
            autoComplete="organization"
            required
          />
          <Field id="email" label="Work email" type="email" autoComplete="email" required />
          <label className="block text-sm font-medium" htmlFor="partner_type">
            Partnership type
            <select
              id="partner_type"
              name="partner_type"
              required
              className="mt-2 w-full rounded-md border bg-background px-3 py-2"
            >
              <option value="referral">Referral partner</option>
              <option value="reseller">Reseller</option>
              <option value="implementation">Implementation partner</option>
              <option value="integration">Integration partner</option>
              <option value="technology">Technology partner</option>
            </select>
          </label>
          <Field id="website" label="Website (optional)" type="url" autoComplete="url" />
          <label className="block text-sm font-medium" htmlFor="overview">
            Tell us about your organization and proposed partnership
            <textarea
              id="overview"
              name="overview"
              required
              minLength={30}
              maxLength={4000}
              rows={5}
              className="mt-2 w-full rounded-md border bg-background px-3 py-2"
            />
          </label>
          <Field
            id="password"
            label="Password"
            type="password"
            autoComplete="new-password"
            required
          />
          <p className="text-xs text-muted-foreground">
            Use at least 12 characters. Email verification is required. Submission does not grant
            partner privileges or access to customer data.
          </p>
          <Button
            type="submit"
            variant="hero"
            size="lg"
            className="w-full"
            disabled={!configured || mutation.isPending}
          >
            {mutation.isPending ? "Submitting…" : "Submit partner application"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
