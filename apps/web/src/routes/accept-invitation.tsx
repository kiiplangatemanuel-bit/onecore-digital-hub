import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/accept-invitation")({
  head: () =>
    pageHead({
      title: "Accept organization invitation",
      description: "Join your invited organisation.",
      path: "/accept-invitation",
      noindex: true,
    }),
  component: AcceptInvitation,
});
function InvitedRegistration({
  token,
  onComplete,
}: {
  token: string;
  onComplete: (message: string) => void;
}) {
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const registration = useMutation({
    mutationFn: () =>
      apiRequest<{ status: string; message: string }>("/auth/register-invited", {
        method: "POST",
        body: { token, full_name: fullName.trim(), password },
      }),
    onSuccess: (r) => onComplete(r.message),
    onError: (e) => onComplete(describeApiError(e)),
  });
  return (
    <form
      className="mt-4 space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        registration.mutate();
      }}
    >
      <label className="block text-sm font-medium">
        Full name
        <input
          required
          minLength={2}
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
        />
      </label>
      <label className="block text-sm font-medium">
        Create password
        <input
          required
          type="password"
          minLength={12}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
        />
      </label>
      <Button type="submit" className="w-full" disabled={registration.isPending}>
        {registration.isPending ? "Creating account…" : "Create account and join"}
      </Button>
    </form>
  );
}
function AcceptInvitation() {
  const token =
    new URLSearchParams(typeof window === "undefined" ? "" : window.location.search).get("token") ??
    "";
  const signedIn = !!getAccessToken();
  const [message, setMessage] = useState("");
  const accept = useMutation({
    mutationFn: () =>
      apiRequest<{ organization_id: number; organization_name: string; role: string }>(
        "/invitations/accept",
        { method: "POST", body: { token } },
      ),
    onSuccess: (r) => {
      setMessage(
        "You have joined " + r.organization_name + " as " + r.role.replaceAll("_", " ") + ".",
      );
      window.sessionStorage.setItem("onecore_active_organization_id", String(r.organization_id));
    },
    onError: (e) => setMessage(describeApiError(e)),
  });
  return (
    <AuthShell
      title="Join your team"
      subtitle="Accept a secure invitation to join your organisation workspace."
      footer={<>Your invitation is linked to the email address it was sent to.</>}
    >
      {!token ? (
        <p role="alert" className="text-sm text-destructive">
          This invitation link is missing its token. Ask your organization administrator to send a
          new invitation.
        </p>
      ) : !signedIn ? (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">
            Sign in using the exact email address that received this invitation, then reopen this
            invitation link.
          </p>
          <a
            className="text-sm font-semibold text-primary underline"
            href={`/login?next=${encodeURIComponent(`/accept-invitation?token=${token}`)}`}
          >
            Sign in
          </a>
          <p className="text-xs text-muted-foreground">
            New to this workspace? Create an account with the invited email address below.
          </p>
          <InvitedRegistration token={token} onComplete={setMessage} />
          {message ? (
            <p role="status" className="text-sm">
              {message}
            </p>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          <Button
            className="w-full"
            disabled={accept.isPending || accept.isSuccess}
            onClick={() => accept.mutate()}
          >
            {accept.isPending ? "Accepting…" : "Accept invitation"}
          </Button>
          {message ? (
            <p role="status" className="text-sm">
              {message}
            </p>
          ) : null}
          {accept.isSuccess ? (
            <Link className="text-sm font-semibold text-primary underline" to="/app">
              Open your workspace
            </Link>
          ) : null}
        </div>
      )}
    </AuthShell>
  );
}
