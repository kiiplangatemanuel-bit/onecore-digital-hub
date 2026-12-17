import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { ApiPendingNotice } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";
import { pageHead } from "@/lib/site";

function slugifyOrg(name: string): string {
  return name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 120);
}

type RegistrationOptionsResponse = {
  plans?: Array<{
    code: string;
    name: string;
    monthly_amount?: string;
    annual_amount?: string;
    currency?: string;
    module_keys?: string[];
    solution_categories?: string[];
  }>;
  solutions?: Array<{
    key: string;
    name: string;
    available?: boolean;
  }>;
};

export function LoginPage({ audience = "customer" }: { audience?: "customer" | "admin" }) {
  const isAdmin = audience === "admin";
  pageHead(
    isAdmin ? "Administrator Sign In — OneCore" : "Customer Login — OneCore",
    "Secure OneCore sign in.",
    isAdmin ? "/admin/login" : "/login",
  );
  const navigate = useNavigate();
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      if (challengeToken) {
        await api.mfaChallenge(challengeToken, mfaCode);
        await navigate({ to: isAdmin ? "/admin" : "/app" });
        return;
      }
      const res = await api.login(email, password, isAdmin ? "admin" : "customer");
      if (res.mfa_required && res.challenge_token) {
        setChallengeToken(res.challenge_token);
        setMfaCode("");
        setNotice("Enter the 6-digit authenticator code or a recovery code to finish signing in.");
        return;
      }
      if (res.mfa_enrollment_required) {
        setNotice(
          "Multi-factor authentication enrollment is required before accessing this workspace.",
        );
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
      title={isAdmin ? "Administrator Sign In" : "Sign in to OneCore"}
      subtitle={
        isAdmin
          ? "Restricted platform governance sign-in with mandatory MFA."
          : "Access your organization workspace, branches and enabled modules."
      }
      footer={
        isAdmin ? (
          <span>Protected by platform RBAC and mandatory multi-factor authentication.</span>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              New organization?{" "}
              <Link to="/register" className="font-semibold text-primary hover:underline">
                Create an account
              </Link>
            </span>
            <Link to="/forgot-password" className="text-primary hover:underline">
              Forgot password?
            </Link>
          </div>
        )
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Authentication" />}
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {!challengeToken ? (
            <>
              <Field
                id="email"
                label="Work email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <Field
                id="password"
                label="Password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </>
          ) : (
            <div className="space-y-3">
              <Field
                id="mfa-code"
                label="Authenticator or recovery code"
                autoComplete="one-time-code"
                placeholder="123456 or ABCD-EFGH-..."
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                required
              />
              <button
                type="button"
                onClick={() => {
                  setChallengeToken(null);
                  setMfaCode("");
                  setNotice(null);
                  setError(null);
                }}
                className="text-xs text-muted-foreground underline hover:text-foreground"
              >
                Use a different account
              </button>
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="text-sm text-primary">
              {notice}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Verifying…" : challengeToken ? "Verify & sign in" : "Sign in"}
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}

export function RegisterPage() {
  pageHead("Create Organization — OneCore", "Register a new OneCore organization.", "/register");
  const configured = isApiConfigured();
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [regNumber, setRegNumber] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [planCode, setPlanCode] = useState("starter");
  const [billingInterval, setBillingInterval] = useState<"monthly" | "annual">("monthly");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const optionsQuery = useQuery({
    queryKey: ["public-registration-options"],
    queryFn: () => publicApiRequest<RegistrationOptionsResponse>("/catalog/registration-options"),
    enabled: configured,
    retry: false,
  });

  const plans = optionsQuery.data?.plans ?? [];
  const selectedPlan = plans.find((plan) => plan.code === planCode) ?? plans[0];

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    setBusy(true);
    try {
      const resolvedSlug = (orgSlug || slugifyOrg(orgName)).trim().toLowerCase();
      const response = await publicApiRequest<{ message?: string }>("/auth/register-organization", {
        method: "POST",
        body: {
          full_name: fullName.trim(),
          organization_name: orgName.trim(),
          organization_slug: resolvedSlug,
          company_registration_number: regNumber.trim(),
          phone: phone.trim(),
          email: email.trim().toLowerCase(),
          password,
          billing_interval: billingInterval,
          plan_code: selectedPlan?.code ?? planCode,
          solution_categories: selectedPlan?.solution_categories ?? [],
          module_keys: selectedPlan?.module_keys ?? [],
        },
      });
      setSuccess(
        response?.message ||
          "Registration submitted. Check your inbox to verify your email address and complete activation.",
      );
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Register your organization"
      subtitle="Start with one unified workspace for finance, operations, HR and governance."
      footer={
        <span>
          Already have an account?{" "}
          <Link to="/login" className="font-semibold text-primary hover:underline">
            Sign in
          </Link>
        </span>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Organization registration" />}
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <Field
            id="full-name"
            label="Your full name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            required
          />
          <Field
            id="org-name"
            label="Organization name"
            value={orgName}
            onChange={(e) => {
              const next = e.target.value;
              setOrgName(next);
              if (!slugEdited) setOrgSlug(slugifyOrg(next));
            }}
            required
          />
          <Field
            id="org-slug"
            label="Organization URL identifier"
            placeholder="e.g. greenhill-academy"
            value={orgSlug}
            onChange={(e) => {
              setSlugEdited(true);
              setOrgSlug(e.target.value.toLowerCase());
            }}
            pattern="^[a-z0-9][a-z0-9-]{1,118}[a-z0-9]$"
            required
          />
          <Field
            id="company-reg-number"
            label="Company / institution registration number"
            value={regNumber}
            onChange={(e) => setRegNumber(e.target.value)}
            required
          />
          <Field
            id="reg-phone"
            label="M-Pesa / work phone number"
            type="tel"
            placeholder="+254712345678"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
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
            label="Password (minimum 12 characters)"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={12}
          />
          {plans.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="reg-plan">Commercial package</Label>
                <select
                  id="reg-plan"
                  value={selectedPlan?.code ?? planCode}
                  onChange={(e) => setPlanCode(e.target.value)}
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  {plans.map((plan) => (
                    <option key={plan.code} value={plan.code}>
                      {plan.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="reg-interval">Billing interval</Label>
                <select
                  id="reg-interval"
                  value={billingInterval}
                  onChange={(e) => setBillingInterval(e.target.value as "monthly" | "annual")}
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="monthly">Monthly</option>
                  <option value="annual">Annual</option>
                </select>
              </div>
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {success && (
            <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
              {success}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Creating account…" : "Create organization"}
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  pageHead(
    "Reset Password — OneCore",
    "Request a OneCore password reset link.",
    "/forgot-password",
  );
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      const response = await publicApiRequest<{ message?: string }>(
        "/auth/password-reset/request",
        {
          method: "POST",
          body: { email: email.trim().toLowerCase() },
        },
      );
      setMessage(
        response?.message ||
          "If an active OneCore account matches that email, a password reset link will be sent.",
      );
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Forgot your password?"
      subtitle="Enter your work email and we will send password recovery instructions."
      footer={
        <Link to="/login" className="font-semibold text-primary hover:underline">
          ← Back to sign in
        </Link>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password recovery" />}
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <Field
            id="reset-email"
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
          {message && (
            <p role="status" className="text-sm text-primary">
              {message}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Sending…" : "Send reset instructions"}
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  pageHead(
    "Set New Password — OneCore",
    "Complete OneCore password reset with your recovery token.",
    "/reset-password",
  );
  const configured = isApiConfigured();
  const initialToken =
    typeof window !== "undefined"
      ? (new URLSearchParams(window.location.search).get("token") ?? "")
      : "";
  const [token, setToken] = useState(initialToken);
  const [newPassword, setNewPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    setError(null);
    try {
      const response = await publicApiRequest<{ message?: string }>(
        "/auth/password-reset/confirm",
        {
          method: "POST",
          body: { token: token.trim(), new_password: newPassword },
        },
      );
      setMessage(response?.message || "Password updated. Sign in again with your new password.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Set a new password"
      subtitle="Enter your recovery token and choose a new password of at least 12 characters."
      footer={
        <Link to="/login" className="font-semibold text-primary hover:underline">
          ← Back to sign in
        </Link>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password reset confirmation" />}
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <Field
            id="reset-token"
            label="Recovery token"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            required
            minLength={32}
          />
          <Field
            id="new-password"
            label="New password (minimum 12 characters)"
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
            minLength={12}
          />
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {message && (
            <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
              {message}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Updating…" : "Update password"}
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}
