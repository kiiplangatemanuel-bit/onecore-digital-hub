import { useEffect, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError, getAccessToken } from "@/lib/api";

export const Route = createFileRoute("/superadmin-developer-access")({
  component: DeveloperAccessAdministration,
});

type Item = {
  id: number;
  organization_id: number;
  organization_name: string;
  organization_slug: string;
  requestor_email: string;
  status: string;
  requested_scopes: string[];
  requested_environment: string;
  business_justification: string;
  review_reason: string;
  created_at: string;
};

function DeveloperAccessAdministration() {
  const [token, setToken] = useState<string | null>(null);
  const [reason, setReason] = useState(
    "Approved after review of the organization's integration requirements.",
  );
  const [days, setDays] = useState("365");
  const [notice, setNotice] = useState("");
  const qc = useQueryClient();
  useEffect(() => setToken(getAccessToken()), []);
  const permissions = useQuery({
    queryKey: ["developer-access-admin-permissions"],
    queryFn: () => apiRequest<{ permissions: string[] }>("/admin/platform/permissions/me"),
    enabled: !!token,
    retry: false,
  });
  const grants = permissions.data?.permissions ?? [];
  const allowed = grants.includes("*") || grants.includes("developers.read");
  const canManage = grants.includes("*") || grants.includes("developers.manage");
  const requests = useQuery({
    queryKey: ["platform-developer-access-requests"],
    queryFn: () => apiRequest<Item[]>("/admin/platform/developer-access-requests"),
    enabled: !!token && !!allowed,
    retry: false,
  });
  const review = useMutation({
    mutationFn: ({
      id,
      decision,
    }: {
      id: number;
      decision: "approve" | "reject" | "suspend" | "revoke";
    }) =>
      apiRequest("/admin/platform/developer-access-requests/" + id + "/review", {
        method: "POST",
        body: { decision, reason, expires_in_days: Number(days) },
      }),
    onSuccess: () => {
      setNotice("Decision saved and audited.");
      void qc.invalidateQueries({ queryKey: ["platform-developer-access-requests"] });
    },
    onError: (error) => setNotice(describeApiError(error)),
  });
  if (!token)
    return (
      <main className="mx-auto max-w-5xl p-6">
        <h1 className="text-xl font-semibold">Developer API access approvals</h1>
        <p className="mt-2 text-sm">Sign in to the authorized Superadmin workspace.</p>
      </main>
    );
  if (permissions.isPending)
    return <main className="mx-auto max-w-5xl p-6">Checking platform permissions…</main>;
  if (permissions.isError || !allowed)
    return (
      <main className="mx-auto max-w-5xl p-6">
        <h1 className="text-xl font-semibold">Developer API access approvals</h1>
        <p role="alert" className="mt-3 text-sm text-destructive">
          The developers.read permission is required.
        </p>
      </main>
    );
  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      <div>
        <a href="/superadmin" className="text-sm text-primary underline">
          ← Superadmin
        </a>
        <h1 className="mt-3 text-2xl font-semibold">Developer API access approvals</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Review organization requests. Approval enables the developer module entitlement for a
          fixed period. It does not change membership or account verification.
        </p>
      </div>
      {canManage && (
        <section className="space-y-3 rounded-xl border bg-card p-4">
          <h2 className="font-semibold">Review controls</h2>
          <label className="block text-sm">
            Decision reason
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              minLength={3}
              maxLength={500}
              rows={2}
              className="mt-1 w-full rounded-md border bg-background p-2"
            />
          </label>
          <label className="block text-sm">
            Approval validity (days)
            <input
              type="number"
              min="1"
              max="730"
              value={days}
              onChange={(e) => setDays(e.target.value)}
              className="mt-1 h-10 w-40 rounded-md border bg-background px-3"
            />
          </label>
        </section>
      )}
      {notice && (
        <p role="status" className="text-sm">
          {notice}
        </p>
      )}
      {requests.isPending ? (
        <p>Loading requests…</p>
      ) : requests.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {describeApiError(requests.error)}
        </p>
      ) : !requests.data?.length ? (
        <p className="rounded-xl border p-5 text-sm text-muted-foreground">
          No developer access requests found.
        </p>
      ) : (
        <div className="space-y-4">
          {requests.data.map((item) => (
            <article key={item.id} className="space-y-3 rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="font-semibold">
                    {item.organization_name} ({item.organization_slug})
                  </h2>
                  <p className="text-sm text-muted-foreground">
                    Request #{item.id} · {item.requestor_email} ·{" "}
                    {new Date(item.created_at).toLocaleString()}
                  </p>
                </div>
                <span className="rounded-full border px-3 py-1 text-xs">{item.status}</span>
              </div>
              <p className="text-sm">
                <strong>Environment:</strong> {item.requested_environment}
              </p>
              <p className="text-sm">
                <strong>Scopes:</strong> {item.requested_scopes.join(", ")}
              </p>
              <p className="whitespace-pre-wrap text-sm">{item.business_justification}</p>
              {item.review_reason && (
                <p className="text-sm text-muted-foreground">
                  <strong>Review:</strong> {item.review_reason}
                </p>
              )}
              {canManage && (
                <div className="flex flex-wrap gap-2">
                  {item.status === "pending" ? (
                    <>
                      <Button
                        size="sm"
                        disabled={review.isPending || reason.trim().length < 3}
                        onClick={() => review.mutate({ id: item.id, decision: "approve" })}
                      >
                        Approve and enable
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={review.isPending || reason.trim().length < 3}
                        onClick={() => review.mutate({ id: item.id, decision: "reject" })}
                      >
                        Reject
                      </Button>
                    </>
                  ) : item.status === "approved" ? (
                    <>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={review.isPending || reason.trim().length < 3}
                        onClick={() => review.mutate({ id: item.id, decision: "suspend" })}
                      >
                        Suspend access
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={review.isPending || reason.trim().length < 3}
                        onClick={() => review.mutate({ id: item.id, decision: "revoke" })}
                      >
                        Revoke access
                      </Button>
                    </>
                  ) : null}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </main>
  );
}
