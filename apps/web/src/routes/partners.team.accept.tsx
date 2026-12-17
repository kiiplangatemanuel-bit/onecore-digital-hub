import { useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { api, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/partners/team/accept")({
  head: () =>
    pageHead({
      title: "Accept partner team invitation",
      description: "Join a OneCore partner team.",
      path: "/partners/team/accept",
      noindex: true,
    }),
  component: AcceptPartnerInvitation,
});

function AcceptPartnerInvitation() {
  const [token, setToken] = useState("");
  const mutation = useMutation({ mutationFn: api.acceptOrganizationInvitation });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!getAccessToken()) {
      window.location.assign("/partners/login");
      return;
    }
    mutation.mutate(token.trim(), { onSuccess: () => window.location.assign("/partners/portal") });
  };
  return (
    <AuthShell
      title="Accept partner invitation"
      subtitle="Sign in using the email address invited by your partner manager, then enter the one-time invitation token."
      footer={
        <>
          Need a partner account?{" "}
          <a href="/partners/register" className="font-medium text-primary underline">
            Apply to become a partner
          </a>
        </>
      }
    >
      {mutation.isSuccess ? (
        <div role="status" className="rounded-xl border p-5 text-sm">
          <CheckCircle2 className="mb-2 size-6 text-success" />
          You have joined the partner team.{" "}
          <a href="/partners/portal" className="font-semibold text-primary underline">
            Open partner dashboard
          </a>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {mutation.isError && (
            <div
              role="alert"
              className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"
            >
              <AlertCircle className="size-4 shrink-0" />
              {describeApiError(mutation.error)}
            </div>
          )}
          {!getAccessToken() ? (
            <p className="text-sm text-muted-foreground">
              Sign in with the invited email address first, then return here to enter the token.{" "}
              <a className="font-semibold text-primary underline" href="/partners/login">
                Partner sign in
              </a>
            </p>
          ) : (
            <>
              <Field
                id="invitation-token"
                label="One-time invitation token"
                value={token}
                onChange={(event) => setToken(event.target.value)}
                required
              />
              <Button
                type="submit"
                className="w-full"
                disabled={!token.trim() || mutation.isPending}
              >
                {mutation.isPending ? "Accepting…" : "Accept invitation"}
              </Button>
            </>
          )}
        </form>
      )}
    </AuthShell>
  );
}
