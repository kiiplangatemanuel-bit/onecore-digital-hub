import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { ApiPendingNotice } from "@/components/site/blocks";
import { api, describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";
import { pageHead } from "@/lib/site";

function slugifyOrgName(value: string): string {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
}

export function LoginPage({ isAdmin = false }: { isAdmin?: boolean }) {
  const navigate = useNavigate();
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead(
      isAdmin ? "Administrator Sign In" : "Customer Sign In",
      "Sign in to your OneCore account.",
      isAdmin ? "/admin/login" : "/login",
    );
  }, [isAdmin]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (challengeToken) {
        await api.verifyMfaChallenge(challengeToken, otp.trim());
        await navigate({ to: isAdmin ? "/admin" : "/app" });
        return;
      }
      const res = await api.login(email.trim(), password, {
        audience: isAdmin ? "admin" : "customer",
      });
      if (res.mfa_required && res.challenge_token) {
        setChallengeToken(res.challenge_token);
        setOtp("");
        return;
      }
      if (res.mfa_enrollment_required) {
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
      title={isAdmin ? "Platform administration" : "Sign in"}
      subtitle={
        isAdmin
          ? "Sign in with your privileged OneCore administrator credentials."
          : "Access your organization workspace, branches and assigned modules."
      }
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          {!isAdmin && (
            <Link to="/register" className="font-medium text-primary hover:underline">
              Create an organization
            </Link>
          )}
          <Link to="/forgot-password" className="hover:text-foreground hover:underline">
            Forgot password?
          </Link>
        </div>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature={isAdmin ? "Administrator sign in" : "Customer sign in"} />
      ) : (
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {!challengeToken ? (
            <>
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
            </>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Enter your 6-digit authenticator code or a single-use recovery code for{" "}
                <span className="font-medium text-foreground">{email}</span>.
              </p>
              <Field
                id="login-otp"
                label="Authenticator or recovery code"
                autoComplete="one-time-code"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                required
                placeholder="123456 or XXXX-XXXX-XXXX-XXXX"
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="px-0"
                onClick={() => {
                  setChallengeToken(null);
                  setOtp("");
                  setError(null);
                }}
              >
                Use a different account
              </Button>
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Signing in…" : challengeToken ? "Verify & sign in" : "Sign in"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

type RegistrationResponse = {
  status: string;
  message: string;
  payment_url?: string;
  amount?: string;
  currency?: string;
  billing_interval?: string;
  organization?: { name: string; slug: string };
};

export function RegisterPage() {
  const configured = isApiConfigured();
  const [organizationName, setOrganizationName] = useState("");
  const [organizationSlug, setOrganizationSlug] = useState("");
  const [slugEdited, setSlugEdited] = useState(false);
  const [regNumber, setRegNumber] = useState("");
  const [industry, setIndustry] = useState("general");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [billingInterval, setBillingInterval] = useState<"monthly" | "annual">("monthly");
  const [planCode, setPlanCode] = useState("starter");
  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RegistrationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead("Create Organization", "Register a new organization on OneCore.", "/register");
  }, []);

  const optionsQuery = useQuery({
    queryKey: ["registration-options", selectedCategories],
    queryFn: () => api.registrationOptions(selectedCategories),
    enabled: configured,
    retry: false,
  });

  const availablePlans = useMemo(() => {
    const primary = optionsQuery.data?.plans ?? [];
    if (primary.length > 0) return primary;
    return optionsQuery.data?.legacy_plans ?? [];
  }, [optionsQuery.data]);

  const activePlan = useMemo(
    () => availablePlans.find((item) => item.code === planCode) ?? availablePlans[0],
    [availablePlans, planCode],
  );

  function handleOrgNameChange(value: string) {
    setOrganizationName(value);
    if (!slugEdited) {
      setOrganizationSlug(slugifyOrgName(value));
    }
  }

  function toggleCategory(key: string) {
    setSelectedCategories((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key],
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const chosenPlanCode = activePlan?.code ?? planCode;
      const response = await publicApiRequest<RegistrationResponse>("/auth/register-organization", {
        method: "POST",
        body: {
          organization_name: organizationName.trim(),
          organization_slug: organizationSlug.trim().toLowerCase(),
          company_registration_number: regNumber.trim(),
          full_name: fullName.trim(),
          email: email.trim(),
          password,
          phone: phone.trim(),
          industry: industry.trim() || "general",
          country: "KE",
          currency: "KES",
          timezone: "Africa/Nairobi",
          plan_code: chosenPlanCode,
          solution_categories:
            selectedCategories.length > 0
              ? selectedCategories
              : (activePlan?.solution_categories ?? []),
          billing_interval: billingInterval,
        },
      });
      setResult(response);
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create organization"
      subtitle="Provision your verified OneCore organization workspace."
      footer={
        <p>
          Already registered?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </p>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature="Organization registration" />
      ) : (
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <Field
            id="register-org-name"
            label="Organization legal name"
            value={organizationName}
            onChange={(e) => handleOrgNameChange(e.target.value)}
            required
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="register-org-slug"
              label="Organization slug"
              value={organizationSlug}
              onChange={(e) => {
                setSlugEdited(true);
                setOrganizationSlug(e.target.value.toLowerCase());
              }}
              pattern="^[a-z0-9][a-z0-9-]{1,118}[a-z0-9]$"
              placeholder="acme-holdings"
              required
            />
            <Field
              id="register-reg-number"
              label="Company registration number"
              value={regNumber}
              onChange={(e) => setRegNumber(e.target.value)}
              placeholder="PVT-XXXXXXX"
              required
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="register-full-name"
              label="Administrator full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
            />
            <Field
              id="register-phone"
              label="M-Pesa / work phone"
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+2547XXXXXXXX"
              minLength={9}
              required
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="register-email"
              label="Work email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <Field
              id="register-industry"
              label="Industry"
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              required
            />
          </div>
          <Field
            id="register-password"
            label="Password (minimum 12 characters)"
            type="password"
            minLength={12}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />

          <div className="space-y-2 rounded-lg border bg-muted/30 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="register-plan" className="text-sm font-medium">
                Commercial package
              </label>
              <div className="inline-flex rounded-md border bg-background p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setBillingInterval("monthly")}
                  className={`rounded px-2.5 py-1 font-medium ${billingInterval === "monthly" ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}
                >
                  Monthly
                </button>
                <button
                  type="button"
                  onClick={() => setBillingInterval("annual")}
                  className={`rounded px-2.5 py-1 font-medium ${billingInterval === "annual" ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}
                >
                  Annual
                </button>
              </div>
            </div>

            {optionsQuery.isPending ? (
              <p className="text-xs text-muted-foreground">Loading live packages…</p>
            ) : optionsQuery.isError ? (
              <p className="text-xs text-destructive">{describeApiError(optionsQuery.error)}</p>
            ) : availablePlans.length > 0 ? (
              <select
                id="register-plan"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                value={activePlan?.code ?? planCode}
                onChange={(e) => setPlanCode(e.target.value)}
              >
                {availablePlans.map((plan) => {
                  const price =
                    billingInterval === "annual" ? plan.annual_amount : plan.monthly_amount;
                  return (
                    <option key={plan.code} value={plan.code}>
                      {plan.name} {price ? `— KES ${price}/${billingInterval}` : ""}
                    </option>
                  );
                })}
              </select>
            ) : (
              <p className="text-xs text-muted-foreground">
                No commercial packages are published yet. Contact OneCore support to complete
                onboarding.
              </p>
            )}

            {(optionsQuery.data?.solutions?.filter((s) => s.available).length ?? 0) > 0 && (
              <div className="pt-2">
                <p className="text-xs font-medium text-muted-foreground">
                  Solution categories (for custom packages)
                </p>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {optionsQuery.data?.solutions
                    .filter((s) => s.available)
                    .map((solution) => {
                      const active = selectedCategories.includes(solution.key);
                      return (
                        <button
                          key={solution.key}
                          type="button"
                          onClick={() => toggleCategory(solution.key)}
                          className={`rounded-md border px-2.5 py-1 text-xs font-medium ${active ? "border-primary bg-primary/10 text-primary" : "bg-background text-foreground"}`}
                        >
                          {solution.name}
                        </button>
                      );
                    })}
                </div>
              </div>
            )}
          </div>

          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {result && (
            <div
              role="status"
              className="space-y-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-700"
            >
              <p>{result.message}</p>
              {result.amount && (
                <p className="font-medium">
                  Total due: {result.currency ?? "KES"} {result.amount} ({result.billing_interval})
                </p>
              )}
              {result.payment_url && (
                <a href={result.payment_url} className="inline-block font-semibold underline">
                  Continue to M-Pesa registration checkout
                </a>
              )}
            </div>
          )}
          <Button type="submit" className="w-full" disabled={busy || availablePlans.length === 0}>
            {busy ? "Creating organization…" : "Create organization"}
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
    pageHead("Forgot Password", "Request a OneCore password reset.", "/forgot-password");
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await publicApiRequest("/auth/password-reset/request", {
        method: "POST",
        body: { email: email.trim() },
      });
      setNotice("If an active account matches that email, reset instructions have been sent.");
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
        <Link to="/login" className="font-medium text-primary hover:underline">
          Back to sign in
        </Link>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature="Password recovery" />
      ) : (
        <form onSubmit={(e) => void submit(e)} className="space-y-4">
          <Field
            id="forgot-email"
            label="Account email"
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
            <p role="status" className="text-sm text-emerald-600">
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
  const [token, setToken] = useState(() => {
    if (typeof window === "undefined") return "";
    const queryToken = new URLSearchParams(window.location.search).get("token");
    if (queryToken) return queryToken;
    const hashToken = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token");
    return hashToken ?? "";
  });
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead("Set New Password", "Confirm your password reset token.", "/reset-password");
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      await publicApiRequest("/auth/password-reset/confirm", {
        method: "POST",
        body: { token: token.trim(), new_password: password },
      });
      setNotice("Password updated. You can now sign in with your new password.");
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Set new password"
      subtitle="Enter your reset token and choose a new password."
      footer={
        <Link to="/login" className="font-medium text-primary hover:underline">
          Return to sign in
        </Link>
      }
    >
      {!configured ? (
        <ApiPendingNotice feature="Password reset" />
      ) : (
        <form onSubmit={(e) => void submit(e)} className="space-y-4">
          <Field
            id="reset-token"
            label="Reset token"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            minLength={32}
            required
          />
          <Field
            id="reset-password"
            label="New password (minimum 12 characters)"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={12}
            required
          />
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          {notice && (
            <p role="status" className="text-sm text-emerald-600">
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
