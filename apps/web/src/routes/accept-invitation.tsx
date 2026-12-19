import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/accept-invitation")({
  head: () => pageHead({ title: "Accept OneCore invitation", description: "Securely accept your OneCore invitation.", path: "/accept-invitation", noindex: true }),
  component: AcceptInvitation,
});

function InvitedRegistration({token,onComplete}:{token:string;onComplete:(message:string)=>void}) {
  const [fullName,setFullName]=useState("");
  const [password,setPassword]=useState("");
  const registration=useMutation({mutationFn:()=>apiRequest<{status:string;message:string}>("/auth/register-invited",{method:"POST",body:{token,full_name:fullName.trim(),password}}),onSuccess:r=>onComplete(r.message),onError:e=>onComplete(describeApiError(e))});
  return <form className="mt-4 space-y-3" onSubmit={e=>{e.preventDefault();registration.mutate();}}>
    <label className="block text-sm font-medium">Full name<input required minLength={2} value={fullName} onChange={e=>setFullName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
    <label className="block text-sm font-medium">Create password<input required type="password" minLength={12} value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
    <Button type="submit" className="w-full" disabled={registration.isPending}>{registration.isPending?"Creating account…":"Create account and join"}</Button>
  </form>;
}

function AcceptInvitation() {
  const searchParams = new URLSearchParams(typeof window==="undefined"?"":window.location.search);
  const hashParams = new URLSearchParams(typeof window==="undefined"?"":window.location.hash.replace(/^#/,""));
  const platformInvite = hashParams.get("kind") === "platform" || searchParams.get("kind") === "platform";
  const token = platformInvite ? (hashParams.get("token") ?? searchParams.get("token") ?? "") : (searchParams.get("token") ?? "");
  const signedIn = !!getAccessToken();
  const [fullName,setFullName] = useState("");
  const [password,setPassword] = useState("");
  const [message,setMessage] = useState("");
  const platformAccept = useMutation({
    mutationFn:()=>apiRequest<{status:string;message:string}>(
      signedIn?"/admin/platform/staff-invitations/accept-authenticated":"/admin/platform/staff-invitations/accept",
      {method:"POST",body:signedIn?{token}:{token,full_name:fullName.trim(),password}},
    ),
    onSuccess:r=>setMessage(r.message),
    onError:e=>setMessage(describeApiError(e)),
  });
  const organizationAccept = useMutation({
    mutationFn:()=>apiRequest<{organization_id:number;organization_name:string;role:string}>("/invitations/accept",{method:"POST",body:{token}}),
    onSuccess:r=>{setMessage("You have joined "+r.organization_name+" as "+r.role.replaceAll("_"," ")+".");window.sessionStorage.setItem("onecore_active_organization_id",String(r.organization_id));},
    onError:e=>setMessage(describeApiError(e)),
  });
  return <AuthShell title={platformInvite?"Accept your OneCore staff invitation":"Join your team"} subtitle={platformInvite?"Your platform role is activated only after this secure invitation is verified.":"Accept a secure invitation to join your organisation workspace."} footer={platformInvite?<>Invitation links are single-use, expire after seven days and require MFA for platform access.</>:<>Your invitation is linked to the email address it was sent to.</>}>
    {!token?<p role="alert" className="text-sm text-destructive">This invitation link is missing its token. Ask your administrator to send a new invitation.</p>:
      platformInvite ? (!signedIn ? <div className="space-y-3">
        <p className="text-sm text-muted-foreground">Create your staff account using the email address that received this invitation. The single-use link verifies ownership of that mailbox.</p>
        <form className="space-y-3" onSubmit={e=>{e.preventDefault();platformAccept.mutate();}}>
          <label className="block text-sm font-medium">Full name<input required minLength={2} maxLength={180} value={fullName} onChange={e=>setFullName(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <label className="block text-sm font-medium">Create password<input required type="password" minLength={12} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
          <Button type="submit" className="w-full" disabled={platformAccept.isPending}>{platformAccept.isPending?"Accepting invitation…":"Create account and accept invitation"}</Button>
        </form>
        <p className="text-xs text-muted-foreground">Already have a OneCore account? <a className="font-semibold text-primary underline" href={`/admin/login?next=${encodeURIComponent(`/accept-invitation#kind=platform&token=${token}`)}`}>Sign in first</a>, then reopen this invitation link.</p>
      </div>:<div className="space-y-3">
        <p className="text-sm text-muted-foreground">You are signed in. Accept this invitation only if this account uses the invited email address.</p>
        <Button className="w-full" disabled={platformAccept.isPending||platformAccept.isSuccess} onClick={()=>platformAccept.mutate()}>{platformAccept.isPending?"Accepting…":"Accept staff invitation"}</Button>
      </div>) :
      (!signedIn?<div className="space-y-3"><p className="text-sm text-muted-foreground">Sign in using the exact email address that received this invitation, then reopen this invitation link.</p><a className="text-sm font-semibold text-primary underline" href={`/login?next=${encodeURIComponent(`/accept-invitation?token=${token}`)}`}>Sign in</a><p className="text-xs text-muted-foreground">New to this workspace? Create an account below.</p><InvitedRegistration token={token} onComplete={setMessage}/></div>:<div className="space-y-3"><Button className="w-full" disabled={organizationAccept.isPending||organizationAccept.isSuccess} onClick={()=>organizationAccept.mutate()}>{organizationAccept.isPending?"Accepting…":"Accept organization invitation"}</Button>{organizationAccept.isSuccess?<Link className="text-sm font-semibold text-primary underline" to="/app">Open your workspace</Link>:null}</div>)}
    {message&&<p role="status" className="rounded-md border p-3 text-sm">{message}</p>}
    {(platformInvite?platformAccept.isSuccess:organizationAccept.isSuccess)&&<a className="text-sm font-semibold text-primary underline" href={platformInvite?"/admin/login":"/app"}>{platformInvite?"Continue to OneCore sign in":"Open your workspace"}</a>}
  </AuthShell>;
}
