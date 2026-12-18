import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe, ShieldCheck, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError, getActiveOrganizationId } from "@/lib/api";
import { toast } from "sonner";

type OrganizationDomain = {
  id: number;
  hostname: string;
  status: string;
  tls_status: string;
  is_primary: boolean;
  verified_at: string | null;
  dns_record: { type: "TXT"; name: string; value: string };
};

export function OrganizationDomainPanel() {
  const organizationId = getActiveOrganizationId();
  const queryClient = useQueryClient();
  const [hostname, setHostname] = useState("");
  const queryKey = ["organization-domains", organizationId];
  const domains = useQuery({
    queryKey,
    queryFn: () => apiRequest<OrganizationDomain[]>("/domains"),
    enabled: Boolean(organizationId),
    retry: false,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey });

  const addDomain = useMutation({
    mutationFn: () => apiRequest<OrganizationDomain>("/domains", {
      method: "POST",
      body: { hostname: hostname.trim().toLowerCase() },
    }),
    onSuccess: () => {
      toast.success("Domain added. Publish the DNS verification record below.");
      setHostname("");
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const verifyDomain = useMutation({
    mutationFn: (id: number) => apiRequest("/domains/" + id + "/verify", { method: "POST" }),
    onSuccess: () => {
      toast.success("Domain ownership verified. OneCore must complete hosting attachment and HTTPS activation.");
      void refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const setPrimary = useMutation({
    mutationFn: (id: number) => apiRequest("/domains/" + id + "/primary", { method: "POST" }),
    onSuccess: () => { toast.success("Primary organisation domain updated."); void refresh(); },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const removeDomain = useMutation({
    mutationFn: (id: number) => apiRequest("/domains/" + id, { method: "DELETE" }),
    onSuccess: () => { toast.success("Domain removed from this organisation."); void refresh(); },
    onError: (error) => toast.error(describeApiError(error)),
  });

  return (
    <section className="rounded-2xl border border-border/80 bg-card p-5 shadow-elevated">
      <div className="flex items-start gap-3">
        <Globe className="mt-1 size-5 shrink-0 text-primary" />
        <div>
          <h2 className="text-lg font-semibold">Organisation domain and portal</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Connect your organisation-owned domain to your branded OneCore portal. Domain ownership
            must be verified before OneCore attaches hosting and enables secure HTTPS access.
          </p>
        </div>
      </div>
      <form className="mt-4 flex flex-col gap-2 sm:flex-row" onSubmit={(event) => {
        event.preventDefault();
        if (hostname.trim()) addDomain.mutate();
      }}>
        <input
          aria-label="Organisation domain"
          value={hostname}
          onChange={(event) => setHostname(event.target.value)}
          placeholder="portal.yourschool.ac.ke"
          className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3 text-sm font-mono"
        />
        <Button type="submit" disabled={!hostname.trim() || addDomain.isPending}>
          {addDomain.isPending ? "Adding…" : "Add domain"}
        </Button>
      </form>
      {domains.isPending ? (
        <p className="mt-4 text-sm text-muted-foreground">Loading organisation domains…</p>
      ) : domains.isError ? (
        <p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(domains.error)}</p>
      ) : !domains.data?.length ? (
        <p className="mt-4 rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          No custom domain has been connected yet. Add the domain supplied to OneCore during onboarding.
        </p>
      ) : (
        <div className="mt-4 space-y-3">
          {domains.data.map((domain) => (
            <article key={domain.id} className="rounded-xl border p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="break-all font-semibold">{domain.hostname}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {domain.status.replaceAll("_", " ")} · HTTPS {domain.tls_status.replaceAll("_", " ")}
                    {domain.is_primary ? " · Primary domain" : ""}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {domain.status === "pending_verification" && (
                    <Button type="button" size="sm" variant="outline" disabled={verifyDomain.isPending} onClick={() => verifyDomain.mutate(domain.id)}>
                      <ShieldCheck className="mr-1 size-4" /> Verify DNS
                    </Button>
                  )}
                  {domain.status === "active" && !domain.is_primary && (
                    <Button type="button" size="sm" variant="outline" disabled={setPrimary.isPending} onClick={() => setPrimary.mutate(domain.id)}>Make primary</Button>
                  )}
                  <Button type="button" size="sm" variant="ghost" disabled={removeDomain.isPending} onClick={() => {
                    if (window.confirm("Remove " + domain.hostname + " from this organisation?")) removeDomain.mutate(domain.id);
                  }}>
                    <Trash2 className="size-4" />
                    <span className="sr-only">Remove domain</span>
                  </Button>
                </div>
              </div>
              {domain.status !== "active" && (
                <div className="mt-3 rounded-lg bg-muted/50 p-3 text-xs">
                  <p className="font-semibold">Publish this DNS ownership record</p>
                  <dl className="mt-2 grid gap-2 sm:grid-cols-2">
                    <div><dt className="text-muted-foreground">Type</dt><dd className="font-mono">{domain.dns_record.type}</dd></div>
                    <div><dt className="text-muted-foreground">Name / host</dt><dd className="break-all font-mono">{domain.dns_record.name}</dd></div>
                    <div className="sm:col-span-2"><dt className="text-muted-foreground">Value</dt><dd className="break-all font-mono">{domain.dns_record.value}</dd></div>
                  </dl>
                  {domain.status === "verified" && (
                    <p className="mt-2 text-muted-foreground">Ownership is verified. OneCore must attach this domain to the production hosting project and activate it after the HTTPS certificate is ready.</p>
                  )}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
