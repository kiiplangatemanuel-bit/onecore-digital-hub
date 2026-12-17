import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

type Provider = {
  id: number;
  provider_key: string;
  name: string;
  category: string;
  description: string;
  capabilities: string[];
  status: string;
  is_available: boolean;
  certification_reference_present?: boolean;
};
type Assignment = { id: number; provider_key: string; provider_name: string; status: string };
type IntegrationInstance = {
  id: number;
  provider_key: string;
  provider_name: string;
  environment: string;
  status: string;
  last_verification_outcome: string;
  secret_manager_ref_configured: boolean;
};
type OrgIntegration = {
  id: number | null;
  provider_key: string;
  name: string;
  category: string;
  capabilities: string[];
  environment: string | null;
  status: string;
  config: Record<string, unknown>;
  secret_manager_ref_configured: boolean;
  credentials_configured: boolean;
  credential_entry_available: boolean;
};
const inputClass = "mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm";
const credentialFields: Record<string, string[]> = {
  mpesa_daraja: [
    "consumer_key",
    "consumer_secret",
    "shortcode",
    "passkey",
    "initiator_name",
    "security_credential",
  ],
  kra_etims: ["taxpayer_pin", "client_id", "client_secret", "device_serial", "cmc_key"],
  sha: ["facility_code", "client_id", "client_secret", "api_key"],
  bank_statement_api: [
    "client_id",
    "client_secret",
    "api_key",
    "signing_key",
    "client_certificate",
    "client_private_key",
    "account_number",
  ],
  card_terminal: ["merchant_id", "terminal_id", "api_key", "signing_key"],
  email_provider: ["api_key", "smtp_username", "smtp_password"],
  sms_provider: ["api_key", "sender_id"],
  whatsapp_cloud: ["access_token", "phone_number_id", "app_secret", "verify_token"],
  ai_provider: ["api_key", "organization_id"],
  s3_storage: ["access_key_id", "secret_access_key"],
};

export function IntegrationRegistryPanel({ canManage }: { canManage: boolean }) {
  const qc = useQueryClient();
  const [organizationId, setOrganizationId] = useState("");
  const [drafts, setDrafts] = useState<
    Record<string, { status: string; available: boolean; reference: string }>
  >({});
  const [evidence, setEvidence] = useState<
    Record<number, { reference: string; outcome: "passed" | "failed"; reason: string }>
  >({});
  const [providerDraft, setProviderDraft] = useState({
    provider_key: "",
    name: "",
    category: "banking",
    description: "",
    capabilities: "",
  });
  const catalog = useQuery({
    queryKey: ["integration-registry-catalog"],
    queryFn: () => apiRequest<Provider[]>("/admin/platform/integrations/catalog"),
    retry: false,
  });
  const health = useQuery({
    queryKey: ["integration-registry-health"],
    queryFn: () =>
      apiRequest<{
        providers: Array<{
          provider_key: string;
          catalogue_status: string;
          available: boolean;
          assigned_organizations: number;
          configured_organizations: number;
          sandbox_evidence: string;
          live_connectivity: string;
        }>;
        note: string;
      }>("/admin/platform/integrations/health"),
    enabled: canManage,
    retry: false,
  });
  const assignments = useQuery({
    queryKey: ["integration-registry-assignments", organizationId],
    queryFn: () =>
      apiRequest<Assignment[]>(
        "/admin/platform/integrations/assignments?organization_id=" +
          encodeURIComponent(organizationId),
      ),
    enabled: canManage && /^[1-9][0-9]*$/.test(organizationId),
    retry: false,
  });
  const instances = useQuery({
    queryKey: ["integration-registry-instances", organizationId],
    queryFn: () =>
      apiRequest<{ items: IntegrationInstance[] }>(
        "/admin/platform/integrations/instances?organization_id=" +
          encodeURIComponent(organizationId),
      ),
    enabled: canManage && /^[1-9][0-9]*$/.test(organizationId),
    retry: false,
  });
  const saveProvider = useMutation({
    mutationFn: (v: {
      provider_key: string;
      status: string;
      is_available: boolean;
      certification_reference: string;
    }) =>
      apiRequest("/admin/platform/integrations/catalog/" + encodeURIComponent(v.provider_key), {
        method: "PATCH",
        body: {
          status: v.status,
          is_available: v.is_available,
          certification_reference: v.certification_reference,
        },
      }),
    onSuccess: () => {
      toast.success("Provider governance updated");
      void qc.invalidateQueries({ queryKey: ["integration-registry-catalog"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const assign = useMutation({
    mutationFn: (v: { provider_key: string; status: "assigned" | "suspended" | "revoked" }) =>
      apiRequest(
        "/admin/platform/integrations/assignments/" +
          organizationId +
          "/" +
          encodeURIComponent(v.provider_key),
        { method: "PUT", body: { status: v.status } },
      ),
    onSuccess: () => {
      toast.success("Organization provider assignment updated");
      void qc.invalidateQueries({ queryKey: ["integration-registry-assignments", organizationId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const createProvider = useMutation({
    mutationFn: () =>
      apiRequest("/admin/platform/integrations/catalog", {
        method: "POST",
        body: {
          ...providerDraft,
          capabilities: providerDraft.capabilities
            .split(",")
            .map((x) => x.trim())
            .filter(Boolean),
        },
      }),
    onSuccess: () => {
      toast.success("Provider added as draft");
      setProviderDraft({
        provider_key: "",
        name: "",
        category: "banking",
        description: "",
        capabilities: "",
      });
      void qc.invalidateQueries({ queryKey: ["integration-registry-catalog"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const verifySandbox = useMutation({
    mutationFn: (v: { id: number; reference: string; outcome: "passed" | "failed" }) =>
      apiRequest("/admin/platform/integrations/instances/" + v.id + "/sandbox-verification", {
        method: "POST",
        body: {
          outcome: v.outcome,
          evidence_reference: v.reference,
          summary: "Reviewed sandbox evidence recorded by Superadmin",
        },
      }),
    onSuccess: () => {
      toast.success("Sandbox evidence recorded");
      void qc.invalidateQueries({ queryKey: ["integration-registry-instances", organizationId] });
      void qc.invalidateQueries({ queryKey: ["workspace-integrations"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const approveProduction = useMutation({
    mutationFn: (v: { id: number; reference: string; reason: string }) =>
      apiRequest("/admin/platform/integrations/instances/" + v.id + "/production-approval", {
        method: "POST",
        body: { evidence_reference: v.reference, reason: v.reason },
      }),
    onSuccess: () => {
      toast.success("Production activation approved");
      void qc.invalidateQueries({ queryKey: ["integration-registry-instances", organizationId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  return (
    <section className="space-y-5">
      {canManage && (
        <div className="rounded-xl border bg-card p-5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Provider health overview</h2>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void health.refetch()}
              disabled={health.isFetching}
            >
              Refresh health
            </Button>
          </div>
          {health.isError ? (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {describeApiError(health.error)}
            </p>
          ) : (
            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {health.data?.providers.map((p) => (
                <div key={p.provider_key} className="rounded-lg border p-3">
                  <p className="font-medium">{p.provider_key}</p>
                  <p className="text-xs text-muted-foreground">
                    Catalogue: {p.catalogue_status} · Assigned orgs: {p.assigned_organizations} ·
                    Configured: {p.configured_organizations}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Sandbox evidence: {p.sandbox_evidence} · Live connection: {p.live_connectivity}
                  </p>
                </div>
              ))}
            </div>
          )}
          <p className="mt-3 text-xs text-muted-foreground">
            {health.data?.note ??
              "Recorded lifecycle evidence only; no automatic network probe is implied."}
          </p>
        </div>
      )}
      <div className="rounded-xl border bg-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Governed provider catalogue</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Catalogue entries are not live connections. Certification requires evidence;
              availability controls organization assignment.
            </p>
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => void catalog.refetch()}
            disabled={catalog.isFetching}
          >
            Refresh catalogue
          </Button>
        </div>
        {catalog.isPending ? (
          <p className="mt-4 text-sm text-muted-foreground">Loading provider catalogue…</p>
        ) : catalog.isError ? (
          <p role="alert" className="mt-4 text-sm text-destructive">
            {describeApiError(catalog.error)}
          </p>
        ) : (
          <div className="mt-4 grid gap-3 lg:grid-cols-2">
            {catalog.data?.map((p) => {
              const d = drafts[p.provider_key] ?? {
                status: p.status,
                available: p.is_available,
                reference: "",
              };
              return (
                <article key={p.provider_key} className="rounded-lg border p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="font-semibold">{p.name}</h3>
                      <p className="text-xs text-muted-foreground">
                        {p.provider_key} · {p.category}
                      </p>
                    </div>
                    <span className="rounded-full border px-2 py-1 text-xs capitalize">
                      {p.status}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">{p.description}</p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    Capabilities: {(p.capabilities ?? []).join(", ") || "Not specified"} ·{" "}
                    {p.certification_reference_present
                      ? "Evidence recorded"
                      : "No evidence recorded"}
                  </p>
                  {canManage && (
                    <div className="mt-3 grid gap-2 sm:grid-cols-2">
                      <label className="text-xs">
                        Governance status
                        <select
                          className={inputClass}
                          value={d.status}
                          onChange={(e) =>
                            setDrafts((v) => ({
                              ...v,
                              [p.provider_key]: { ...d, status: e.target.value },
                            }))
                          }
                        >
                          <option value="draft">Draft</option>
                          <option value="sandbox">Sandbox</option>
                          <option value="certified">Certified</option>
                          <option value="active">Active</option>
                          <option value="deprecated">Deprecated</option>
                          <option value="disabled">Disabled</option>
                        </select>
                      </label>
                      <label className="flex items-center gap-2 self-end pb-2 text-sm">
                        <input
                          type="checkbox"
                          checked={d.available}
                          onChange={(e) =>
                            setDrafts((v) => ({
                              ...v,
                              [p.provider_key]: { ...d, available: e.target.checked },
                            }))
                          }
                        />{" "}
                        Available for assignment
                      </label>
                      <label className="text-xs sm:col-span-2">
                        Certification evidence reference
                        <input
                          className={inputClass}
                          value={d.reference}
                          placeholder="Certificate or verification record reference"
                          onChange={(e) =>
                            setDrafts((v) => ({
                              ...v,
                              [p.provider_key]: { ...d, reference: e.target.value },
                            }))
                          }
                        />
                      </label>
                      <Button
                        size="sm"
                        className="sm:col-span-2"
                        disabled={saveProvider.isPending}
                        onClick={() =>
                          saveProvider.mutate({
                            provider_key: p.provider_key,
                            status: d.status,
                            is_available: d.available,
                            certification_reference: d.reference,
                          })
                        }
                      >
                        Save governance
                      </Button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </div>
      <div className="rounded-xl border bg-card p-5">
        <h2 className="text-lg font-semibold">Organization provider assignments</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Only sandbox-enabled or certified providers can be assigned.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            className={inputClass + " max-w-xs"}
            inputMode="numeric"
            value={organizationId}
            onChange={(e) => setOrganizationId(e.target.value.replace(/[^0-9]/g, ""))}
            placeholder="Organization ID"
          />
          <Button
            variant="outline"
            onClick={() => void assignments.refetch()}
            disabled={!organizationId || assignments.isFetching}
          >
            Load assignments
          </Button>
        </div>
        {assignments.isError && (
          <p role="alert" className="mt-3 text-sm text-destructive">
            {describeApiError(assignments.error)}
          </p>
        )}
        {assignments.data && (
          <div className="mt-3 space-y-2">
            {assignments.data.map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
              >
                <div>
                  <p className="font-medium">{a.provider_name}</p>
                  <p className="text-xs text-muted-foreground">
                    {a.provider_key} · {a.status}
                  </p>
                </div>
                {canManage && (
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={assign.isPending}
                      onClick={() =>
                        assign.mutate({
                          provider_key: a.provider_key,
                          status: a.status === "assigned" ? "suspended" : "assigned",
                        })
                      }
                    >
                      {a.status === "assigned" ? "Suspend" : "Reassign"}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={assign.isPending}
                      onClick={() =>
                        assign.mutate({ provider_key: a.provider_key, status: "revoked" })
                      }
                    >
                      Revoke
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
        {canManage && catalog.data && (
          <div className="mt-4 border-t pt-4">
            <h3 className="text-sm font-semibold">Assign an eligible provider</h3>
            <div className="mt-2 flex flex-wrap gap-2">
              <select
                id="integration-provider-assignment"
                className={inputClass + " max-w-sm"}
                defaultValue=""
              >
                <option value="" disabled>
                  Select eligible provider
                </option>
                {catalog.data
                  .filter(
                    (p) => p.is_available && ["sandbox", "certified", "active"].includes(p.status),
                  )
                  .map((p) => (
                    <option key={p.provider_key} value={p.provider_key}>
                      {p.name}
                    </option>
                  ))}
              </select>
              <Button
                size="sm"
                disabled={!organizationId || assign.isPending}
                onClick={() => {
                  const el = document.getElementById(
                    "integration-provider-assignment",
                  ) as HTMLSelectElement | null;
                  if (el?.value) assign.mutate({ provider_key: el.value, status: "assigned" });
                }}
              >
                Assign provider
              </Button>
            </div>
          </div>
        )}
      </div>
      {canManage && (
        <div className="rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">Add provider to catalogue</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            New providers start as unavailable drafts. Sandbox enablement and production
            certification remain separate governance decisions.
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <label className="text-xs">
              Provider key
              <input
                className={inputClass}
                value={providerDraft.provider_key}
                placeholder="bank_statement_api"
                onChange={(e) => setProviderDraft((v) => ({ ...v, provider_key: e.target.value }))}
              />
            </label>
            <label className="text-xs">
              Display name
              <input
                className={inputClass}
                value={providerDraft.name}
                placeholder="Generic bank integration"
                onChange={(e) => setProviderDraft((v) => ({ ...v, name: e.target.value }))}
              />
            </label>
            <label className="text-xs">
              Category
              <input
                className={inputClass}
                value={providerDraft.category}
                onChange={(e) => setProviderDraft((v) => ({ ...v, category: e.target.value }))}
              />
            </label>
            <label className="text-xs">
              Capabilities
              <input
                className={inputClass}
                value={providerDraft.capabilities}
                placeholder="statement_import,reconciliation"
                onChange={(e) => setProviderDraft((v) => ({ ...v, capabilities: e.target.value }))}
              />
            </label>
            <label className="text-xs sm:col-span-2">
              Description
              <input
                className={inputClass}
                value={providerDraft.description}
                onChange={(e) => setProviderDraft((v) => ({ ...v, description: e.target.value }))}
              />
            </label>
            <Button
              size="sm"
              disabled={
                createProvider.isPending || !providerDraft.provider_key || !providerDraft.name
              }
              onClick={() => createProvider.mutate()}
            >
              Create draft provider
            </Button>
          </div>
        </div>
      )}
      {canManage && organizationId && (
        <div className="rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">
            Integration verification and production approvals
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Record reviewed evidence references. This does not run a provider network probe.
          </p>
          {instances.isError && (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {describeApiError(instances.error)}
            </p>
          )}
          {instances.data?.items.map((item) => {
            const d = evidence[item.id] ?? {
              reference: "",
              outcome: "passed" as const,
              reason: "Reviewed provider production acceptance",
            };
            return (
              <article key={item.id} className="mt-3 rounded-lg border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium">{item.provider_name}</p>
                    <p className="text-xs text-muted-foreground">
                      #{item.id} · {item.environment} · {item.status} · sandbox evidence:{" "}
                      {item.last_verification_outcome}
                    </p>
                  </div>
                  <span className="text-xs text-muted-foreground">
                    Secret reference:{" "}
                    {item.secret_manager_ref_configured ? "Configured" : "Missing"}
                  </span>
                </div>
                <div className="mt-3 grid gap-2 sm:grid-cols-3">
                  <label className="text-xs sm:col-span-2">
                    Evidence reference
                    <input
                      className={inputClass}
                      value={d.reference}
                      placeholder="Ticket, vendor test report or approval record"
                      onChange={(e) =>
                        setEvidence((v) => ({
                          ...v,
                          [item.id]: { ...d, reference: e.target.value },
                        }))
                      }
                    />
                  </label>
                  {item.environment === "sandbox" && (
                    <label className="text-xs">
                      Sandbox outcome
                      <select
                        className={inputClass}
                        value={d.outcome}
                        onChange={(e) =>
                          setEvidence((v) => ({
                            ...v,
                            [item.id]: { ...d, outcome: e.target.value as "passed" | "failed" },
                          }))
                        }
                      >
                        <option value="passed">Passed</option>
                        <option value="failed">Failed</option>
                      </select>
                    </label>
                  )}
                </div>
                {item.environment === "sandbox" && (
                  <Button
                    className="mt-2"
                    size="sm"
                    variant="outline"
                    disabled={verifySandbox.isPending || d.reference.trim().length < 5}
                    onClick={() =>
                      verifySandbox.mutate({
                        id: item.id,
                        reference: d.reference,
                        outcome: d.outcome,
                      })
                    }
                  >
                    Record sandbox evidence
                  </Button>
                )}
                {item.status === "production_requested" && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <input
                      className={inputClass + " max-w-sm"}
                      value={d.reason}
                      onChange={(e) =>
                        setEvidence((v) => ({ ...v, [item.id]: { ...d, reason: e.target.value } }))
                      }
                      aria-label="Production approval reason"
                    />
                    <Button
                      size="sm"
                      disabled={
                        approveProduction.isPending ||
                        d.reference.trim().length < 5 ||
                        d.reason.trim().length < 5
                      }
                      onClick={() =>
                        approveProduction.mutate({
                          id: item.id,
                          reference: d.reference,
                          reason: d.reason,
                        })
                      }
                    >
                      Approve production
                    </Button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

export function OrganizationIntegrationsPanel() {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<
    Record<
      string,
      {
        reference: string;
        configValue: string;
        bankName: string;
        bankCountry: string;
        statementFormat: string;
        connectionMode: string;
        authType: string;
        baseUrl: string;
        adapterKey: string;
        tokenUrl: string;
        accountsUrl: string;
        transactionsUrl: string;
        statementUrl: string;
        statementRequest: string;
        responseMapping: string;
        callbackUrl: string;
        environment: string;
        transactionType: string;
        tillNumber: string;
        b2cResultUrl: string;
        b2cTimeoutUrl: string;
        credentials: Record<string, string>;
      }
    >
  >({});
  const [eventsIntegrationId, setEventsIntegrationId] = useState<number | null>(null);
  const integrations = useQuery({
    queryKey: ["workspace-integrations"],
    queryFn: () => apiRequest<OrgIntegration[]>("/workspace/integrations"),
    retry: false,
  });
  const events = useQuery({
    queryKey: ["workspace-integration-events", eventsIntegrationId],
    queryFn: () =>
      apiRequest<
        Array<{ environment: string; outcome: string; summary: string; created_at: string }>
      >("/workspace/integrations/" + eventsIntegrationId + "/events"),
    enabled: eventsIntegrationId !== null,
    retry: false,
  });
  const save = useMutation({
    mutationFn: (v: {
      provider_key: string;
      secret_manager_ref: string;
      config: Record<string, string>;
      credentials?: Record<string, string>;
    }) =>
      apiRequest("/workspace/integrations", {
        method: "POST",
        body: {
          provider_key: v.provider_key,
          environment: "sandbox",
          secret_manager_ref: v.secret_manager_ref,
          config: v.config,
          ...(v.credentials ? { credentials: v.credentials } : {}),
        },
      }),
    onSuccess: (_data, v) => {
      toast.success("Sandbox integration configuration saved");
      setDraft((current) => {
        const previous = current[v.provider_key];
        return previous
          ? { ...current, [v.provider_key]: { ...previous, credentials: {} } }
          : current;
      });
      void qc.invalidateQueries({ queryKey: ["workspace-integrations"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const requestProduction = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/workspace/integrations/" + id + "/production-request", { method: "POST" }),
    onSuccess: () => {
      toast.success("Production approval requested");
      void qc.invalidateQueries({ queryKey: ["workspace-integrations"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  return (
    <section id="integrations" className="scroll-mt-24 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Integrations</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Configure providers assigned to this organization. Company credentials are encrypted by
            the API and never shown again after saving.
          </p>
        </div>
        <Button
          size="sm"
          variant="outline"
          onClick={() => void integrations.refetch()}
          disabled={integrations.isFetching}
        >
          Refresh
        </Button>
      </div>
      {integrations.isPending ? (
        <p className="mt-4 text-sm text-muted-foreground">Loading assigned integrations…</p>
      ) : integrations.isError ? (
        <p role="alert" className="mt-4 text-sm text-destructive">
          {describeApiError(integrations.error)}
        </p>
      ) : !integrations.data?.length ? (
        <p className="mt-4 rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          No integrations have been assigned to this organization yet. Ask your platform
          administrator to enable the required provider.
        </p>
      ) : (
        <div className="mt-4 grid gap-3 lg:grid-cols-2">
          {integrations.data.map((item) => {
            const d = draft[item.provider_key] ?? {
              reference: "",
              configValue: "",
              bankName: "",
              bankCountry: "KE",
              statementFormat: "camt053",
              connectionMode: "statement_file",
              authType: "oauth2_client_credentials",
              baseUrl: "",
              adapterKey: "",
              tokenUrl: "",
              accountsUrl: "",
              transactionsUrl: "",
              statementUrl: "",
              statementRequest: "",
              responseMapping: "",
              callbackUrl: "",
              environment: "sandbox",
              transactionType: "CustomerPayBillOnline",
              tillNumber: "",
              b2cResultUrl: "",
              b2cTimeoutUrl: "",
              credentials: {},
            };
            const fields = credentialFields[item.provider_key] ?? [
              "api_key",
              "client_id",
              "client_secret",
            ];
            return (
              <article key={item.provider_key} className="rounded-lg border p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-semibold">{item.name}</h3>
                    <p className="text-xs text-muted-foreground">
                      {item.provider_key} · {item.category}
                    </p>
                  </div>
                  <span className="rounded-full border px-2 py-1 text-xs capitalize">
                    {item.status.replaceAll("_", " ")}
                  </span>
                </div>
                <p className="mt-2 text-xs text-muted-foreground">
                  Environment: {item.environment ?? "Not configured"} · Encrypted credentials:{" "}
                  {item.credentials_configured ? "Saved" : "Awaiting company variables"} ·
                  Credential storage:{" "}
                  {item.credential_entry_available
                    ? "Ready"
                    : "Waiting for platform encryption key"}{" "}
                  · Secret reference:{" "}
                  {item.secret_manager_ref_configured ? "Configured" : "Not configured"} · Sandbox
                  evidence: {item.status === "verified" ? "Passed (reviewed)" : "Not recorded"} ·
                  Live connection: not asserted
                </p>
                <div className="mt-3 space-y-2">
                  <div className="rounded-lg border p-3">
                    <p className="text-sm font-medium">Company credentials</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Enter the provider variables supplied by your bank, KRA, SHA or other
                      provider. Values are encrypted before storage and never returned to the
                      browser. Leave fields blank until the provider gives you the credentials.
                      Credential entry becomes available after the platform encryption key is
                      configured.
                    </p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {fields.map((key) => (
                        <label key={key} className="block text-xs">
                          {key.replaceAll("_", " ")}
                          <input
                            type="password"
                            autoComplete="new-password"
                            className={inputClass}
                            value={d.credentials[key] ?? ""}
                            placeholder="Awaiting provider credentials"
                            onChange={(e) =>
                              setDraft((v) => ({
                                ...v,
                                [item.provider_key]: {
                                  ...d,
                                  credentials: { ...d.credentials, [key]: e.target.value },
                                },
                              }))
                            }
                          />
                        </label>
                      ))}
                    </div>
                  </div>
                  <label className="block text-xs">
                    External secret-manager reference (optional)
                    <input
                      className={inputClass}
                      value={d.reference}
                      placeholder="vault://organization/provider"
                      onChange={(e) =>
                        setDraft((v) => ({
                          ...v,
                          [item.provider_key]: { ...d, reference: e.target.value },
                        }))
                      }
                    />
                  </label>
                  <label className="block text-xs">
                    Non-secret configuration value
                    <input
                      className={inputClass}
                      value={d.configValue}
                      placeholder="e.g. account reference or sender ID"
                      onChange={(e) =>
                        setDraft((v) => ({
                          ...v,
                          [item.provider_key]: { ...d, configValue: e.target.value },
                        }))
                      }
                    />
                  </label>
                  {["mpesa_daraja", "kra_etims", "sha", "bank_statement_api"].includes(
                    item.provider_key,
                  ) && (
                    <div className="grid gap-2 rounded-lg bg-muted/30 p-3 sm:grid-cols-2">
                      {(item.provider_key === "mpesa_daraja" ||
                        item.provider_key === "kra_etims" ||
                        item.provider_key === "sha") && (
                        <label className="text-xs">
                          Official provider HTTPS base URL
                          <input
                            className={inputClass}
                            value={d.baseUrl}
                            placeholder={
                              item.provider_key === "mpesa_daraja"
                                ? "https://sandbox.safaricom.co.ke"
                                : item.provider_key === "kra_etims"
                                  ? "https://etims-api-sbx.kra.go.ke/etims-api"
                                  : item.provider_key === "sha"
                                    ? "https://uat.dha.go.ke"
                                    : "Bank-issued API base URL"
                            }
                            onChange={(e) =>
                              setDraft((v) => ({
                                ...v,
                                [item.provider_key]: { ...d, baseUrl: e.target.value },
                              }))
                            }
                          />
                        </label>
                      )}
                      {item.provider_key === "mpesa_daraja" && (
                        <>
                          <label className="text-xs">
                            Public HTTPS callback base URL
                            <input
                              className={inputClass}
                              value={d.callbackUrl}
                              placeholder="https://your-domain/api/v1/integrations/mpesa/callbacks"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, callbackUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Transaction type
                            <select
                              className={inputClass}
                              value={d.transactionType}
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, transactionType: e.target.value },
                                }))
                              }
                            >
                              <option value="CustomerPayBillOnline">PayBill</option>
                              <option value="CustomerBuyGoodsOnline">Buy Goods</option>
                            </select>
                          </label>
                          {d.transactionType === "CustomerBuyGoodsOnline" && (
                            <label className="text-xs">
                              Company till number
                              <input
                                className={inputClass}
                                value={d.tillNumber}
                                onChange={(e) =>
                                  setDraft((v) => ({
                                    ...v,
                                    [item.provider_key]: { ...d, tillNumber: e.target.value },
                                  }))
                                }
                              />
                            </label>
                          )}
                          <label className="text-xs">
                            B2C result callback URL (optional)
                            <input
                              className={inputClass}
                              value={d.b2cResultUrl}
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, b2cResultUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            B2C timeout callback URL (optional)
                            <input
                              className={inputClass}
                              value={d.b2cTimeoutUrl}
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, b2cTimeoutUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                        </>
                      )}
                      {item.provider_key === "kra_etims" && (
                        <label className="text-xs">
                          eTIMS environment
                          <select
                            className={inputClass}
                            value={d.environment}
                            onChange={(e) =>
                              setDraft((v) => ({
                                ...v,
                                [item.provider_key]: { ...d, environment: e.target.value },
                              }))
                            }
                          >
                            <option value="sandbox">KRA Sandbox</option>
                            <option value="production">
                              Production (blocked pending approval)
                            </option>
                          </select>
                        </label>
                      )}
                      {item.provider_key === "cooperative_bank" && (
                        <>
                          <label className="text-xs">
                            Bank-issued token URL
                            <input
                              className={inputClass}
                              value={d.tokenUrl}
                              placeholder="Supplied in bank API onboarding pack"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, tokenUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Bank-issued statement endpoint
                            <input
                              className={inputClass}
                              value={d.statementUrl}
                              placeholder="Supplied in bank API onboarding pack"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, statementUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                        </>
                      )}
                    </div>
                  )}
                  {item.provider_key === "bank_statement_api" && (
                    <div className="grid gap-2 rounded-lg bg-muted/30 p-3 sm:grid-cols-2">
                      <label className="text-xs">
                        Bank name
                        <input
                          className={inputClass}
                          value={d.bankName}
                          placeholder="Your bank name"
                          onChange={(e) =>
                            setDraft((v) => ({
                              ...v,
                              [item.provider_key]: { ...d, bankName: e.target.value },
                            }))
                          }
                        />
                      </label>
                      <label className="text-xs">
                        Country code
                        <input
                          className={inputClass}
                          value={d.bankCountry}
                          placeholder="KE"
                          onChange={(e) =>
                            setDraft((v) => ({
                              ...v,
                              [item.provider_key]: {
                                ...d,
                                bankCountry: e.target.value.toUpperCase(),
                              },
                            }))
                          }
                        />
                      </label>
                      <label className="text-xs">
                        Statement format
                        <select
                          className={inputClass}
                          value={d.statementFormat}
                          onChange={(e) =>
                            setDraft((v) => ({
                              ...v,
                              [item.provider_key]: { ...d, statementFormat: e.target.value },
                            }))
                          }
                        >
                          <option value="csv">CSV</option>
                          <option value="mt940">MT940</option>
                          <option value="camt052">ISO 20022 CAMT.052</option>
                          <option value="camt053">ISO 20022 CAMT.053</option>
                          <option value="camt054">ISO 20022 CAMT.054</option>
                          <option value="json">Bank JSON API</option>
                        </select>
                      </label>
                      <label className="text-xs">
                        Connection mode
                        <select
                          className={inputClass}
                          value={d.connectionMode}
                          onChange={(e) =>
                            setDraft((v) => ({
                              ...v,
                              [item.provider_key]: { ...d, connectionMode: e.target.value },
                            }))
                          }
                        >
                          <option value="statement_file">Statement file import</option>
                          <option value="api">Bank API adapter</option>
                        </select>
                      </label>
                      {d.connectionMode === "api" && (
                        <>
                          <label className="text-xs">
                            HTTPS bank API base URL
                            <input
                              className={inputClass}
                              value={d.baseUrl}
                              placeholder="https://bank-api.example"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, baseUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Authentication type
                            <select
                              className={inputClass}
                              value={d.authType}
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, authType: e.target.value },
                                }))
                              }
                            >
                              <option value="oauth2_client_credentials">
                                OAuth 2.0 client credentials
                              </option>
                              <option value="api_key">API key</option>
                              <option value="mutual_tls">Mutual TLS</option>
                              <option value="signed_request">Signed request</option>
                              <option value="bank_defined">Bank-defined contract</option>
                            </select>
                          </label>
                          <label className="text-xs">
                            Registered adapter key
                            <input
                              className={inputClass}
                              value={d.adapterKey}
                              placeholder="Verified bank adapter key"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, adapterKey: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Token endpoint
                            <input
                              className={inputClass}
                              value={d.tokenUrl}
                              placeholder="Bank-issued token endpoint"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, tokenUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Accounts endpoint
                            <input
                              className={inputClass}
                              value={d.accountsUrl}
                              placeholder="Bank-issued accounts endpoint"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, accountsUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Transactions endpoint
                            <input
                              className={inputClass}
                              value={d.transactionsUrl}
                              placeholder="Bank-issued transactions endpoint"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, transactionsUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          <label className="text-xs">
                            Statements endpoint
                            <input
                              className={inputClass}
                              value={d.statementUrl}
                              placeholder="Bank-issued statements endpoint"
                              onChange={(e) =>
                                setDraft((v) => ({
                                  ...v,
                                  [item.provider_key]: { ...d, statementUrl: e.target.value },
                                }))
                              }
                            />
                          </label>
                          {["stanbic_ke_mini_statement_v1", "kcb_buni_ke_statement_v1"].includes(
                            d.adapterKey,
                          ) && (
                            <>
                              <label className="text-xs sm:col-span-2">
                                Stanbic request JSON from the subscribed API specification
                                <textarea
                                  className="mt-1 min-h-24 w-full rounded-md border bg-background p-2 font-mono text-xs"
                                  value={d.statementRequest}
                                  onChange={(e) =>
                                    setDraft((v) => ({
                                      ...v,
                                      [item.provider_key]: {
                                        ...d,
                                        statementRequest: e.target.value,
                                      },
                                    }))
                                  }
                                />
                              </label>
                              <label className="text-xs sm:col-span-2">
                                Response field mapping JSON
                                <textarea
                                  className="mt-1 min-h-24 w-full rounded-md border bg-background p-2 font-mono text-xs"
                                  value={d.responseMapping}
                                  placeholder='{"transaction_date":"bookingDate","description":"narrative","reference":"transactionReference","amount":"signedAmount"}'
                                  onChange={(e) =>
                                    setDraft((v) => ({
                                      ...v,
                                      [item.provider_key]: {
                                        ...d,
                                        responseMapping: e.target.value,
                                      },
                                    }))
                                  }
                                />
                              </label>
                            </>
                          )}
                        </>
                      )}
                    </div>
                  )}
                  <Button
                    size="sm"
                    disabled={save.isPending}
                    onClick={() => {
                      const credentials = Object.fromEntries(
                        Object.entries(d.credentials).filter(
                          ([, value]) => value.trim().length > 0,
                        ),
                      );
                      save.mutate({
                        provider_key: item.provider_key,
                        secret_manager_ref: d.reference,
                        config:
                          item.provider_key === "bank_statement_api"
                            ? {
                                bank_name: d.bankName,
                                country: d.bankCountry,
                                statement_format: d.statementFormat,
                                connection_mode: d.connectionMode,
                                ...(d.connectionMode === "api"
                                  ? {
                                      base_url: d.baseUrl,
                                      auth_type: d.authType,
                                      adapter_key: d.adapterKey,
                                      token_url: d.tokenUrl,
                                      accounts_url: d.accountsUrl,
                                      transactions_url: d.transactionsUrl,
                                      statement_url: d.statementUrl,
                                      ...(d.adapterKey === "stanbic_ke_mini_statement_v1"
                                        ? {
                                            statement_request: JSON.parse(
                                              d.statementRequest || "{}",
                                            ),
                                            response_mapping: JSON.parse(d.responseMapping || "{}"),
                                          }
                                        : {}),
                                    }
                                  : {}),
                              }
                            : item.provider_key === "mpesa_daraja"
                              ? {
                                  base_url: d.baseUrl,
                                  callback_url: d.callbackUrl,
                                  transaction_type: d.transactionType,
                                  till_number: d.tillNumber,
                                  b2c_result_url: d.b2cResultUrl,
                                  b2c_timeout_url: d.b2cTimeoutUrl,
                                }
                              : item.provider_key === "kra_etims"
                                ? { base_url: d.baseUrl, environment: d.environment }
                                : item.provider_key === "sha"
                                  ? { base_url: d.baseUrl || "https://uat.dha.go.ke" }
                                  : item.provider_key === "cooperative_bank"
                                    ? {
                                        base_url: d.baseUrl,
                                        token_url: d.tokenUrl,
                                        statement_url: d.statementUrl,
                                      }
                                    : d.configValue
                                      ? { account_reference: d.configValue }
                                      : {},
                        ...(Object.keys(credentials).length ? { credentials } : {}),
                      });
                    }}
                  >
                    Save sandbox configuration
                  </Button>
                  {item.id && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        setEventsIntegrationId(eventsIntegrationId === item.id ? null : item.id)
                      }
                    >
                      {" "}
                      {eventsIntegrationId === item.id ? "Hide" : "View"} verification history
                    </Button>
                  )}
                  {item.id && item.status === "verified" && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={requestProduction.isPending}
                      onClick={() => requestProduction.mutate(item.id!)}
                    >
                      Request production approval
                    </Button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
      <p className="mt-4 rounded-lg bg-muted/40 p-3 text-xs text-muted-foreground">
        Saving configuration does not test connectivity, certify a provider or activate production
        payments. Production activation remains blocked pending approval and provider-specific
        verification. Webhook delivery history and retries are available in{" "}
        <a href="/app/developer" className="font-semibold underline">
          Developer Webhooks
        </a>
        .
      </p>
      {eventsIntegrationId !== null && (
        <div className="mt-4 rounded-lg border p-4">
          <h3 className="font-semibold">Verification history</h3>
          {events.isPending ? (
            <p className="mt-2 text-sm text-muted-foreground">Loading event history…</p>
          ) : events.isError ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              {describeApiError(events.error)}
            </p>
          ) : !events.data?.length ? (
            <p className="mt-2 text-sm text-muted-foreground">
              No verification evidence has been recorded.
            </p>
          ) : (
            <div className="mt-2 space-y-2">
              {events.data.map((event, index) => (
                <div key={index} className="rounded-md bg-muted/30 p-3">
                  <p className="text-sm font-medium">
                    {event.environment} · {event.outcome}
                  </p>
                  <p className="text-xs text-muted-foreground">{event.created_at}</p>
                  <p className="mt-1 text-sm">{event.summary}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
