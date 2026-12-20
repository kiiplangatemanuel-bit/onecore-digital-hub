import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/accept-invitation")({
  head: () => pageHead({ title: "Accept OneCore staff invitation", description: "Securely accept a OneCore staff invitation.", path: "/accept-invitation", noindex: true }),
  component: AcceptInvitation,
});

function AcceptInvitation() {
  const searchParams = new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);
  const hashParams = new URLSearchParams(typeof window === "undefined" ? "" : window.location.hash.replace(/^#/, ""));
  const platformInvite = hashParams.get("kind") === "platform" || searchParams.get("kind") === "platform";
  const token = platformInvite ? (hashParams.get("token") ?? searchParams.get("token") ?? "") : "";
  const signedIn = !!getAccessToken();
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const accept = useMutation({
    mutationFn: () => apiRequest<{ status: string; message: string }>(
      signedIn ? "/admin/platform/staff-invitations/accept-authenticated" : "/admin/platform/staff-invitations/accept",
      { method: "POST", body: signedIn ? { token } : { token, full_name: fullName.trim(), password } },
    ),
    onSuccess: result => setMessage(result.message),
    onError: error => setMessage(describeApiError(error)),
  });

  return (
    <AuthShell
      title={platformInvite ? "Accept your OneCore staff invitation" : "Client access is arranged by OneCore"}
      subtitle={platformInvite ? "Your platform role is activated only after this secure invitation is verified." : "OneCore Digital Hub is the private workspace for OneCore staff. Client solutions run in their own applications."}
      footer={platformInvite ? "Staff invitation links are single-use, expire after seven days and require MFA for privileged access." : <>Need a project quotation? <Link to="/support" className="font-medium text-primary underline">Contact OneCore</Link>.</>}
    >
      {!platformInvite ? (
        <p className="text-sm text-muted-foreground">
          This portal does not accept client or organisation invitations. For an active project,
          contact your OneCore delivery contact. For a new project, send us an enquiry.
        </p>
      ) : !token ? (
        <p role="alert" className="text-sm text-destructive">This staff invitation is missing its token. Ask OneCore Superadmin to issue a new invitation.</p>
      ) : !signedIn ? (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">Create your staff account using the email address that received this invitation. The single-use link verifies ownership of that mailbox.</p>
          <form className="space-y-3" onSubmit={event => { event.preventDefault(); accept.mutate(); }}>
            <label className="block text-sm font-medium">Full name<input required minLength={2} maxLength={180} value={fullName} onChange={event => setFullName(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <label className="block text-sm font-medium">Create password<input required type="password" minLength={12} maxLength={128} value={password} onChange={event => setPassword(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" /></label>
            <Button type="submit" className="w-full" disabled={accept.isPending}>{accept.isPending ? "Accepting invitation…" : "Create staff account and accept"}</Button>
          </form>
          <p className="text-xs text-muted-foreground">Already have a OneCore staff account? <a className="font-semibold text-primary underline" href="/admin/login">Sign in through the staff portal</a>, then reopen this invitation link.</p>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">You are signed in. Accept this invitation only if this account uses the invited email address.</p>
          <Button className="w-full" disabled={accept.isPending || accept.isSuccess} onClick={() => accept.mutate()}>{accept.isPending ? "Accepting…" : "Accept staff invitation"}</Button>
        </div>
      )}
      {message && <p role="status" className="rounded-md border p-3 text-sm">{message}</p>}
      {platformInvite && accept.isSuccess && <a className="text-sm font-semibold text-primary underline" href="/admin/login">Continue to OneCore staff sign in</a>}
    </AuthShell>
  );
}
