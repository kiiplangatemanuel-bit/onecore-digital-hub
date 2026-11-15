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
  const [code, setCode] = useState("");
  const [challengeNotice, setChallengeNotice] = useState("");
  const [challengeExpired, setChallengeExpired] = useState(false);
  async function redirectToDashboard() {\n    try {\n      const user = await api.me();\n      const role = user.platform_role.toLowerCase().replace(/[\\s-]+/g, "_");\n      window.location.assign(role.includes("superadmin") || role.includes("platform_admin") ? "/superadmin" : "/app");\n    } catch {\n      window.location.assign("/app");\n    }\n  }\n  const login = useMutation({\n    mutationFn: api.login,\n    onSuccess: (result) => {\n      if (result.access_token && !result.mfa_required && !result.mfa_enrollment_required) void redirectToDashboard();\n    },\n  });
  const challenge = useMutation({
    mutationFn: ({ token, value }: { token: string; value: string }) => api.completeMfaChallenge(token, value),
    onSuccess: () => {
      // The API client persists the access token before this callback.
      // Leave the MFA screen immediately after the one-time challenge succeeds.
      void navigate({ to: "/app" });
    },
    onError: (error) => {
      const message = describeApiError(error);
      setChallengeNotice(message);
      if (/sign in again to request a new challenge/i.test(message)) {
        setChallengeExpired(true);
        setCode("");
        login.reset();
      }
    },
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = loginSchema.safeParse({ email: fd.get("email"), password: fd.get("password") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    setChallengeNotice("");
    setChallengeExpired(false);
    setCode("");
    challenge.reset();
    login.reset();
    login.mutate(parsed.data);
  };
  const onMfaSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const token = login.data?.challenge_token;
    if (typeof token === "string" && code.trim()) { setChallengeNotice(""); challenge.mutate({ token, value: code.trim() }); }
  };
  const signedIn = !!challenge.data?.access_token || (!!login.data?.access_token && !login.data.mfa_required && !login.data.mfa_enrollment_required);

  return (
    <AuthShell title="Log in" subtitle="Access your OneCore workspace."
      footer={<>New to OneCore? <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link></>}>
      {!configured && <ApiPendingNotice feature="Sign-in" />}
      {(login.isError || challenge.isError || challengeNotice) && (
        <div role="alert" className="mb-4 flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />{challengeNotice || describeApiError(login.error ?? challenge.error)}
        </div>
      )}
      {signedIn ? (
        <div role="status" className="rounded-lg border border-success/40 bg-success/10 p-4 text-sm">
          MFA verified. Opening your OneCore workspace…
          <a href="/app" className="mt-3 block font-semibold text-primary underline">Open your workspace →</a>
        </div>
      ) : challengeExpired ? (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          <p className="text-sm text-muted-foreground">Your previous MFA challenge is no longer valid. Enter your password again to receive a fresh challenge.</p>
          <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]} />
          <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]} />
          <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || login.isPending}>{login.isPending ? "Signing in…" : "Sign in and get a new code"}</Button>
        </form>
      ) : login.data?.mfa_required && typeof login.data.challenge_token === "string" ? (
        <form onSubmit={onMfaSubmit} className="space-y-4">
          <p className="text-sm text-muted-foreground">Enter the six-digit code from your authenticator app, or use a recovery code.</p>
          <Field id="mfa-code" label="Authenticator or recovery code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" />
          <Button type="submit" className="w-full" disabled={challenge.isPending || !code.trim()}>{challenge.isPending ? "Verifying…" : "Verify and continue"}</Button>
        </form>
      ) : login.data?.mfa_enrollment_required ? (
        <div role="status" className="rounded-lg border p-4 text-sm">
          Privileged accounts must enrol in multi-factor authentication before accessing OneCore.
          <a href="/mfa-setup" className="mt-3 block font-semibold text-primary underline">Set up MFA →</a>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]} />
          <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]} />
          <p className="text-right text-sm"><a href="/forgot-password" className="text-primary hover:underline">Forgot password?</a></p>
          <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || login.isPending}>{login.isPending ? "Signing in…" : "Log in"}</Button>
          <p className="text-center text-sm"><Link to="/support" className="text-muted-foreground hover:text-foreground">Trouble signing in? Contact support</Link></p>
        </form>
      )}
    </AuthShell>
  );
}
