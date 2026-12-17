import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import {
  api,
  apiRequest,
  describeApiError,
  isApiConfigured,
  publicApiRequest,
  setAccessToken,
} from "@/lib/api";

function LoginForm({
  audience,
  title,
  subtitle,
  redirectTo,
  footer,
}: {
  audience: "customer" | "admin" | "developer";
  title: string;
  subtitle: string;
  redirectTo: string;
  footer: React.ReactNode;
}) {
  const navigate = useNavigate();
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await api.login(email, password, audience);
      if (res.mfa_required && res.challenge_token) {
        setChallengeToken(res.challenge_token);
        return;
      }
      if (res.mfa_enrollment_required && res.access_token) {
        setAccessToken(res.access_token);
        await navigate({ to: "/account/security" });
        return;
      }
      await navigate({ to: redirectTo });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleMfa(e: FormEvent) {
    e.preventDefault();
    if (!challengeToken) return;
    setBusy(true);
    setError("");
    try {
      await api.completeMfaChallenge(challengeToken, mfaCode);
      await navigate({ to: redirectTo });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title={title} subtitle={subtitle} footer={footer}>
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Sign in" />}
        {!challengeToken ? (
          <form onSubmit={handleLogin} className="space-y-4">
            <Field
              id="login-email"
              label="Email address"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <Field
              id="login-password"
              label="Password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        ) : (
          <form onSubmit={handleMfa} className="space-y-4">
            <Field
              id="mfa-code"
              label="6-digit authenticator or recovery code"
              required
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? "Verifying…" : "Verify & continue"}
            </Button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}

export function CustomerLoginPage() {
  return (
    <LoginForm
      audience="customer"
      title="Customer sign in"
      subtitle="Access your organization workspace, enabled modules and support tickets."
      redirectTo="/app"
      footer={
        <div className="flex flex-wrap justify-between gap-2">
          <Link to="/forgot-password" className="hover:text-foreground">
            Forgot password?
          </Link>
          <Link to="/register" className="font-medium text-primary hover:underline">
            Create organization account
          </Link>
        </div>
      }
    />
  );
}

export function AdminLoginPage() {
  return (
    <LoginForm
      audience="admin"
      title="Platform administration"
      subtitle="Restricted sign in for authorized OneCore platform administrators."
      redirectTo="/admin"
      footer={
        <Link to="/forgot-password" className="hover:text-foreground">
          Reset administrator credentials
        </Link>
      }
    />
  );
}

export function DeveloperLoginPage() {
  return (
    <LoginForm
      audience="developer"
      title="Developer sign in"
      subtitle="Manage scoped API credentials, webhook endpoints and delivery logs."
      redirectTo="/app/developer"
      footer={
        <Link to="/developers" className="hover:text-foreground">
          ← Developer resources
        </Link>
      }
    />
  );
}

export function RegisterPage() {
  const configured = isApiConfigured();
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await publicApiRequest("/auth/register-organization", {
        method: "POST",
        body: {
          full_name: fullName,
          organization_name: orgName,
          email,
          phone,
          password,
        },
      });
      setDone(true);
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Register your organization"
      subtitle="Create a verified OneCore organization account."
      footer={
        <span>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </span>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Organization registration" />}
        {done ? (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm">
            Registration submitted. Check your inbox to verify your email address and activate your
            organization workspace.
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <Field
              id="reg-name"
              label="Full name"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
            <Field
              id="reg-org"
              label="Organization name"
              required
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
            />
            <Field
              id="reg-email"
              label="Work email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <Field
              id="reg-phone"
              label="Phone number"
              placeholder="+2547..."
              required
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
            <Field
              id="reg-password"
              label="Password (min 12 characters)"
              type="password"
              minLength={12}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Creating account…" : "Create organization"}
            </Button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await publicApiRequest("/auth/password-reset/request", {
        method: "POST",
        body: { email },
      });
      setSent(true);
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Reset password"
      subtitle="Enter your account email to receive password recovery instructions."
      footer={
        <Link to="/login" className="hover:text-foreground">
          ← Back to sign in
        </Link>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password recovery" />}
        {sent ? (
          <p className="text-sm text-emerald-600">
            If an account exists for that email, recovery instructions have been queued.
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <Field
              id="forgot-email"
              label="Account email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Sending…" : "Send recovery link"}
            </Button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const configured = isApiConfigured();
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiRequest("/auth/password-reset/confirm", {
        method: "POST",
        authenticated: false,
        body: { token, new_password: password },
      });
      setDone(true);
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Set a new password"
      subtitle="Provide your recovery token and choose a new strong password."
      footer={
        <Link to="/login" className="hover:text-foreground">
          ← Sign in
        </Link>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password reset" />}
        {done ? (
          <p className="text-sm text-emerald-600">
            Password updated. You may now sign in with your new credentials.
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <Field
              id="reset-token"
              label="Recovery token"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
            <Field
              id="reset-password"
              label="New password"
              type="password"
              minLength={12}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Updating…" : "Update password"}
            </Button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}
