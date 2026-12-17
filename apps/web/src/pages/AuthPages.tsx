import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import {
  api,
  apiRequest,
  describeApiError,
  isApiConfigured,
  publicApiRequest,
  setAuthToken,
  useAuthSession,
} from "@/lib/api";

export function LoginPage({
  audience = "customer",
}: {
  audience?: "customer" | "admin";
}) {
  const navigate = useNavigate();
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const isAdmin = audience === "admin";
  const title = isAdmin ? "Administrator sign in" : "Customer sign in";
  const subtitle = isAdmin
    ? "Restricted OneCore platform administration access with mandatory MFA."
    : "Sign in to your organization workspace.";

  useEffect(() => {
    document.title = `${title} — OneCore`;
  }, [title]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (challengeToken) {
        await api.verifyMfaChallenge(challengeToken, mfaCode);
        await navigate({ to: isAdmin ? "/admin" : "/app" });
        return;
      }
      const res = await api.login(email, password, audience);
      if (res.mfa_required && res.challenge_token) {
        setChallengeToken(res.challenge_token);
        return;
      }
      if (res.mfa_enrollment_required && res.access_token) {
        setAuthToken(res.access_token);
        await navigate({ to: "/account/security" });
        return;
      }
      await navigate({ to: isAdmin ? "/admin" : "/app" });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={title}
      subtitle={subtitle}
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link to="/forgot-password" className="underline hover:text-foreground">
            Forgot password?
          </Link>
          {!isAdmin && (
            <Link to="/register" className="font-medium text-primary underline">
              Create organization
            </Link>
          )}
        </div>
      }
    >
      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        {!configured && <ApiPendingNotice feature={title} />}
        {!challengeToken ? (
          <>
            <Field
              id="login-email"
              label="Email address"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <Field
              id="login-password"
              label="Password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </>
        ) : (
          <Field
            id="login-mfa"
            label="Authenticator or recovery code"
            value={mfaCode}
            onChange={(e) => setMfaCode(e.target.value)}
            required
          />
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={!configured || busy}>
          {busy ? "Signing in…" : challengeToken ? "Verify MFA code" : "Sign in"}
        </Button>
      </form>
    </AuthShell>
  );
}

export function RegisterPage() {
  const configured = isApiConfigured();
  const [organizationName, setOrganizationName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    document.title = "Register Organization — OneCore";
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    setBusy(true);
    try {
      await publicApiRequest("/auth/register-organization", {
        method: "POST",
        body: {
          organization_name: organizationName,
          full_name: fullName,
          email,
          password,
        },
      });
      setStatus("Registration submitted. Check your email to verify your organization account.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create your workspace"
      subtitle="Register an organization on OneCore and invite your team."
      footer={
        <span>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary underline">
            Sign in
          </Link>
        </span>
      }
    >
      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        {!configured && <ApiPendingNotice feature="Organization registration" />}
        <Field
          id="reg-org"
          label="Organization name"
          value={organizationName}
          onChange={(e) => setOrganizationName(e.target.value)}
          required
        />
        <Field
          id="reg-name"
          label="Your full name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          required
        />
        <Field
          id="reg-email"
          label="Work email"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <Field
          id="reg-password"
          label="Password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        {status && (
          <p role="status" className="text-sm text-emerald-600">
            {status}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={!configured || busy}>
          {busy ? "Creating workspace…" : "Create workspace"}
        </Button>
      </form>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await publicApiRequest("/auth/forgot-password", { method: "POST", body: { email } });
      setStatus("If an account exists for that email, reset instructions have been sent.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Forgot password"
      subtitle="Request a password reset link for your OneCore account."
      footer={
        <Link to="/login" className="underline hover:text-foreground">
          Back to sign in
        </Link>
      }
    >
      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password recovery" />}
        <Field
          id="forgot-email"
          label="Email address"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        {status && (
          <p role="status" className="text-sm text-emerald-600">
            {status}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={!configured || busy}>
          {busy ? "Sending…" : "Send reset instructions"}
        </Button>
      </form>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const configured = isApiConfigured();
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await publicApiRequest("/auth/reset-password", {
        method: "POST",
        body: { token, new_password: password },
      });
      setStatus("Password updated. You can now sign in.");
    } catch (err) {
      setError(describeApiError(err));
    }
  }

  return (
    <AuthShell
      title="Reset password"
      subtitle="Choose a new password using your reset token."
      footer={
        <Link to="/login" className="underline hover:text-foreground">
          Return to sign in
        </Link>
      }
    >
      <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password reset" />}
        <Field
          id="reset-token"
          label="Reset token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          required
        />
        <Field
          id="reset-password"
          label="New password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        {status && (
          <p role="status" className="text-sm text-emerald-600">
            {status}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={!configured}>
          Update password
        </Button>
      </form>
    </AuthShell>
  );
}

export function AccountSecurityPage() {
  const { token } = useAuthSession();
  const mfa = useQuery({
    queryKey: ["mfa-status"],
    queryFn: () =>
      apiRequest<{ enabled: boolean; recovery_codes_remaining: number }>("/auth/mfa/status"),
    enabled: !!token && isApiConfigured(),
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Account Security"
        title="MFA & active sessions"
        intro="Manage multi-factor authentication and review active signed-in devices."
      />
      <Section>
        {!isApiConfigured() || !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in with a connected OneCore API to manage MFA and active sessions."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : mfa.isPending ? (
          <p className="text-sm text-muted-foreground">Loading security settings…</p>
        ) : mfa.isError ? (
          <EmptyNotice title="Security status unavailable" body={describeApiError(mfa.error)} />
        ) : (
          <div className="rounded-xl border bg-card p-6 shadow-elevated">
            <p className="text-sm font-medium">
              MFA status: {mfa.data?.enabled ? "Enabled" : "Not enrolled"}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Recovery codes remaining: {mfa.data?.recovery_codes_remaining ?? 0}
            </p>
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
