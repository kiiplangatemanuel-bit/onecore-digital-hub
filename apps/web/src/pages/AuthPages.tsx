import { useEffect, useState, type FormEvent } from "react";
import { Link } from "@tanstack/react-router";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  api,
  apiRequest,
  describeApiError,
  isApiConfigured,
  publicApiRequest,
  setAccessToken,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

function useAuthTitle(title: string, description: string, path: string) {
  useEffect(() => {
    document.title = pageHead({ title, description, path }).title;
  }, [title, description, path]);
}

function LoginForm({
  audience,
  title,
  subtitle,
  successRedirect,
  footer,
}: {
  audience: "customer" | "admin" | "developer";
  title: string;
  subtitle: string;
  successRedirect: string;
  footer: React.ReactNode;
}) {
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [busy, setBusy] = useState(false);

  async function submitCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const res = await api.login(email, password, audience);
      if (res.mfa_required && res.challenge_token) {
        setMfaChallengeToken(res.challenge_token);
        toast.info("Enter your authenticator MFA code to finish signing in.");
        return;
      }
      if (res.access_token) {
        setAccessToken(res.access_token);
        if (res.mfa_enrollment_required) {
          window.location.assign("/account/security");
          return;
        }
        window.location.assign(successRedirect);
      }
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  async function submitMfa(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!mfaChallengeToken) return;
    setBusy(true);
    try {
      const res = await publicApiRequest<{ access_token: string }>("/auth/mfa/challenge", {
        method: "POST",
        body: { challenge_token: mfaChallengeToken, code: mfaCode.trim() },
      });
      setAccessToken(res.access_token);
      window.location.assign(successRedirect);
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title={title} subtitle={subtitle} footer={footer}>
      {!configured && (
        <div className="mb-4">
          <ApiPendingNotice feature="Authentication" />
        </div>
      )}
      {mfaChallengeToken ? (
        <form onSubmit={submitMfa} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="mfa-code">Authentication code</Label>
            <Input
              id="mfa-code"
              inputMode="numeric"
              required
              placeholder="6-digit code or recovery code"
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Verifying…" : "Verify & sign in"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            className="w-full"
            onClick={() => {
              setMfaChallengeToken(null);
              setMfaCode("");
            }}
          >
            Use a different account
          </Button>
        </form>
      ) : (
        <form onSubmit={submitCredentials} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="login-email">Email address</Label>
            <Input
              id="login-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <Label htmlFor="login-password">Password</Label>
              <Link to="/forgot-password" className="text-xs text-primary hover:underline">
                Forgot password?
              </Link>
            </div>
            <Input
              id="login-password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function LoginPage() {
  useAuthTitle("Customer Sign In", "Sign in to your OneCore workspace.", "/login");
  return (
    <LoginForm
      audience="customer"
      title="Customer sign in"
      subtitle="Access your organization workspace, modules, billing and support."
      successRedirect="/app"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>New organization?</span>
          <Link to="/register" className="font-semibold text-primary hover:underline">
            Create an organization account
          </Link>
        </div>
      }
    />
  );
}

export function DeveloperLoginPage() {
  useAuthTitle(
    "Developer Sign In",
    "Sign in to manage OneCore developer credentials.",
    "/developers/login",
  );
  return (
    <LoginForm
      audience="developer"
      title="Developer sign in"
      subtitle="Sign in with your organization account to manage API keys and webhooks."
      successRedirect="/app/developer"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>Looking for API docs?</span>
          <Link to="/docs" className="font-semibold text-primary hover:underline">
            Read documentation
          </Link>
        </div>
      }
    />
  );
}

export function AdminLoginPage() {
  useAuthTitle(
    "Platform Administration Sign In",
    "Restricted OneCore platform administration sign in.",
    "/admin/login",
  );
  return (
    <LoginForm
      audience="admin"
      title="Administrator sign in"
      subtitle="Restricted OneCore platform administration. Privileged accounts require MFA."
      successRedirect="/admin"
      footer={
        <p className="text-xs text-muted-foreground">
          Customer accounts cannot sign in here. Use{" "}
          <Link to="/login" className="underline">
            customer sign in
          </Link>
          .
        </p>
      }
    />
  );
}

export function RegisterPage() {
  useAuthTitle("Create Organization", "Register your organization on OneCore.", "/register");
  const configured = isApiConfigured();
  const [orgName, setOrgName] = useState("");
  const [slug, setSlug] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await publicApiRequest("/auth/register-organization", {
        method: "POST",
        body: {
          organization_name: orgName.trim(),
          organization_slug: slug.trim().toLowerCase(),
          full_name: fullName.trim(),
          email: email.trim().toLowerCase(),
          password,
        },
      });
      setDone(true);
      toast.success("Registration submitted. Check your email to verify your account.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Register your organization"
      subtitle="Create a verified OneCore workspace for your team."
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>Already have an account?</span>
          <Link to="/login" className="font-semibold text-primary hover:underline">
            Sign in
          </Link>
        </div>
      }
    >
      {!configured && (
        <div className="mb-4">
          <ApiPendingNotice feature="Organization registration" />
        </div>
      )}
      {done ? (
        <div className="space-y-3 rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4 text-sm">
          <p className="font-semibold">Check your email</p>
          <p className="text-muted-foreground">
            We sent a verification link to complete organization setup.
          </p>
          <Button asChild variant="outline" className="w-full">
            <Link to="/login">Go to sign in</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-3.5">
          <div className="space-y-1.5">
            <Label htmlFor="reg-org">Organization name</Label>
            <Input
              id="reg-org"
              required
              minLength={2}
              value={orgName}
              onChange={(e) => {
                const value = e.target.value;
                setOrgName(value);
                if (!slug) {
                  setSlug(
                    value
                      .toLowerCase()
                      .replace(/[^a-z0-9]+/g, "-")
                      .replace(/^-|-$/g, ""),
                  );
                }
              }}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reg-slug">Workspace slug</Label>
            <Input
              id="reg-slug"
              required
              pattern="[a-z0-9]+(-[a-z0-9]+)*"
              value={slug}
              onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "-"))}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reg-name">Your full name</Label>
            <Input
              id="reg-name"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reg-email">Work email</Label>
            <Input
              id="reg-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reg-password">Password</Label>
            <Input
              id="reg-password"
              type="password"
              required
              minLength={10}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Creating workspace…" : "Create organization"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  useAuthTitle("Reset Password", "Request a OneCore password reset link.", "/forgot-password");
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await publicApiRequest("/auth/password-reset/request", {
        method: "POST",
        body: { email: email.trim().toLowerCase() },
      });
      setSent(true);
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Forgot password"
      subtitle="Enter your email address and we'll send password recovery instructions."
      footer={
        <Link to="/login" className="font-semibold text-primary hover:underline">
          ← Return to sign in
        </Link>
      }
    >
      {!configured && (
        <div className="mb-4">
          <ApiPendingNotice feature="Password recovery" />
        </div>
      )}
      {sent ? (
        <p className="rounded-lg border p-4 text-sm text-muted-foreground">
          If an account exists for that email, reset instructions have been sent.
        </p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="reset-email">Email address</Label>
            <Input
              id="reset-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Sending…" : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  useAuthTitle("Confirm Password Reset", "Set a new OneCore account password.", "/reset-password");
  const configured = isApiConfigured();
  const [token, setToken] = useState(() =>
    typeof window !== "undefined"
      ? (new URLSearchParams(window.location.search).get("token") ?? "")
      : "",
  );
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await apiRequest("/auth/password-reset/confirm", {
        method: "POST",
        skipAuth: true,
        body: { token: token.trim(), new_password: password },
      });
      toast.success("Password updated. You can now sign in.");
      window.location.assign("/login");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Set a new password"
      subtitle="Enter your reset token and choose a strong new password."
      footer={
        <Link to="/login" className="font-semibold text-primary hover:underline">
          ← Return to sign in
        </Link>
      }
    >
      {!configured && (
        <div className="mb-4">
          <ApiPendingNotice feature="Password reset" />
        </div>
      )}
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="reset-token">Reset token</Label>
          <Input
            id="reset-token"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="reset-new-password">New password</Label>
          <Input
            id="reset-new-password"
            type="password"
            required
            minLength={10}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" className="w-full" disabled={!configured || busy}>
          {busy ? "Updating…" : "Update password"}
        </Button>
      </form>
    </AuthShell>
  );
}
