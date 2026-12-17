import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

const fieldClass = "mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm";
const boxClass = "mt-1 min-h-28 w-full rounded-md border bg-background p-3 font-mono text-xs";

type CredentialStatus = {
  provider_key: string;
  environment: string;
  enabled: boolean;
  configured: boolean;
};
type Brand = {
  display_name: string;
  logo_url: string;
  primary_color: string;
  support_email: string;
  support_phone: string;
  sender_name: string;
  sender_email: string;
  website_url: string;
};
type Template = {
  id: number;
  channel: string;
  template_key: string;
  version: number;
  name: string;
  subject: string;
  body: string;
  status: string;
  variables: string[];
};

export function PlatformSharedCredentialsPanel() {
  const qc = useQueryClient();
  const [provider, setProvider] = useState("email_provider");
  const [environment, setEnvironment] = useState("production");
  const [enabled, setEnabled] = useState(false);
  const [credentials, setCredentials] = useState('{\n  "api_key": ""\n}');
  const rows = useQuery({
    queryKey: ["platform-shared-provider-credentials"],
    queryFn: () => apiRequest<CredentialStatus[]>("/admin/platform/integrations/credentials"),
    retry: false,
  });
  const testConnection = useMutation({
    mutationFn: () =>
      apiRequest<{ connection: string; http_status: number }>(
        "/admin/platform/integrations/credentials/" + encodeURIComponent(provider) + "/test",
        { method: "POST" },
      ),
    onSuccess: (r) => toast.success("Provider connection succeeded (HTTP " + r.http_status + ")"),
    onError: (e) => toast.error("Provider connection failed: " + describeApiError(e)),
  });
  const save = useMutation({
    mutationFn: () => {
      let parsed: Record<string, string>;
      try {
        parsed = JSON.parse(credentials);
      } catch {
        throw new Error("Credentials must be valid JSON");
      }
      return apiRequest(
        "/admin/platform/integrations/credentials/" + encodeURIComponent(provider),
        { method: "PUT", body: { environment, enabled, credentials: parsed } },
      );
    },
    onSuccess: () => {
      toast.success("Provider credentials saved encrypted");
      setCredentials('{\n  "api_key": ""\n}');
      void qc.invalidateQueries({ queryKey: ["platform-shared-provider-credentials"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  return (
    <section className="space-y-4 rounded-xl border bg-card p-5">
      <div>
        <h2 className="text-lg font-semibold">Shared platform providers</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Configure shared email, SMS, WhatsApp and AI provider accounts once. Secret values are
          encrypted in the database and never returned. OneCore subscription M-Pesa remains on its
          existing platform configuration.
        </p>
      </div>
      {rows.isError && (
        <p role="alert" className="text-sm text-destructive">
          {describeApiError(rows.error)}
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm">
          Provider
          <select
            className={fieldClass}
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
          >
            <option value="email_provider">Email</option>
            <option value="sms_provider">SMS</option>
            <option value="whatsapp_cloud">WhatsApp</option>
            <option value="ai_provider">AI</option>
          </select>
        </label>
        <label className="text-sm">
          Environment
          <select
            className={fieldClass}
            value={environment}
            onChange={(e) => setEnvironment(e.target.value)}
          >
            <option value="sandbox">Sandbox</option>
            <option value="production">Production</option>
          </select>
        </label>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />{" "}
        Enable provider
      </label>
      <label className="block text-sm">
        Provider credentials (JSON)
        <textarea
          className={boxClass}
          value={credentials}
          onChange={(e) => setCredentials(e.target.value)}
          spellCheck={false}
        />
      </label>
      <p className="text-xs text-muted-foreground">
        Enter the provider's credential fields, such as api_key, account_id, access_token, sender_id
        or base_url. Never enter the encryption root key here.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button disabled={save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? "Saving securely…" : "Save encrypted credentials"}
        </Button>
        <Button
          variant="outline"
          disabled={
            testConnection.isPending || rows.data?.every((x) => x.provider_key !== provider)
          }
          onClick={() => testConnection.mutate()}
        >
          {testConnection.isPending ? "Testing provider…" : "Test connection"}
        </Button>
      </div>
      <div className="border-t pt-3">
        <h3 className="font-medium">Configured providers</h3>
        {rows.isPending ? (
          <p className="mt-2 text-sm text-muted-foreground">Loading…</p>
        ) : (
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {(rows.data ?? []).map((r) => (
              <div key={r.provider_key} className="rounded-lg border p-3 text-sm">
                <p className="font-medium">{r.provider_key}</p>
                <p className="text-xs text-muted-foreground">
                  {r.environment} · {r.enabled ? "Enabled" : "Disabled"} ·{" "}
                  {r.configured ? "Credentials stored" : "Not configured"}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

const emptyBrand: Brand = {
  display_name: "",
  logo_url: "",
  primary_color: "#1F4B99",
  support_email: "",
  support_phone: "",
  sender_name: "",
  sender_email: "",
  website_url: "",
};
export function OrganizationCommunicationPanel() {
  const qc = useQueryClient();
  const [brand, setBrand] = useState<Brand>(emptyBrand);
  const [channel, setChannel] = useState("email");
  const [templateKey, setTemplateKey] = useState("workflow_assignment");
  const [templateName, setTemplateName] = useState("Approval request");
  const [subject, setSubject] = useState("Payment reminder from {{company_name}}");
  const [body, setBody] = useState(
    "Hello {{customer_name}}, invoice {{invoice_number}} for {{amount}} is due on {{due_date}}. Thank you, {{company_name}}.",
  );
  const [mpesaCredentials, setMpesaCredentials] = useState(
    '{\n  "consumer_key": "",\n  "consumer_secret": "",\n  "shortcode": "",\n  "passkey": ""\n}',
  );
  const brandQuery = useQuery({
    queryKey: ["org-communication-brand"],
    queryFn: () => apiRequest<Brand & { configured: boolean }>("/workspace/communication/brand"),
    retry: false,
  });
  const templates = useQuery({
    queryKey: ["org-communication-templates"],
    queryFn: () => apiRequest<Template[]>("/workspace/communication/templates"),
    retry: false,
  });
  useEffect(() => {
    if (brandQuery.data?.configured) setBrand({ ...emptyBrand, ...brandQuery.data });
  }, [brandQuery.data]);
  const saveBrand = useMutation({
    mutationFn: () => apiRequest("/workspace/communication/brand", { method: "PUT", body: brand }),
    onSuccess: () => {
      toast.success("Company branding saved");
      void qc.invalidateQueries({ queryKey: ["org-communication-brand"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const saveTemplate = useMutation({
    mutationFn: () => {
      const matches =
        (body + " " + (channel === "email" ? subject : "")).match(/{{\s*([a-z][a-z0-9_]*)\s*}}/g) ??
        [];
      const variables = [...new Set(matches.map((x) => x.replace(/[{}\s]/g, "")))];
      return apiRequest("/workspace/communication/templates", {
        method: "POST",
        body: {
          channel,
          template_key: templateKey,
          name: templateName,
          subject: channel === "email" ? subject : "",
          body,
          variables,
        },
      });
    },
    onSuccess: () => {
      toast.success("Template saved as a draft version");
      void qc.invalidateQueries({ queryKey: ["org-communication-templates"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const publish = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/workspace/communication/templates/" + id + "/publish", { method: "POST" }),
    onSuccess: () => {
      toast.success("Template published");
      void qc.invalidateQueries({ queryKey: ["org-communication-templates"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const saveMpesa = useMutation({
    mutationFn: () => {
      let parsed: Record<string, string>;
      try {
        parsed = JSON.parse(mpesaCredentials);
      } catch {
        throw new Error("M-Pesa credentials must be valid JSON");
      }
      return apiRequest("/workspace/integrations/mpesa_daraja/credentials", {
        method: "PUT",
        body: { environment: "sandbox", enabled: false, credentials: parsed },
      });
    },
    onSuccess: () => toast.success("Company M-Pesa sandbox credentials saved securely"),
    onError: (e) => toast.error(describeApiError(e)),
  });
  const brandFields: Array<[keyof Brand, string]> = [
    ["display_name", "Company display name"],
    ["logo_url", "Logo HTTPS URL"],
    ["primary_color", "Brand colour"],
    ["support_email", "Support email"],
    ["support_phone", "Support phone"],
    ["sender_name", "Sender name"],
    ["sender_email", "Sender email"],
    ["website_url", "Website HTTPS URL"],
  ];
  return (
    <section className="space-y-5 rounded-xl border bg-card p-5">
      <div>
        <h2 className="text-lg font-semibold">Company communications and branding</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Your organisation owns its branding and templates. Shared OneCore delivery providers send
          on your behalf; company sender identities require provider verification.
        </p>
      </div>
      {brandQuery.isError && (
        <p role="alert" className="text-sm text-destructive">
          {describeApiError(brandQuery.error)}
        </p>
      )}
      <div>
        <h3 className="font-medium">Company brand profile</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {brandFields.map(([key, label]) => (
            <label key={key} className="text-sm">
              {label}
              <input
                className={fieldClass}
                value={brand[key]}
                onChange={(e) => setBrand((v) => ({ ...v, [key]: e.target.value }))}
              />
            </label>
          ))}
        </div>
        <Button className="mt-3" disabled={saveBrand.isPending} onClick={() => saveBrand.mutate()}>
          Save company branding
        </Button>
      </div>
      <div className="border-t pt-4">
        <h3 className="font-medium">Create message template</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <label className="text-sm">
            Channel
            <select
              className={fieldClass}
              value={channel}
              onChange={(e) => setChannel(e.target.value)}
            >
              <option value="email">Email</option>
              <option value="sms">SMS</option>
              <option value="whatsapp">WhatsApp</option>
            </select>
          </label>
          <label className="text-sm">
            Template key
            <input
              className={fieldClass}
              value={templateKey}
              onChange={(e) => setTemplateKey(e.target.value)}
            />
          </label>
          <label className="text-sm sm:col-span-2">
            Template name
            <input
              className={fieldClass}
              value={templateName}
              onChange={(e) => setTemplateName(e.target.value)}
            />
          </label>
          {channel === "email" && (
            <label className="text-sm sm:col-span-2">
              Email subject
              <input
                className={fieldClass}
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
              />
            </label>
          )}
        </div>
        <label className="mt-3 block text-sm">
          Message body
          <textarea
            className="mt-1 min-h-32 w-full rounded-md border bg-background p-3 text-sm"
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
        </label>
        <p className="mt-1 text-xs text-muted-foreground">
          Use placeholders such as <code>{"{{company_name}}"}</code>,{" "}
          <code>{"{{customer_name}}"}</code>, <code>{"{{invoice_number}}"}</code>,{" "}
          <code>{"{{amount}}"}</code> and <code>{"{{due_date}}"}</code>. Saved templates remain
          drafts until published. Use workflow_assignment for approval assignments and
          workflow_escalation for overdue approval reminders.
        </p>
        <Button
          className="mt-3"
          disabled={saveTemplate.isPending}
          onClick={() => saveTemplate.mutate()}
        >
          Save template version
        </Button>
      </div>
      <div className="border-t pt-4">
        <h3 className="font-medium">Your templates</h3>
        {templates.isError ? (
          <p role="alert" className="mt-2 text-sm text-destructive">
            {describeApiError(templates.error)}
          </p>
        ) : (
          <div className="mt-2 space-y-2">
            {(templates.data ?? []).map((t) => (
              <div
                key={t.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
              >
                <div>
                  <p className="text-sm font-medium">
                    {t.name} · v{t.version}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {t.channel} · {t.template_key} · {t.status}
                  </p>
                </div>
                {t.status === "draft" && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={publish.isPending || t.channel === "whatsapp"}
                    onClick={() => publish.mutate(t.id)}
                  >
                    {t.channel === "whatsapp" ? "Awaiting Meta/BSP approval" : "Publish"}
                  </Button>
                )}
              </div>
            ))}
            {!templates.data?.length && (
              <p className="text-sm text-muted-foreground">No templates created yet.</p>
            )}
          </div>
        )}
      </div>
      <div className="border-t pt-4">
        <h3 className="font-medium">Optional company M-Pesa collection</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          This is for collecting your customers' payments, not paying OneCore subscription fees.
          Sandbox credentials are stored encrypted. Production requires separate verification and
          approval.
        </p>
        <textarea
          className={boxClass}
          value={mpesaCredentials}
          onChange={(e) => setMpesaCredentials(e.target.value)}
          spellCheck={false}
        />
        <Button
          className="mt-2"
          variant="outline"
          disabled={saveMpesa.isPending}
          onClick={() => saveMpesa.mutate()}
        >
          Save company M-Pesa sandbox credentials
        </Button>
      </div>
    </section>
  );
}
