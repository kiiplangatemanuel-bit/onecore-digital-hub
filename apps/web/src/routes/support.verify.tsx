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
    window.history.replaceState(null, "", window.location.pathname);
    if (!ticket || !token) {
      setState("error");
      setMessage(
        "The verification link is incomplete. Request a fresh link from the support page.",
      );
      return;
    }
    let active = true;
    api
      .verifySupportTicket(ticket, token)
      .then((result) => {
        if (!active) return;
        setReference(result.ticket_number);
        setAccessToken(result.access_token);
        setState("success");
        setMessage(
          "Your email address is verified. Keep the private access key below; it is shown only once.",
        );
      })
      .catch((error) => {
        if (!active) return;
        setState("error");
        setMessage(describeApiError(error));
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <SiteLayout>
      <main className="container-page max-w-2xl py-16">
        <section className="rounded-xl border bg-card p-6">
          <h1 className="text-2xl font-semibold">Support ticket verification</h1>
          <p role="status" className="mt-3 text-sm text-muted-foreground">
            {message}
          </p>
          {state === "success" && (
            <div className="mt-5 space-y-3 rounded-lg border p-4">
              <div>
                <p className="text-xs font-semibold text-muted-foreground">Ticket reference</p>
                <p className="font-mono">{reference}</p>
              </div>
              <div>
                <p className="text-xs font-semibold text-muted-foreground">
                  Private access key — shown once
                </p>
                <p className="break-all rounded bg-muted p-3 font-mono text-xs">{accessToken}</p>
                <p className="text-xs text-muted-foreground">
                  Store this key securely. It grants access to this ticket only.
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(accessToken);
                      toast.success("Private access key copied.");
                    } catch {
                      toast.error(
                        "Clipboard access is unavailable. Select and copy the key manually.",
                      );
                    }
                  }}
                >
                  Copy private access key
                </Button>
              </div>
              <Button asChild>
                <Link to="/support/track">Track this ticket</Link>
              </Button>
            </div>
          )}
          <Button asChild className="mt-6">
            <Link to="/support">Return to support</Link>
          </Button>
        </section>
      </main>
    </SiteLayout>
  );
}
