import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/forgot-password")({
  head: () =>
    pageHead({
      title: "Reset password",
      description: "Request a secure OneCore password reset link.",
      path: "/forgot-password",
      noindex: true,
    }),
  component: ForgotPassword,
});
function ForgotPassword() {
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const mutation = useMutation({ mutationFn: api.requestPasswordReset });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    mutation.mutate(email.trim().toLowerCase());
  };
  return (
    <AuthShell
      title="Reset your password"
      subtitle="We'll send a secure reset link if an active account matches your email."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Back to sign in
        </Link>
      }
    >
      {mutation.isSuccess ? (
        <div role="status" className="rounded-xl border bg-card p-6 text-sm">
          <CheckCircle2 className="mb-3 size-7 text-success" />
          {mutation.data.message}
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {!configured && (
            <p className="rounded-lg border p-3 text-sm text-muted-foreground">
              Password reset is not connected until the API connection is configured.
            </p>
          )}
          {mutation.isError && (
            <p role="alert" className="flex gap-2 text-sm text-destructive">
              <AlertCircle className="size-4" />
              {describeApiError(mutation.error)}
            </p>
          )}
          <Field
            id="email"
            label="Account email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Button
            type="submit"
            className="w-full"
            disabled={!configured || mutation.isPending || !email.trim()}
          >
            {mutation.isPending ? "Sending…" : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
