import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, KeyRound, Laptop, PlugZap, ShieldCheck, Trash2 } from "lucide-react";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import { OrganizationCommunicationPanel } from "@/components/integrations/CommunicationSettingsPanels";
import { OrganizationIntegrationsPanel } from "@/components/integrations/IntegrationRegistryPanels";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import {
  api,
  describeApiError,
  getActiveOrganizationId,
  isApiConfigured,
  publicApiRequest,
  setActiveOrganizationId,
  setMfaSetupToken,
  useAuthSession,
} from "@/lib/api";
import { toast } from "sonner";

export function LoginPage({ isAdmin = false }: { isAdmin?: boolean }) {
  const configured = isApiConfigured();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [enrollmentData, setEnrollmentData] = useState<{
    secret: string;
    otpauth_uri: string;
  } | null>(null);
  const [enrollmentRequired, setEnrollmentRequired] = useState(false);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!configured) return;
    setBusy(true);
    try {
      const result = await api.login({
        email: email.trim(),
        password,
        audience: isAdmin ? "admin" : "customer",
      });
      if (result.mfa_enrollment_required) {
        setEnrollmentRequired(true);
        setChallengeToken(null);
        const enrollment = await api.enrollMfa(password);
        setEnrollmentData({ secret: enrollment.secret, otpauth_uri: enrollment.otpauth_uri });
        toast.info("MFA enrollment is required before continuing.");
      } else if (result.mfa_required && result.challenge_token) {
        setChallengeToken(result.challenge_token);
        setEnrollmentRequired(false);
        toast.info("Enter your authenticator or recovery code.");
      } else if (result.access_token) {
        toast.success("Signed in");
        await navigate({ to: isAdmin ? "/admin" : "/app" });
      }
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleMfaChallenge(e: FormEvent) {
    e.preventDefault();
    if (!configured || !challengeToken) return;
    setBusy(true);
    try {
      await api.completeMfaChallenge({
        challenge_token: challengeToken,
        code: mfaCode.trim(),
      });
      toast.success("Signed in");
      await navigate({ to: isAdmin ? "/admin" : "/app" });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  async function handleMfaConfirm(e: FormEvent) {
    e.preventDefault();
    if (!configured) return;
    setBusy(true);
    try {
      const confirmed = await api.confirmMfa(mfaCode.trim());
      setRecoveryCodes(confirmed.recovery_codes);
      setMfaSetupToken(null);
      setEnrollmentRequired(false);
      setEnrollmentData(null);
      setMfaCode("");
      toast.success("MFA enabled. Save your recovery codes, then sign in again.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={isAdmin ? "Platform administrator sign in" : "Sign in to OneCore"}
      subtitle={
        isAdmin
          ? "Restricted platform administration access with mandatory MFA enforcement."
          : "Access your organization workspace, modules and permissions."
      }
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
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Authentication" />}
        {recoveryCodes ? (
          <div className="space-y-4 rounded-xl border bg-muted/30 p-4">
            <p className="text-sm font-semibold">MFA enabled — save your recovery codes</p>
            <ul className="grid grid-cols-2 gap-2 font-mono text-xs">
              {recoveryCodes.map((code) => (
                <li key={code} className="rounded border bg-background px-2 py-1">
                  {code}
                </li>
              ))}
            </ul>
            <Button
              type="button"
              className="w-full"
              onClick={() => {
                setRecoveryCodes(null);
                setPassword("");
              }}
            >
              Continue to sign in
            </Button>
          </div>
        ) : enrollmentRequired && enrollmentData ? (
          <form onSubmit={handleMfaConfirm} className="space-y-4">
            <div className="space-y-2 rounded-lg border bg-muted/30 p-3 text-xs">
              <p className="font-semibold">Set up your authenticator app</p>
              <p className="text-muted-foreground">
                Secret key:{" "}
                <code className="font-mono text-foreground">{enrollmentData.secret}</code>
              </p>
            </div>
            <Field
              id="mfa-confirm-code"
              label="6-digit authenticator code"
              inputMode="numeric"
              required
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
            />
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Verifying…" : "Enable MFA"}
            </Button>
          </form>
        ) : challengeToken ? (
          <form onSubmit={handleMfaChallenge} className="space-y-4">
            <Field
              id="mfa-challenge-code"
              label="Authenticator or recovery code"
              autoComplete="one-time-code"
              required
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
            />
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Verifying…" : "Verify & sign in"}
            </Button>
            <Button
              type="button"
              variant="ghost"
              className="w-full"
              onClick={() => {
                setChallengeToken(null);
                setMfaCode("");
              }}
            >
              Back to password
            </Button>
          </form>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <Field
              id="login-email"
              label="Work email"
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
            <Button type="submit" className="w-full" disabled={!configured || busy}>
              {busy ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}

export function RegisterPage() {
  const configured = isApiConfigured();
  const [organizationName, setOrganizationName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!configured) return;
    setBusy(true);
    try {
      await publicApiRequest("/auth/register-organization", {
        method: "POST",
        body: {
          organization_name: organizationName.trim(),
          full_name: fullName.trim(),
          email: email.trim(),
          password,
        },
      });
      toast.success("Registration submitted. Check your email to verify your organization.");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Create your organization"
      subtitle="Register your company on OneCore and verify your work email to begin."
      footer={
        <p>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary underline">
            Sign in
          </Link>
        </p>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Organization registration" />}
        <form onSubmit={handleSubmit} className="space-y-4">
          <Field
            id="reg-org"
            label="Organization name"
            required
            value={organizationName}
            onChange={(e) => setOrganizationName(e.target.value)}
          />
          <Field
            id="reg-name"
            label="Your full name"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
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
            id="reg-password"
            label="Password"
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy ? "Creating organization…" : "Create organization"}
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}

export function PasswordRecoveryPage({ mode }: { mode: "forgot" | "reset" }) {
  const configured = isApiConfigured();
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!configured) return;
    setBusy(true);
    try {
      if (mode === "forgot") {
        await publicApiRequest("/auth/password-reset/request", {
          method: "POST",
          body: { email: email.trim() },
        });
        toast.success("If an account exists for that email, a reset link has been queued.");
      } else {
        await publicApiRequest("/auth/password-reset/confirm", {
          method: "POST",
          body: { token: token.trim(), new_password: password },
        });
        toast.success("Password updated. You may now sign in.");
      }
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={mode === "forgot" ? "Reset your password" : "Choose a new password"}
      subtitle={
        mode === "forgot"
          ? "Enter your account email to request a password reset token."
          : "Enter your reset token and choose a strong new password."
      }
      footer={
        <Link to="/login" className="underline hover:text-foreground">
          Return to sign in
        </Link>
      }
    >
      <div className="space-y-4">
        {!configured && <ApiPendingNotice feature="Password recovery" />}
        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "forgot" ? (
            <Field
              id="reset-email"
              label="Account email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          ) : (
            <>
              <Field
                id="reset-token"
                label="Reset token"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
              <Field
                id="reset-password"
                label="New password"
                type="password"
                minLength={8}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </>
          )}
          <Button type="submit" className="w-full" disabled={!configured || busy}>
            {busy
              ? "Submitting…"
              : mode === "forgot"
                ? "Send reset instructions"
                : "Reset password"}
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}

export function WorkspacePage({ section = "overview" }: { section?: string }) {
  const configured = isApiConfigured();
  const { token, ready } = useAuthSession();
  const queryClient = useQueryClient();
  const [orgId, setOrgId] = useState<string | null>(() => getActiveOrganizationId());

  const me = useQuery({
    queryKey: ["workspace-me"],
    queryFn: api.me,
    enabled: configured && ready && !!token,
    retry: false,
  });
  const orgs = useQuery({
    queryKey: ["workspace-orgs"],
    queryFn: api.organizations,
    enabled: configured && ready && !!token && me.isSuccess,
    retry: false,
  });
  const effectiveOrgId = orgId ?? (orgs.data?.[0] ? String(orgs.data[0].id) : null);
  const access = useQuery({
    queryKey: ["workspace-access-view", effectiveOrgId],
    queryFn: api.workspaceAccess,
    enabled: configured && ready && !!token && me.isSuccess && !!effectiveOrgId,
    retry: false,
  });

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Customer Workspace"
        title="Unified Organization Workspace"
        intro="Role-, branch- and entitlement-driven access across your organization."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Workspace API is not connected"
            body="Configure VITE_ONECORE_API_URL to connect this workspace to your OneCore FastAPI service."
            action={<PlugZap className="size-5 text-warning" />}
          />
        ) : !ready ? (
          <p className="text-sm text-muted-foreground">Restoring your workspace session…</p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in with your OneCore account to load your authorized organizations and modules."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : me.isPending ? (
          <p className="text-sm text-muted-foreground">Loading your workspace session…</p>
        ) : me.isError ? (
          <EmptyNotice title="Session error" body={describeApiError(me.error)} />
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-5">
              <div>
                <p className="text-sm font-semibold">{me.data.full_name}</p>
                <p className="text-xs text-muted-foreground">{me.data.email}</p>
              </div>
              {orgs.data && orgs.data.length > 0 && (
                <label className="flex items-center gap-2 text-sm">
                  <Building2 className="size-4 text-muted-foreground" />
                  <select
                    value={effectiveOrgId ?? ""}
                    onChange={(e) => {
                      const nextOrg = e.target.value;
                      setActiveOrganizationId(nextOrg);
                      setOrgId(nextOrg);
                      void queryClient.invalidateQueries({ queryKey: ["workspace-access-view"] });
                    }}
                    className="h-9 rounded-md border bg-background px-3 text-sm"
                  >
                    {orgs.data.map((org) => (
                      <option key={org.id} value={String(org.id)}>
                        {org.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>

            {section === "overview" && (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {(access.data?.modules ?? []).map((mod) => (
                  <a
                    key={mod}
                    href={`/app/${mod}`}
                    className="rounded-xl border bg-card p-5 transition hover:border-primary"
                  >
                    <p className="font-semibold capitalize">{mod.replaceAll("-", " ")}</p>
                    <p className="mt-1 text-xs text-muted-foreground">Open module</p>
                  </a>
                ))}
              </div>
            )}

            <OrganizationIntegrationsPanel />
            <OrganizationCommunicationPanel />
            <KnowledgeBasePanel audience="organization" />
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function AccountSecurityPage() {
  const configured = isApiConfigured();
  const { token, ready } = useAuthSession();
  const navigate = useNavigate();

  const mfa = useQuery({
    queryKey: ["account-mfa-status"],
    queryFn: api.mfaStatus,
    enabled: configured && ready && !!token,
    retry: false,
  });

  const sessions = useQuery({
    queryKey: ["account-sessions"],
    queryFn: api.sessions,
    enabled: configured && ready && !!token,
    retry: false,
  });

  async function handleRevoke(sessionId: string) {
    try {
      const res = await api.revokeSession(sessionId);
      if (res.current_session) {
        await api.logout();
        toast.success("Current session revoked");
        await navigate({ to: "/login" });
        return;
      }
      toast.success("Session revoked");
      await sessions.refetch();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  async function handleRevokeOthers() {
    try {
      const res = await api.revokeOtherSessions();
      toast.success(`Revoked ${res.revoked_count} other active session(s).`);
      await sessions.refetch();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Identity & Security"
        title="Account security & active devices"
        intro="Manage two-factor authentication, recovery codes and active sessions."
      />
      <Section>
        {!configured ? (
          <EmptyNotice
            title="Security API is not connected"
            body="Connect VITE_ONECORE_API_URL to inspect MFA factors and revoke active device sessions."
            action={<PlugZap className="size-5 text-warning" />}
          />
        ) : !ready ? (
          <p className="text-sm text-muted-foreground">Restoring your session…</p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in with your OneCore account to manage MFA and active sessions."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : (
          <div className="grid gap-5 md:grid-cols-2">
            <article className="rounded-xl border bg-card p-6">
              <ShieldCheck className="size-6 text-primary" />
              <h2 className="mt-3 font-semibold">Multi-factor authentication (MFA)</h2>
              {mfa.isPending ? (
                <p className="mt-2 text-sm text-muted-foreground">Loading MFA status…</p>
              ) : mfa.isError ? (
                <p className="mt-2 text-sm text-destructive">{describeApiError(mfa.error)}</p>
              ) : (
                <div className="mt-2 space-y-1 text-sm text-muted-foreground">
                  <p>Status: {mfa.data.enabled ? "Enabled" : "Not enabled"}</p>
                  <p>Recovery codes remaining: {mfa.data.recovery_codes_remaining}</p>
                </div>
              )}
            </article>
            <article className="rounded-xl border bg-card p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <KeyRound className="size-6 text-primary" />
                  <h2 className="font-semibold">Active sessions & devices</h2>
                </div>
                {sessions.data && sessions.data.sessions.length > 1 && (
                  <Button size="sm" variant="outline" onClick={() => void handleRevokeOthers()}>
                    Revoke other sessions
                  </Button>
                )}
              </div>
              {sessions.isPending ? (
                <p className="mt-3 text-sm text-muted-foreground">Loading active sessions…</p>
              ) : sessions.isError ? (
                <p className="mt-3 text-sm text-destructive">{describeApiError(sessions.error)}</p>
              ) : !sessions.data.sessions.length ? (
                <p className="mt-3 text-sm text-muted-foreground">No tracked sessions found.</p>
              ) : (
                <div className="mt-4 space-y-3">
                  {sessions.data.sessions.map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-3 rounded-lg border p-3 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="flex items-center gap-1.5 font-semibold">
                          <Laptop className="size-3.5 text-muted-foreground" />
                          <span className="truncate">
                            {item.device_name || item.user_agent || "Browser session"}
                          </span>
                          {item.current && (
                            <span className="rounded bg-primary/10 px-1.5 py-0.5 text-[10px] text-primary">
                              Current
                            </span>
                          )}
                        </p>
                        <p className="mt-1 text-muted-foreground">
                          Method: {item.auth_method} · MFA: {item.mfa_verified ? "yes" : "no"} ·{" "}
                          {item.revoked_at ? `Revoked (${item.revoked_reason})` : "Active"}
                        </p>
                      </div>
                      {!item.revoked_at && (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`Revoke session ${item.id}`}
                          onClick={() => void handleRevoke(item.id)}
                        >
                          <Trash2 className="size-4 text-destructive" />
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </article>
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}
