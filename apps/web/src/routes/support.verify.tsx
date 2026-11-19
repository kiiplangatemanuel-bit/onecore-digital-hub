import { useEffect, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { api, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

export const Route = createFileRoute("/support/verify")({ component: VerifySupportTicket });

function VerifySupportTicket() {
  const [state, setState] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("Verifying your email ownership…");
  const [reference, setReference] = useState("");
  const [accessToken, setAccessToken] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const ticket = params.get("ticket") ?? "";
    const token = params.get("token") ?? "";
    // Remove the one-time verification token from the visible URL immediately.
    window.history.replaceState(null, "", window.location.pathname);
    if (!ticket || !token) {
      setState("error");
      setMessage("This verification link is incomplete. Return to the support page and request a fresh verification email.");
      return;
    }
    let active = true;
    api.verifyPublicSupportTicket(ticket, token).then(result => {
      if (!active) return;
      setReference(result.ticket_number);
      setAccessToken(result.access_token);
      setState("success");
      setMessage("Your email address is verified. Your private ticket access key is shown below once; copy and store it securely.");
    }).catch(error => {
      if (!active) return;
      setState("error");
      setMessage(describeApiError(error));
    });
    return () => { active = false; };
  }, []);

  return <SiteLayout><main className="container-page max-w-2xl py-16">
    <section className="rounded-xl border bg-card p-6">
      <h1 className="text-2xl font-semibold">Support ticket verification</h1>
      <p role="status" className="mt-3 text-sm text-muted-foreground">{message}</p>
      {state === "loading" && <p className="mt-4 text-sm text-muted-foreground">Please keep this page open while verification completes.</p>}
      {state === "success" && <div className="mt-5 space-y-3 rounded-lg border p-4">
        <div><p className="text-xs font-semibold text-muted-foreground">Ticket reference</p><p className="font-mono">{reference}</p></div>
        <div>
          <p className="text-xs font-semibold text-muted-foreground">Private access key — shown once</p>
          <p className="break-all rounded bg-muted p-3 font-mono text-xs">{accessToken}</p>
          <p className="text-xs text-muted-foreground">Store this key securely. Anyone with it can read and reply to this ticket.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" onClick={async () => { try { await navigator.clipboard.writeText(accessToken); toast.success("Private access key copied."); } catch { toast.error("Clipboard access is unavailable. Select and copy the key manually."); } }}>Copy private access key</Button>
            <Button asChild size="sm"><Link to="/support">Open support</Link></Button>
          </div>
        </div>
      </div>}
      {state === "error" && <p className="mt-4 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm">For your security, verification links can only be used once and expire after 30 minutes. If this link has expired or was already used, return to Support and request another verification email.</p>}
      <Button asChild className="mt-6" variant="outline"><Link to="/support">Return to support</Link></Button>
    </section>
  </main></SiteLayout>;
}
