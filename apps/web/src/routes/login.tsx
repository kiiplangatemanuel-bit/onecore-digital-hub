import { useEffect, useRef, useState, type FormEvent } from "react";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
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
  return <LoginForm />;
}

export function LoginForm({ adminMode = false }: { adminMode?: boolean }) {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [code, setCode] = useState("");
  const mfaSubmitInFlight = useRef(false);
  const login = useMutation({ mutationFn: api.login });
  const navigate = useNavigate();
  const challenge = useMutation({
    mutationFn: ({ token, value }: { token: string; value: string }) => api.completeMfaChallenge(token, value),
    onSuccess: () => {
      // Keep the one-time challenge locked after success; a second submit must
      // never replay it while the administrator profile query is running.
      // Do not route an administrator until its role has been checked below.
      if (!adminMode) void navigate({ to: "/app" });
    },
    onError: (error) => {
      mfaSubmitInFlight.current = false;
      const message = error instanceof Error ? error.message : describeApiError(error);
      if (message.toLowerCase().includes("challenge has already been used")) {
        // The server has consumed this challenge (for example, a duplicate
        // request reached it). Discard it and require a fresh password login.
        setCode("");
        login.reset();
        challenge.reset();
      }
    },
  });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = loginSchema.safeParse({ email: fd.get("email"), password: fd.get("password") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    login.mutate({ ...parsed.data, audience: adminMode ? "admin" : "workplace" });
  };
  const onMfaSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const token = login.data?.challenge_token;
    if (mfaSubmitInFlight.current || typeof token !== "string" || !code.trim()) return;
    mfaSubmitInFlight.current = true;
    challenge.mutate({ token, value: code.trim() });
  };
  const signedIn = !!challenge.data?.access_token || (!!login.data?.access_token && !login.data.mfa_required && !login.data.mfa_enrollment_required);
  const adminProfile = useQuery({ queryKey: ["admin-login-profile"], queryFn: api.me, enabled: adminMode && signedIn, retry: false });
  const canOpenSuperadmin = ["root_superadmin", "platform_admin", "cms_admin"].includes(adminProfile.data?.platform_role ?? "");
  useEffect(() => {
    if (adminMode && canOpenSuperadmin) void navigate({ to: "/superadmin" });
  }, [adminMode, canOpenSuperadmin, navigate]);

  return (
    <AuthShell title={adminMode ? "Administrator sign in" : "Log in"} subtitle={adminMode ? "Use your privileged OneCore account to continue to platform administration." : "Access your OneCore workspace."}
      footer={adminMode ? <>Customer account? <Link to="/login" className="font-medium text-primary hover:underline">Customer sign in</Link></> : <>New to OneCore? <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link></>}>
      {!configured && <ApiPendingNotice feature="Sign-in" />}
      {(login.isError || challenge.isError) && (
        <div role="alert" className="mb-4 flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />{describeApiError(login.error ?? challenge.error)}
        </div>
      )}
      {login.data?.mfa_required && typeof login.data.challenge_token === "string" && !challenge.data?.access_token ? (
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
      ) : signedIn ? (
        <div role="status" className="rounded-lg border border-success/40 bg-success/10 p-4 text-sm">
          Signed in successfully. Your secure session is ready.
          {adminMode ? adminProfile.isPending ? (
            <p className="mt-3 text-muted-foreground">Checking your platform role…</p>
          ) : adminProfile.isError ? (
            <p className="mt-3 text-destructive">{describeApiError(adminProfile.error)}</p>
          ) : canOpenSuperadmin ? (
            <a href="/superadmin" className="mt-3 block font-semibold text-primary underline">Continue to your authorized platform workspace →</a>
          ) : (
            <p className="mt-3 text-muted-foreground">Your account is authenticated, but this role does not have access to the Superadmin workspace. Contact the Root Superadmin if you need a different platform role.</p>
          ) : (
            <a href="/app" className="mt-3 block font-semibold text-primary underline">Open your workspace →</a>
          )}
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
