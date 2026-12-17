import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/verify-email")({
  head: () =>
    pageHead({
      title: "Verify email",
      description: "Verify your OneCore account email address.",
      path: "/verify-email",
      noindex: true,
    }),
  component: VerifyEmail,
});
function VerifyEmail() {
  const configured = isApiConfigured();
  const [token, setToken] = useState(() =>
    typeof window === "undefined"
      ? ""
      : (new URLSearchParams(window.location.search).get("token") ?? ""),
  );
  const mutation = useMutation({ mutationFn: api.verifyEmail });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    mutation.mutate(token.trim());
  };
  return (
    <AuthShell
      title="Verify your email"
      subtitle="Open the verification link from your email, or paste its token below."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Go to sign in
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
              Email verification is not connected until the API connection is configured.
            </p>
          )}
          {mutation.isError && (
            <p role="alert" className="flex gap-2 text-sm text-destructive">
              <AlertCircle className="size-4" />
              {describeApiError(mutation.error)}
            </p>
          )}
          {!token && (
            <Field
              id="token"
              label="Verification token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              autoComplete="one-time-code"
            />
          )}
          <Button
            type="submit"
            className="w-full"
            disabled={!configured || mutation.isPending || token.trim().length < 32}
          >
            {mutation.isPending ? "Verifying…" : "Verify email"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
