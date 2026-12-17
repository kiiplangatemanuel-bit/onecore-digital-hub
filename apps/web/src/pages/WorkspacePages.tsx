import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, KeyRound, Laptop, ShieldCheck, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { ApiPendingNotice, EmptyNotice, Section } from "@/components/site/blocks";
import { Field } from "@/components/site/Field";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import { api, describeApiError, isApiConfigured, useAuthSession } from "@/lib/api";
import { pageHead } from "@/lib/site";

export function WorkspaceDashboardPage() {
  const configured = isApiConfigured();
  const { token, ready } = useAuthSession();

  useEffect(() => {
    pageHead("Workspace", "OneCore organization workspace.", "/app");
  }, []);

  const access = useQuery({
    queryKey: ["workspace-access-page", token],
    queryFn: api.workspaceAccess,
    enabled: configured && ready && Boolean(token),
    retry: false,
  });

  return (
    <SiteLayout>
      <Section eyebrow="Organization workspace" title="Your modules & operations">
        {!configured ? (
          <ApiPendingNotice feature="Organization workspace" />
        ) : !ready ? (
          <p role="status" className="text-sm text-muted-foreground">
            Restoring session…
          </p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in with your OneCore account to load your authorized organization modules and branch access."
            action={
              <Button asChild>
                <Link to="/login">Customer sign in</Link>
              </Button>
            }
          />
        ) : access.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading workspace entitlements…
          </p>
        ) : access.isError ? (
          <EmptyNotice title="Workspace unavailable" body={describeApiError(access.error)} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {(access.data?.modules ?? []).map((mod) => (
              <Link
                key={mod}
                to={mod === "support" ? "/app/support" : "/app/$module"}
                params={mod === "support" ? undefined : { module: mod }}
                className="flex items-center justify-between rounded-xl border bg-card p-5 shadow-elevated transition hover:border-primary/40"
              >
                <span className="font-semibold capitalize">{mod.replaceAll("-", " ")}</span>
                <ArrowRight className="size-4 text-primary" />
              </Link>
            ))}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function WorkspaceModulePage() {
  const { module } = useParams({ strict: false }) as { module?: string };
  const configured = isApiConfigured();
  const { token, ready } = useAuthSession();

  useEffect(() => {
    pageHead(module ? `Module: ${module}` : "Workspace module", undefined, `/app/${module ?? ""}`);
  }, [module]);

  return (
    <SiteLayout>
      <Section eyebrow="Workspace module" title={module ? module.replaceAll("-", " ") : "Module"}>
        {!configured ? (
          <ApiPendingNotice feature="Workspace module" />
        ) : !ready ? (
          <p role="status" className="text-sm text-muted-foreground">
            Restoring session…
          </p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in to access this organization module."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : (
          <div className="space-y-6">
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
  const qc = useQueryClient();

  const [enrollPassword, setEnrollPassword] = useState("");
  const [enrollSecret, setEnrollSecret] = useState<string | null>(null);
  const [enrollUri, setEnrollUri] = useState<string | null>(null);
  const [confirmCode, setConfirmCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [actionPassword, setActionPassword] = useState("");
  const [actionCode, setActionCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    pageHead("Account Security", "Manage MFA and active sessions.", "/account/security");
  }, []);

  const mfa = useQuery({
    queryKey: ["account-mfa-status", token],
    queryFn: api.mfaStatus,
    enabled: configured && ready && Boolean(token),
    retry: false,
  });

  const sessions = useQuery({
    queryKey: ["account-sessions", token],
    queryFn: api.listSessions,
    enabled:
      configured && ready && Boolean(token) && Boolean(mfa.data?.session_management_available),
    retry: false,
  });

  async function handleStartEnroll(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.mfaEnroll(enrollPassword);
      setEnrollSecret(res.secret);
      setEnrollUri(res.otpauth_uri);
      setEnrollPassword("");
      await qc.invalidateQueries({ queryKey: ["account-mfa-status"] });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmEnroll(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.mfaConfirm(confirmCode.trim());
      setRecoveryCodes(res.recovery_codes);
      setEnrollSecret(null);
      setEnrollUri(null);
      setConfirmCode("");
      setNotice(res.message);
      await qc.invalidateQueries({ queryKey: ["account-mfa-status"] });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRotateRecovery() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.mfaRotateRecoveryCodes(actionPassword, actionCode.trim());
      setRecoveryCodes(res.recovery_codes);
      setActionPassword("");
      setActionCode("");
      setNotice(res.message);
      await qc.invalidateQueries({ queryKey: ["account-mfa-status"] });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDisableMfa() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.mfaDisable(actionPassword, actionCode.trim());
      setRecoveryCodes(null);
      setActionPassword("");
      setActionCode("");
      setNotice(res.message);
      await qc.invalidateQueries({ queryKey: ["account-mfa-status"] });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeSession(sessionId: string) {
    setBusy(true);
    setError(null);
    try {
      const res = await api.revokeSession(sessionId);
      if (res.current_session) {
        await api.logout();
        return;
      }
      await qc.invalidateQueries({ queryKey: ["account-sessions"] });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeOthers() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.revokeOtherSessions();
      setNotice(`Revoked ${res.revoked_count} other active session(s).`);
      await qc.invalidateQueries({ queryKey: ["account-sessions"] });
    } catch (err) {
      setError(describeApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <SiteLayout>
      <Section eyebrow="Account security" title="MFA & active sessions">
        {!configured ? (
          <ApiPendingNotice feature="Account security" />
        ) : !ready ? (
          <p role="status" className="text-sm text-muted-foreground">
            Restoring session…
          </p>
        ) : !token ? (
          <EmptyNotice
            title="Sign in required"
            body="Sign in to manage multi-factor authentication and active devices."
            action={
              <Button asChild>
                <Link to="/login">Sign in</Link>
              </Button>
            }
          />
        ) : mfa.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading security status…
          </p>
        ) : mfa.isError ? (
          <EmptyNotice title="Security status unavailable" body={describeApiError(mfa.error)} />
        ) : (
          <div className="space-y-6">
            {error && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
              >
                {error}
              </p>
            )}
            {notice && (
              <div
                role="status"
                className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-700"
              >
                <p>{notice}</p>
                {!mfa.data?.session_management_available && (
                  <p className="mt-2">
                    <Link to="/admin/login" className="font-semibold underline">
                      Sign in again to unlock your workspace
                    </Link>
                  </p>
                )}
              </div>
            )}

            <div className="rounded-xl border bg-card p-6 shadow-elevated">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-semibold">
                  <ShieldCheck className="size-5 text-primary" />
                  <span>Multi-factor authentication (TOTP)</span>
                </div>
                <span
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${mfa.data.enabled ? "bg-emerald-500/15 text-emerald-700" : "bg-amber-500/15 text-amber-700"}`}
                >
                  {mfa.data.enabled ? "Enabled" : "Not enrolled"}
                </span>
              </div>

              {!mfa.data.session_management_available && (
                <p className="mt-2 text-sm text-amber-700">
                  Your role requires MFA enrollment before accessing protected workspace or
                  administration tools.
                </p>
              )}

              {recoveryCodes && (
                <div className="mt-4 rounded-lg border bg-muted/40 p-4">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    <KeyRound className="size-4 text-primary" />
                    <span>Save your single-use recovery codes</span>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Store these codes safely offline. Each code can be used once if you lose your
                    authenticator app.
                  </p>
                  <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-xs sm:grid-cols-5">
                    {recoveryCodes.map((code) => (
                      <code
                        key={code}
                        className="rounded border bg-background px-2 py-1 text-center"
                      >
                        {code}
                      </code>
                    ))}
                  </div>
                </div>
              )}

              {!mfa.data.enabled ? (
                <div className="mt-5 space-y-5 border-t pt-5">
                  <form onSubmit={(e) => void handleStartEnroll(e)} className="max-w-md space-y-3">
                    <Field
                      id="mfa-enroll-password"
                      label="Confirm current password to begin enrollment"
                      type="password"
                      value={enrollPassword}
                      onChange={(e) => setEnrollPassword(e.target.value)}
                      required
                    />
                    <Button type="submit" disabled={busy}>
                      {enrollSecret ? "Regenerate authenticator secret" : "Start MFA enrollment"}
                    </Button>
                  </form>

                  {enrollSecret && (
                    <form
                      onSubmit={(e) => void handleConfirmEnroll(e)}
                      className="max-w-lg space-y-3 rounded-lg border bg-muted/30 p-4"
                    >
                      <p className="text-sm font-medium">
                        Add this secret key to your authenticator app (1Password, Google
                        Authenticator, or Authy):
                      </p>
                      <code className="block break-all rounded border bg-background p-2 font-mono text-xs">
                        {enrollSecret}
                      </code>
                      {enrollUri && (
                        <p className="break-all text-xs text-muted-foreground">
                          Provisioning URI: <code>{enrollUri}</code>
                        </p>
                      )}
                      <Field
                        id="mfa-confirm-code"
                        label="6-digit verification code"
                        inputMode="numeric"
                        pattern="^\d{6}$"
                        value={confirmCode}
                        onChange={(e) => setConfirmCode(e.target.value)}
                        required
                        placeholder="123456"
                      />
                      <Button type="submit" disabled={busy}>
                        Confirm & enable MFA
                      </Button>
                    </form>
                  )}
                </div>
              ) : (
                <div className="mt-5 space-y-4 border-t pt-5">
                  <p className="text-sm text-muted-foreground">
                    Recovery codes remaining:{" "}
                    <strong className="text-foreground">{mfa.data.recovery_codes_remaining}</strong>
                  </p>
                  <div className="grid max-w-lg gap-3 sm:grid-cols-2">
                    <Field
                      id="mfa-action-password"
                      label="Current password"
                      type="password"
                      value={actionPassword}
                      onChange={(e) => setActionPassword(e.target.value)}
                    />
                    <Field
                      id="mfa-action-code"
                      label="Authenticator or recovery code"
                      value={actionCode}
                      onChange={(e) => setActionCode(e.target.value)}
                      placeholder="123456"
                    />
                  </div>
                  <div className="flex flex-wrap gap-3">
                    <Button
                      type="button"
                      variant="outline"
                      disabled={busy || !actionPassword || !actionCode.trim()}
                      onClick={() => void handleRotateRecovery()}
                    >
                      Rotate recovery codes
                    </Button>
                    <Button
                      type="button"
                      variant="destructive"
                      disabled={busy || !actionPassword || !actionCode.trim()}
                      onClick={() => void handleDisableMfa()}
                    >
                      Disable MFA
                    </Button>
                  </div>
                </div>
              )}
            </div>

            {mfa.data.session_management_available && (
              <div className="rounded-xl border bg-card p-6 shadow-elevated">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 font-semibold">
                    <Laptop className="size-5 text-primary" />
                    <span>Active sessions</span>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={busy || sessions.isPending}
                    onClick={() => void handleRevokeOthers()}
                  >
                    Revoke all other sessions
                  </Button>
                </div>

                {sessions.isPending ? (
                  <p className="mt-4 text-sm text-muted-foreground">Loading active devices…</p>
                ) : sessions.isError ? (
                  <p className="mt-4 text-sm text-destructive">
                    {describeApiError(sessions.error)}
                  </p>
                ) : (sessions.data?.sessions ?? []).length === 0 ? (
                  <p className="mt-4 text-sm text-muted-foreground">No tracked sessions found.</p>
                ) : (
                  <div className="mt-4 space-y-3">
                    {sessions.data.sessions.map((item) => (
                      <article
                        key={item.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2 font-medium">
                            <span>{item.device_name || item.user_agent || "Browser session"}</span>
                            {item.current && (
                              <span className="rounded bg-primary/15 px-2 py-0.5 text-xs text-primary">
                                Current
                              </span>
                            )}
                            {item.mfa_verified && (
                              <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-xs text-emerald-700">
                                MFA verified
                              </span>
                            )}
                            {item.revoked_at && (
                              <span className="rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                                Revoked ({item.revoked_reason ?? "ended"})
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            Method: {item.auth_method} · Last active:{" "}
                            {new Date(item.last_seen_at).toLocaleString()}
                          </p>
                        </div>
                        {!item.revoked_at && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            disabled={busy}
                            onClick={() => void handleRevokeSession(item.id)}
                          >
                            <Trash2 className="mr-1 size-4" />
                            {item.current ? "Sign out" : "Revoke"}
                          </Button>
                        )}
                      </article>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </Section>
    </SiteLayout>
  );
}

export function AdminPage() {
  useEffect(() => {
    pageHead("Platform Administration", "OneCore platform administration.", "/admin");
  }, []);
  return (
    <SiteLayout>
      <div className="container-page py-8">
        <SuperadminWorkspace />
      </div>
    </SiteLayout>
  );
}

export function WhiteLabelAdminPage() {
  const configured = isApiConfigured();
  useEffect(() => {
    pageHead(
      "White-label & Domains",
      "Platform white-label and custom domain controls.",
      "/superadmin-white-label",
    );
  }, []);

  return (
    <SiteLayout>
      <Section eyebrow="Platform administration" title="White-label & custom domains">
        {!configured ? (
          <ApiPendingNotice feature="White-label domain management" />
        ) : (
          <EmptyNotice
            title="Manage custom domains via Superadmin workspace"
            body="Verified custom domains resolve through /api/v1/website/resolve-host."
            action={
              <Button asChild>
                <Link to="/admin">Return to administration</Link>
              </Button>
            }
          />
        )}
      </Section>
    </SiteLayout>
  );
}

export function CareersPortalPage() {
  useEffect(() => {
    pageHead("Applicant Portal", "Track your OneCore job applications.", "/careers/portal");
  }, []);
  return (
    <SiteLayout>
      <Section eyebrow="Careers" title="My applications">
        {!isApiConfigured() ? (
          <ApiPendingNotice feature="Applicant portal" />
        ) : (
          <EmptyNotice
            title="No active applications"
            body="Submitted applications appear here once linked to your account."
          />
        )}
      </Section>
    </SiteLayout>
  );
}
