import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { loginSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/login")({
  head: () => pageHead({ title: "Log in", description: "Log in to your OneCore workspace.", path: "/login" }),
  component: Login,
});

function Login() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const mutation = useMutation({ mutationFn: api.login });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = loginSchema.safeParse({ email: fd.get("email"), password: fd.get("password") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    mutation.mutate(parsed.data);
  };

  return (
    <AuthShell
      title="Log in"
      subtitle="Access your OneCore workspace."
      footer={<>New to OneCore? <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link></>}
    >
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {!configured && <ApiPendingNotice feature="Sign-in" />}
        {mutation.isError && (
          <div role="alert" className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
            <AlertCircle className="mt-0.5 size-4 shrink-0" />{describeApiError(mutation.error)}
          </div>
        )}
        {mutation.isSuccess && (
          <div role="status" className="rounded-lg border border-success/40 bg-success/10 p-3 text-sm">
            {mutation.data.mfa_enrollment_required
              ? "Your administrator account must complete multi-factor authentication setup before continuing."
              : mutation.data.mfa_required
                ? "Multi-factor verification is required. Complete the challenge to continue."
                : "Signed in successfully. Your secure session is ready."}
            {mutation.data.access_token && !mutation.data.mfa_enrollment_required && !mutation.data.mfa_required && (
              <a href="/app" className="mt-3 block font-semibold text-primary underline-offset-4 hover:underline">Open your workspace →</a>
            )}
          </div>
        )}
        <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]} />
        <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || mutation.isPending}>
          {mutation.isPending ? "Signing in…" : "Log in"}
        </Button>
        <p className="text-center text-sm">
          <Link to="/support" className="text-muted-foreground hover:text-foreground">Trouble signing in? Contact support</Link>
        </p>
      </form>
    </AuthShell>
  );
}
