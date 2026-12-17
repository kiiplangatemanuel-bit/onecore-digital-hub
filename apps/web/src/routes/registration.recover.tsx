import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { api, describeApiError } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/registration/recover")({
  head: () =>
    pageHead({
      title: "Recover organisation registration",
      description:
        "Resend secure verification and payment instructions for an incomplete OneCore registration.",
      path: "/registration/recover",
    }),
  component: RecoverRegistration,
});
function RecoverRegistration() {
  const [email, setEmail] = useState("");
  const [slug, setSlug] = useState("");
  const mutation = useMutation({
    mutationFn: () => api.recoverOrganizationRegistration(email, slug),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };
  return (
    <AuthShell
      title="Recover your registration"
      subtitle="If your organisation registration is incomplete, OneCore can securely resend the required instructions."
      footer={
        <>
          Back to{" "}
          <Link to="/register" className="font-medium text-primary hover:underline">
            organisation registration
          </Link>
        </>
      }
    >
      {mutation.isSuccess ? (
        <div role="status" className="rounded-xl border bg-card p-5">
          <p className="font-semibold">Recovery request received</p>
          <p className="mt-2 text-sm text-muted-foreground">{mutation.data.message}</p>
          <p className="mt-3 text-sm">
            Check the registered email inbox, including its spam folder.
          </p>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {mutation.isError && (
            <p
              role="alert"
              className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive"
            >
              {describeApiError(mutation.error)}
            </p>
          )}
          <Field
            id="email"
            label="Registered email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={setEmail}
          />
          <Field
            id="organization_slug"
            label="Organisation URL name"
            value={slug}
            onChange={setSlug}
          />
          <p className="text-xs text-muted-foreground">
            Enter the email address and organisation URL name used during the original application.
            For privacy, the response does not disclose whether a registration exists.
          </p>
          <Button
            type="submit"
            className="w-full"
            disabled={mutation.isPending || !email.trim() || slug.trim().length < 2}
          >
            {mutation.isPending ? "Submitting recovery request…" : "Send recovery instructions"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
