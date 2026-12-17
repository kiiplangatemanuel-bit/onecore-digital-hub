import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Laptop,
  LogOut,
  RefreshCw,
  ShieldCheck,
  Smartphone,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { api, apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

type Session = {
  id: string;
  device_name: string;
  user_agent: string;
  auth_method: string;
  mfa_verified: boolean;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_reason: string;
  invalidated_by_auth_version: boolean;
  current: boolean;
};
type SessionInventory = {
  sessions: Session[];
  current_session_id: string | null;
  legacy_session: boolean;
};
type MfaStatus = {
  enabled: boolean;
  setup_pending: boolean;
  recovery_codes_remaining: number;
  session_management_available: boolean;
};

export const Route = createFileRoute("/account/security")({
  head: () =>
    pageHead({
      title: "Account security and devices",
      description: "Review your OneCore sign-in sessions and multi-factor authentication.",
      path: "/account/security",
      noindex: true,
    }),
  component: AccountSecurity,
});

function AccountSecurity() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const [busySession, setBusySession] = useState("");
  const me = useQuery({
    queryKey: ["current-user"],
    queryFn: api.me,
    enabled: !!token,
    retry: false,
  });
  const mfa = useQuery({
    queryKey: ["account-mfa-status"],
    queryFn: () => apiRequest<MfaStatus>("/auth/mfa/status"),
    enabled: !!token,
    retry: false,
  });
  const sessions = useQuery({
    queryKey: ["account-sessions"],
    queryFn: () => apiRequest<SessionInventory>("/auth/sessions"),
    enabled: !!token && me.isSuccess && mfa.data?.session_management_available !== false,
    retry: false,
  });

  async function revokeSession(session: Session) {
    if (
      !window.confirm(
        session.current
          ? "Revoke this device? You will be signed out immediately."
          : "Revoke this device session?",
      )
    )
      return;
    setBusySession(session.id);
    try {
      await apiRequest(`/auth/sessions/${encodeURIComponent(session.id)}`, { method: "DELETE" });
      if (session.current) {
        api.logout();
        window.location.assign("/login");
        return;
      }
      await qc.invalidateQueries({ queryKey: ["account-sessions"] });
    } catch (error) {
      window.alert(describeApiError(error));
    } finally {
      setBusySession("");
    }
  }

  async function revokeOthers() {
    if (!window.confirm("Sign out every other active device and keep this device signed in?"))
      return;
    setBusySession("others");
    try {
      await apiRequest("/auth/sessions/revoke-others", { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["account-sessions"] });
    } catch (error) {
      window.alert(describeApiError(error));
    } finally {
      setBusySession("");
    }
  }

  const date = (value: string) => {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
  };

  return (
    <SiteLayout>
      <main className="container-page py-10 md:py-16">
        <div className="max-w-3xl">
          <p className="eyebrow text-primary">Identity & access</p>
          <h1 className="mt-3 text-3xl font-semibold md:text-4xl">Account security and devices</h1>
          <p className="mt-3 text-muted-foreground">
            Review the devices signed in to your account. Device names and browser details are
            descriptive and are not proof of physical device identity.
          </p>
          {!token ? (
            <div className="mt-6 rounded-xl border p-5">
              <p className="text-sm">Sign in to review your security settings.</p>
              <Button asChild className="mt-3">
                <Link to="/login">Sign in</Link>
              </Button>
            </div>
          ) : (
            <>
              {me.isError && (
                <p role="alert" className="mt-5 flex items-center gap-2 text-sm text-destructive">
                  <AlertCircle className="size-4" />
                  {describeApiError(me.error)}
                </p>
              )}
              <section className="mt-7 rounded-xl border bg-card p-5">
                <div className="flex items-center gap-3">
                  <ShieldCheck className="size-5 text-primary" />
                  <h2 className="font-semibold">Multi-factor authentication</h2>
                </div>
                {mfa.isPending ? (
                  <p className="mt-3 text-sm text-muted-foreground">Checking MFA status…</p>
                ) : mfa.isError ? (
                  <p role="alert" className="mt-3 text-sm text-destructive">
                    {describeApiError(mfa.error)}
                  </p>
                ) : (
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm">
                        {mfa.data.enabled ? "MFA is enabled" : "MFA is not enabled"}
                      </p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {mfa.data.recovery_codes_remaining} unused recovery codes remain.
                      </p>
                    </div>
                    {!mfa.data.enabled && (
                      <Button variant="outline" asChild>
                        <Link to="/mfa-setup">Set up MFA</Link>
                      </Button>
                    )}
                  </div>
                )}
              </section>
              <section className="mt-6 rounded-xl border bg-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="font-semibold">Signed-in devices</h2>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Latest 50 sessions for your account only.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void sessions.refetch()}
                    disabled={sessions.isFetching}
                  >
                    <RefreshCw className="mr-2 size-4" />
                    Refresh
                  </Button>
                </div>
                {mfa.data?.session_management_available === false ? (
                  <p className="mt-4 rounded-lg border p-3 text-sm text-muted-foreground">
                    Complete MFA setup before managing device sessions.
                  </p>
                ) : sessions.isPending ? (
                  <p className="mt-4 text-sm text-muted-foreground">Loading devices…</p>
                ) : sessions.isError ? (
                  <p role="alert" className="mt-4 text-sm text-destructive">
                    {describeApiError(sessions.error)}
                  </p>
                ) : (
                  <>
                    {sessions.data.legacy_session && (
                      <p className="mt-4 rounded-lg border p-3 text-sm text-muted-foreground">
                        This sign-in predates device tracking. Sign in again to identify this device
                        and use sign-out-other-devices.
                      </p>
                    )}
                    <div className="mt-4 space-y-3">
                      {sessions.data.sessions.length === 0 ? (
                        <p className="text-sm text-muted-foreground">
                          No tracked device sessions were found.
                        </p>
                      ) : (
                        sessions.data.sessions.map((session) => {
                          const invalidated =
                            !!session.revoked_at ||
                            session.invalidated_by_auth_version ||
                            new Date(session.expires_at).getTime() <= Date.now();
                          return (
                            <article key={session.id} className="rounded-lg border p-4">
                              <div className="flex flex-wrap items-start justify-between gap-3">
                                <div className="flex min-w-0 items-start gap-3">
                                  {session.user_agent.toLowerCase().includes("mobile") ? (
                                    <Smartphone className="mt-1 size-5 shrink-0 text-muted-foreground" />
                                  ) : (
                                    <Laptop className="mt-1 size-5 shrink-0 text-muted-foreground" />
                                  )}
                                  <div className="min-w-0">
                                    <p className="font-medium">
                                      {session.device_name || "Unnamed device"}{" "}
                                      {session.current && (
                                        <span className="ml-1 text-xs text-primary">
                                          (this device)
                                        </span>
                                      )}
                                    </p>
                                    <p className="mt-1 break-words text-xs text-muted-foreground">
                                      {session.user_agent || "Browser details unavailable"}
                                    </p>
                                    <p className="mt-2 text-xs text-muted-foreground">
                                      Method: {session.auth_method} · MFA verified:{" "}
                                      {session.mfa_verified ? "Yes" : "No"}
                                    </p>
                                    <p className="mt-1 text-xs text-muted-foreground">
                                      Last seen: {date(session.last_seen_at)} · Expires:{" "}
                                      {date(session.expires_at)}
                                    </p>
                                  </div>
                                </div>
                                <div className="flex items-center gap-2">
                                  {invalidated ? (
                                    <span className="text-xs text-muted-foreground">
                                      Signed out / expired
                                    </span>
                                  ) : (
                                    <Button
                                      size="sm"
                                      variant="outline"
                                      disabled={busySession === session.id}
                                      onClick={() => void revokeSession(session)}
                                    >
                                      {busySession === session.id ? "Revoking…" : "Revoke"}
                                    </Button>
                                  )}
                                </div>
                              </div>
                              {session.invalidated_by_auth_version && (
                                <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
                                  <CheckCircle2 className="size-3" />
                                  Invalidated by an account security change.
                                </p>
                              )}
                            </article>
                          );
                        })
                      )}
                    </div>
                    {!sessions.data.legacy_session &&
                      sessions.data.sessions.some(
                        (session) =>
                          !session.current &&
                          !session.revoked_at &&
                          !session.invalidated_by_auth_version &&
                          new Date(session.expires_at).getTime() > Date.now(),
                      ) && (
                        <Button
                          className="mt-4"
                          variant="outline"
                          onClick={() => void revokeOthers()}
                          disabled={busySession === "others"}
                        >
                          <LogOut className="mr-2 size-4" />
                          {busySession === "others" ? "Revoking…" : "Sign out all other devices"}
                        </Button>
                      )}
                  </>
                )}
              </section>
            </>
          )}
        </div>
      </main>
    </SiteLayout>
  );
}
