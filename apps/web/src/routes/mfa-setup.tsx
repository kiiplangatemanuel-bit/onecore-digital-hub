import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/mfa-setup")({
  head: () =>
    pageHead({
      title: "Set up multi-factor authentication",
      description: "Secure your OneCore account.",
      path: "/mfa-setup",
      noindex: true,
    }),
  component: MfaSetup,
});
function MfaSetup() {
  const configured = isApiConfigured();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const enroll = useMutation({ mutationFn: api.startMfaEnrollment });
  const confirm = useMutation({ mutationFn: api.confirmMfaEnrollment });
  const submitPassword = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    enroll.mutate(password);
  };
  const submitCode = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    confirm.mutate(code.trim());
  };
  const error = enroll.error ?? confirm.error;
  return (
    <AuthShell
      title="Secure your account"
      subtitle="Multi-factor authentication is required by your organization or platform administrator role."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Return to sign in
        </Link>
      }
    >
      {!configured && (
        <p className="mb-4 rounded-lg border p-3 text-sm text-muted-foreground">
          The OneCore API is not connected.
        </p>
      )}
      {error && (
        <p role="alert" className="mb-4 flex gap-2 text-sm text-destructive">
          <AlertCircle className="size-4" />
          {describeApiError(error)}
        </p>
      )}
      {confirm.isSuccess ? (
        <div role="status" className="space-y-4 rounded-xl border bg-card p-5">
          <CheckCircle2 className="size-8 text-success" />
          <h2 className="font-semibold">MFA enabled</h2>
          <p className="text-sm text-muted-foreground">{confirm.data.message}</p>
          <div className="rounded-lg bg-muted p-3">
            <p className="mb-2 text-sm font-medium">Save these recovery codes securely</p>
            <pre className="whitespace-pre-wrap text-xs">
              {confirm.data.recovery_codes.join("\n")}
            </pre>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={() => navigator.clipboard.writeText(confirm.data.recovery_codes.join("\n"))}
            >
              <Copy className="mr-2 size-4" />
              Copy codes
            </Button>
          </div>
          <Button asChild className="w-full">
            <a href="/login">Sign in again</a>
          </Button>
        </div>
      ) : enroll.isSuccess ? (
        <div className="space-y-4">
          <div className="rounded-lg border bg-card p-4">
            <h2 className="font-semibold">Add this account to your authenticator app</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              In Google Authenticator, Microsoft Authenticator or another TOTP app, add a new
              account using this setup key or URI.
            </p>
            <p className="mt-3 break-all rounded bg-muted p-3 font-mono text-xs">
              {enroll.data.secret}
            </p>
            <p className="mt-2 break-all text-xs text-muted-foreground">
              {enroll.data.otpauth_uri}
            </p>
          </div>
          <form onSubmit={submitCode} className="space-y-4">
            <Field
              id="code"
              label="Six-digit authenticator code"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              autoComplete="one-time-code"
            />
            <Button
              type="submit"
              className="w-full"
              disabled={confirm.isPending || !/^\d{6}$/.test(code.trim())}
            >
              {confirm.isPending ? "Confirming…" : "Enable MFA"}
            </Button>
          </form>
        </div>
      ) : (
        <form onSubmit={submitPassword} className="space-y-4">
          <Field
            id="password"
            label="Confirm your password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
          <Button
            type="submit"
            className="w-full"
            disabled={!configured || enroll.isPending || !password}
          >
            {enroll.isPending ? "Preparing setup…" : "Continue to authenticator setup"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
