import { useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { applicantRegisterSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/careers/register")({
  head: () =>
    pageHead({
      title: "Create job applicant account",
      description:
        "Create a private OneCore careers account to apply for vacancies and track applications.",
      path: "/careers/register",
      noindex: true,
    }),
  component: ApplicantRegister,
});

function ApplicantRegister() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const mutation = useMutation({ mutationFn: api.registerApplicant });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fd = new FormData(event.currentTarget);
    const parsed = applicantRegisterSchema.safeParse({
      name: fd.get("name"),
      email: fd.get("email"),
      password: fd.get("password"),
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
      title="Create your applicant account"
      subtitle="Create a private job-seeker account. You do not need to register a customer organization to apply for OneCore careers."
      footer={
        <>
          Already registered?{" "}
          <a href="/careers/login" className="font-medium text-primary hover:underline">
            Applicant sign in
          </a>
        </>
      }
    >
      {!configured && <ApiPendingNotice feature="Applicant registration" />}
      {mutation.isSuccess ? (
        <div
          role="status"
          className="flex flex-col items-center rounded-xl border bg-card p-8 text-center"
        >
          <CheckCircle2 className="size-10 text-success" />
          <p className="mt-4 text-lg font-semibold">Verify your email</p>
          <p className="mt-1 text-sm text-muted-foreground">{mutation.data.message}</p>
          <p className="mt-3 text-sm text-muted-foreground">
            The verification link expires after 24 hours. Once verified, sign in to complete your
            profile, apply for open roles and track your applications.
          </p>
          <a href="/careers/login" className="mt-4 text-sm font-semibold text-primary underline">
            Go to applicant sign in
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
          <Field id="name" label="Full legal name" autoComplete="name" error={errors["name"]} />
          <Field
            id="email"
            label="Email address"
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
          <p className="text-xs text-muted-foreground">
            Use at least 12 characters, including a letter and a number. Email verification is
            required. Your applicant profile and applications are private to your account.
          </p>
          <Button
            type="submit"
            variant="hero"
            size="lg"
            className="w-full"
            disabled={!configured || mutation.isPending}
          >
            {mutation.isPending ? "Creating account…" : "Create applicant account"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
