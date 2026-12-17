import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/reset-password")({
  head: () =>
    pageHead({
      title: "Choose a new password",
      description: "Complete your OneCore password reset.",
      path: "/reset-password",
      noindex: true,
    }),
  component: ResetPassword,
});
function ResetPassword() {
  const configured = isApiConfigured();
  const [token, setToken] = useState(() =>
    typeof window === "undefined"
      ? ""
      : (new URLSearchParams(window.location.search).get("token") ?? ""),
  );
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const mutation = useMutation({
    mutationFn: () => api.confirmPasswordReset(token.trim(), password),
  });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (password.length < 12 || password !== confirmPassword) return;
    mutation.mutate();
  };
  return (
    <AuthShell
      title="Choose a new password"
      subtitle="Use a strong password you haven't used on another site."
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
          {!token && (
            <Field
              id="token"
              label="Reset token"
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          )}
          <Field
            id="password"
            label="New password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
          />
          <Field
            id="confirm-password"
            label="Confirm new password"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            autoComplete="new-password"
          />
          <p className="text-xs text-muted-foreground">
            At least 12 characters. Both password fields must match.
          </p>
          <Button
            type="submit"
            className="w-full"
            disabled={
              !configured ||
              mutation.isPending ||
              token.trim().length < 32 ||
              password.length < 12 ||
              password !== confirmPassword
            }
          >
            {mutation.isPending ? "Updating…" : "Update password"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
