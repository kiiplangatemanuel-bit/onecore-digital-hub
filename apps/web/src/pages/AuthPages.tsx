import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field } from "@/components/site/Field";
import { Button } from "@/components/ui/button";
import { api, describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";
import { pageHead } from "@/lib/site";

export function LoginPage({ audience = "customer" }: { audience?: "customer" | "admin" }) {
  const navigate = useNavigate();
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    pageHead(
      audience === "admin" ? "Administrator Sign In" : "Customer Sign In",
      "Sign in to your OneCore workspace.",
      audience === "admin" ? "/admin/login" : "/login",
    );
  }, [audience]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const result = await api.login(email, password, audience);
      if (result.mfa_required || result.mfa_enrollment_required) {
        setNotice(
          result.mfa_enrollment_required
            ? "MFA enrollment is required for this account before workspace access is granted."
            : "Multi-factor verification is required for this account.",
        );
        return;
      }
      await navigate({ to: audience === "admin" ? "/admin" : "/app" });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={audience === "admin" ? "Platform Administration" : "Sign in to OneCore"}
      subtitle={
        audience === "admin"
          ? "Restricted sign-in for authorized OneCore platform administrators."
          : "Access your organization's authorized modules, billing and workflows."
      }
      footer={
        audience === "admin" ? (
          <span>
            Customer user?{" "}
            <Link to="/login" className="font-medium text-primary underline">
              Go to customer login
            </Link>
          </span>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              New organization?{" "}
              <Link to="/register" className="font-medium text-primary underline">
                Create an account
              </Link>
            </span>
            <Link to="/forgot-password" className="text-primary underline">
              Forgot password?
            </Link>
          </div>
        )
      }
    >
      {!configured ? (
        <ApiPendingNotice
          feature={audience === "admin" ? "Platform administrator sign in" : "Customer sign in"}
        />
      ) : (
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <Field
            id="login-email"
            label="Work email"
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
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="text-sm text-amber-700 dark:text-amber-400">
              {notice}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function RegisterPage() {
  const configured = isApiConfigured();
  const [orgName, setOrgName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    pageHead(
      "Register Organization",
      "Create your OneCore organization workspace and administrator account.",
      "/register",
    );
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await publicApiRequest("/auth/register-organization", {
        method: "POST",
        body: {
          organization_name: orgName.trim(),
          full_name: fullName.trim(),
          email: email.trim().toLowerCase(),
          password,
        },
      });
      setNotice("Registration submitted. Check your inbox to verify your email address.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create your OneCore workspace"
      subtitle="Register an organization with verified email onboarding and role-based module access."
      footer={
        <span>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary underline">
            Sign in
          </Link>
        </span>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature="Organization registration" />
      ) : (
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <Field
            id="reg-org"
            label="Organization name"
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            required
          />
          <Field
            id="reg-name"
            label="Administrator full name"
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
            minLength={10}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
              {notice}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Creating organization…" : "Get Started"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead("Forgot Password", "Request a OneCore password reset link.", "/forgot-password");
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await publicApiRequest("/auth/password-reset/request", {
        method: "POST",
        body: { email: email.trim().toLowerCase() },
      });
      setNotice("If an account exists for that email, reset instructions have been queued.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter your account email address to request a single-use recovery link."
      footer={
        <Link to="/login" className="font-medium text-primary underline">
          Return to sign in
        </Link>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature="Password recovery" />
      ) : (
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <Field
            id="forgot-email"
            label="Work email"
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
          {notice && (
            <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
              {notice}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Sending…" : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const configured = isApiConfigured();
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead(
      "Confirm Password Reset",
      "Set a new password for your OneCore account.",
      "/reset-password",
    );
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await publicApiRequest("/auth/password-reset/confirm", {
        method: "POST",
        body: { token: token.trim(), new_password: password },
      });
      setNotice("Your password has been updated. You can now sign in.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Choose a new password"
      subtitle="Provide the recovery token from your email and your new password."
      footer={
        <Link to="/login" className="font-medium text-primary underline">
          Sign in with new password
        </Link>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature="Password reset confirmation" />
      ) : (
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <Field
            id="reset-token"
            label="Recovery token"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            required
          />
          <Field
            id="reset-password"
            label="New password"
            type="password"
            minLength={10}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
              {notice}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Updating…" : "Update password"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
