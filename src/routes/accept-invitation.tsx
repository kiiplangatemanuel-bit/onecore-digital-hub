import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/accept-invitation")({
  head: () => pageHead({ title: "Accept organization invitation", description: "Join your invited OneCore organization.", path: "/accept-invitation", noindex: true }),
  component: AcceptInvitation,
});
function AcceptInvitation() {
  const token = new URLSearchParams(typeof window==="undefined"?"":window.location.search).get("token") ?? "";
  const signedIn = !!getAccessToken();
  const [message,setMessage] = useState("");
  const accept = useMutation({mutationFn:()=>apiRequest<{organization_id:number;organization_name:string;role:string}>("/invitations/accept",{method:"POST",body:{token}}),onSuccess:r=>{setMessage("You have joined "+r.organization_name+" as "+r.role.replaceAll("_"," ")+".");window.sessionStorage.setItem("onecore_active_organization_id",String(r.organization_id));},onError:e=>setMessage(describeApiError(e))});
  return <AuthShell eyebrow="Organization invitation" title="Join your team" description="Accept a secure invitation to join an organization on OneCore.">
    {!token?<p role="alert" className="text-sm text-destructive">This invitation link is missing its token. Ask your organization administrator to send a new invitation.</p>:!signedIn?<div className="space-y-3"><p className="text-sm text-muted-foreground">Sign in using the exact email address that received this invitation, then reopen this invitation link.</p><Link className="text-sm font-semibold text-primary underline" to="/login">Sign in to OneCore</Link></div>:<div className="space-y-3"><Button className="w-full" disabled={accept.isPending||accept.isSuccess} onClick={()=>accept.mutate()}>{accept.isPending?"Accepting…":"Accept invitation"}</Button>{message?<p role="status" className="text-sm">{message}</p>:null}{accept.isSuccess?<Link className="text-sm font-semibold text-primary underline" to="/app">Open your workspace</Link>:null}</div>}
  </AuthShell>;
}
