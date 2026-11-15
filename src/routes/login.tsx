import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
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
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [code, setCode] = useState("");\n  const [roleRejected, setRoleRejected] = useState(false);
  const login = useMutation({ mutationFn: api.login });
  const challenge = useMutation({ mutationFn: ({ token, value }: { token: string; value: string }) => api.completeMfaChallenge(token, value) });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = loginSchema.safeParse({ email: fd.get("email"), password: fd.get("password") });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    login.mutate(parsed.data);
  };
  const onMfaSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const token = login.data?.challenge_token;
    if (typeof token === "string" && code.trim()) challenge.mutate({ token, value: code.trim() });
  };
  const signedIn = !!challenge.data?.access_token || (!!login.data?.access_token && !login.data.mfa_required && !login.data.mfa_enrollment_required);\n  const profile = useQuery({ queryKey: ["post-login-role", adminMode], queryFn: api.me, enabled: signedIn, retry: false });\n  const privileged = ["root_superadmin","platform_admin","cms_admin","support_admin"].includes(profile.data?.platform_role?.toLowerCase() ?? "");\n  useEffect(() => {\n    if (!profile.isSuccess) return;\n    if ((!adminMode && privileged) || (adminMode && !privileged)) { api.logout(); setRoleRejected(true); }\n  }, [profile.isSuccess, privileged, adminMode]);

  return (
    <AuthShell title="Log in" subtitle="Access your OneCore workspace."
      footer={<>New to OneCore? <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link></>}>
      {!configured && <ApiPendingNotice feature="Sign-in" />}
      {(login.isError || challenge.isError) && (
        <div role="alert" className="mb-4 flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />{describeApiError(login.error ?? challenge.error)}
        </div>
      )}
      {roleRejected ? <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">{adminMode ? "This account is not authorized for administrator sign-in." : "Platform administrator accounts cannot use workplace sign-in. Use the dedicated administrator sign-in page."} <a href={adminMode ? "/login" : "/admin/login"} className="mt-3 block font-semibold underline">{adminMode ? "Go to workplace sign in" : "Go to administrator sign in"}</a></div> : login.data?.mfa_required && typeof login.data.challenge_token === "string" ? (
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
          <a href="/app" className="mt-3 block font-semibold text-primary underline">Open your workspace →</a>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]} />
          <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]} />
          <p className="text-right text-sm"><a href="/forgot-password" className="text-primary hover:underline">Forgot password?</a></p>
          <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || login.isPending}>{login.isPending ? "Signing in…" : "Log in"}</Button>
          <p className="text-center text-sm"><Link to="/support" className="text-muted-foreground hover:text-foreground">Trouble signing in? Contact support</Link></p>\n          {!adminMode && <p className="text-center text-sm"><a href="/admin/login" className="text-muted-foreground underline hover:text-foreground">Administrator sign in</a></p>}
        </form>
      )}
    </AuthShell>
  );
}
