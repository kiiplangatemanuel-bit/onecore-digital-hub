import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/accept-platform-invitation")({
  head: () => pageHead({ title: "Accept OneCore staff invitation", description: "Securely accept your OneCore platform staff invitation.", path: "/accept-platform-invitation", noindex: true }),
  component: AcceptPlatformInvitation,
});

function AcceptPlatformInvitation() {
  const token = new URLSearchParams(typeof window === "undefined" ? "" : window.location.search).get("token") ?? "";
  const signedIn = !!getAccessToken();
  const [fullName,setFullName] = useState("");
  const [password,setPassword] = useState("");
  const [message,setMessage] = useState("");
  const accept = useMutation({
    mutationFn: () => apiRequest<{status:string;message:string}>(
      signedIn ? "/admin/platform/staff-invitations/accept-authenticated" : "/admin/platform/staff-invitations/accept",
      { method:"POST", body: signedIn ? {token} : {token,full_name:fullName.trim(),password} },
    ),
    onSuccess: result => setMessage(result.message),
    onError: error => setMessage(describeApiError(error)),
  });
  return <AuthShell title="Accept your OneCore invitation" subtitle="Your role is activated only after this secure invitation is verified." footer={<>Invitation links are single-use and expire after seven days. Platform access requires MFA.</>}>
    {!token ? <p role="alert" className="text-sm text-destructive">This invitation link is missing its token. Ask the Root Superadmin to send a new invitation.</p> :
      !signedIn ? <div className="space-y-3">
        <p className="text-sm text-muted-foreground">Create your staff account using the email address that received this invitation. The invitation link verifies ownership of that mailbox.</p>
        <form className="space-y-3" onSubmit={e=>{e.preventDefault();accept.mutate();}}>
          <label className="block text-sm font-medium">Full name<input required minLength={2} maxLength={180} autoComplete="name" value={fullName} onChange={e=>setFullName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm font-medium">Create password<input required type="password" minLength={12} maxLength={128} autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <Button type="submit" className="w-full" disabled={accept.isPending}>{accept.isPending?"Accepting invitation…":"Create account and accept invitation"}</Button>
        </form>
        <p className="text-xs text-muted-foreground">Already have a OneCore account? <a className="font-semibold text-primary underline" href={`/admin/login?next=${encodeURIComponent(`/accept-platform-invitation?token=${token}`)}`}>Sign in first</a>, then reopen this invitation link.</p>
      </div> :
      <div className="space-y-3">
        <p className="text-sm text-muted-foreground">You are signed in. Accept the invitation only if this account uses the invited email address.</p>
        <Button className="w-full" disabled={accept.isPending||accept.isSuccess} onClick={()=>accept.mutate()}>{accept.isPending?"Accepting…":"Accept staff invitation"}</Button>
      </div>}
    {message&&<p role="status" className="rounded-md border p-3 text-sm">{message}</p>}
    {accept.isSuccess&&<a className="text-sm font-semibold text-primary underline" href="/admin/login">Continue to OneCore sign in</a>}
  </AuthShell>;
}
