import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

type Row = Record<string, any>;
type Props = {
  tab: "products" | "modules" | "globalConfig" | "entitlements";
  can: (permission: string) => boolean;
  initialOrgId?: string;
  isRoot?: boolean;
};
const input = "mt-1 h-10 w-full rounded-md border bg-background px-3";
const area = "mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs";
const humanLabel = (value: unknown) => String(value ?? "—").replace(/[._-]+/g, " ").replace(/\s+/g, " ").trim().replace(/\b\w/g, (letter) => letter.toUpperCase()) || "—";
const formatCell = (value: unknown, key: string) => {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.length ? value.map(item => typeof item === "string" ? humanLabel(item) : String(item)).join(", ") : "None";
  if (typeof value === "object") return "Structured details available";
  if (/severity/i.test(key)) return String(value).toUpperCase();
  if (/status|role|action|mode|type|environment|scope|provider|category|permission|state|outcome/i.test(key) || /[._]/.test(String(value))) return humanLabel(value);
  return String(value);
};

function Field({
  label,
  value,
  onChange,
  type = "text",
  required = true,
  disabled = false,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  required?: boolean;
  disabled?: boolean;
}) {
  return (
    <label className="block text-sm">
      {label}
      <input
        required={required}
        disabled={disabled}
        value={value}
        type={type}
        onChange={(e) => onChange(e.target.value)}
        className={input}
      />
    </label>
  );
}
function Panel({
  title,
  rows,
  loading,
  error,
  columns,
  edit,
  publish,
  publishLabel = "Publish directly",
}: {
  title: string;
  rows: Row[];
  loading: boolean;
  error: unknown;
  columns: string[];
  edit?: (row: Row) => void;
  publish?: (row: Row) => void;
  publishLabel?: string;
}) {
  return (
    <section className="rounded-xl border bg-card p-5">
      <h2 className="font-semibold">{title}</h2>
      {loading ? (
        <p className="mt-3 text-sm text-muted-foreground">Loading…</p>
      ) : error ? (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {describeApiError(error)}
        </p>
      ) : !rows.length ? (
        <p className="mt-3 text-sm text-muted-foreground">No records found.</p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead>
              <tr>
                {columns.map((k) => (
                  <th key={k} className="p-2 capitalize">
                    {humanLabel(k)}
                  </th>
                ))}
                {(edit || publish) && <th className="p-2">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={String(row.id ?? row.config_key)} className="border-t">
                  {columns.map((k) => (
                    <td key={k} className="max-w-[240px] truncate p-2">
                      {formatCell(row[k], k)}
                    </td>
                  ))}
                  {(edit || publish) && (
                    <td className="p-2">
                      <div className="flex gap-2">
                        {edit && (
                          <Button size="sm" variant="outline" onClick={() => edit(row)}>
                            Edit
                          </Button>
                        )}
                        {publish && row.status !== "active" && (
                          <Button size="sm" onClick={() => publish(row)}>
                            {publishLabel}
                          </Button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
export function CatalogControls({ tab, can, initialOrgId, isRoot = false }: Props) {
  const qc = useQueryClient();
  const products = useQuery({
    queryKey: ["superadmin-products"],
    queryFn: () => apiRequest<Row[]>("/admin/platform/products"),
    enabled: tab === "products" || tab === "modules" || tab === "entitlements",
    retry: false,
  });
  const modules = useQuery({
    queryKey: ["superadmin-modules"],
    queryFn: () => apiRequest<Row[]>("/admin/platform/modules"),
    enabled: tab === "products" || tab === "modules" || tab === "entitlements",
    retry: false,
  });
  const solutionGroups = useQuery({
    queryKey: ["superadmin-solution-groups"],
    queryFn: () => apiRequest<Row[]>("/admin/platform/solution-groups"),
    enabled: tab === "products",
    retry: false,
  });
  const solutions = useQuery({
    queryKey: ["superadmin-solution-categories"],
    queryFn: () => apiRequest<Row[]>("/catalog/solutions"),
    enabled: tab === "products" || tab === "modules" || tab === "entitlements",
    retry: false,
  });
  const companyVerifications = useQuery({
    queryKey: ["superadmin-company-verifications"],
    queryFn: () => apiRequest<Row[]>("/admin/platform/company-verifications"),
    enabled: tab === "modules" && can("organizations.manage"),
    retry: false,
  });
  const configs = useQuery({
    queryKey: ["superadmin-global-config"],
    queryFn: () => apiRequest<Row[]>("/admin/platform/global-config"),
    enabled: tab === "globalConfig" || tab === "modules",
    retry: false,
  });
  const [product, setProduct] = useState({
    id: "",
    product_key: "",
    name: "",
    description: "",
    category: "business",
    status: "draft",
    current_version: "1.0.0",
    metadata: "{}",
  });
  const [module, setModule] = useState({
    id: "",
    product_id: "",
    module_key: "",
    name: "",
    description: "",
    status: "draft",
    version: "1.0.0",
    dependencies: "[]",
    metadata: "{}",
    registration_enabled: false,
    monthly_amount: "",
    annual_amount: "",
    currency: "KES",
  });
  const [cfg, setCfg] = useState({
    key: "",
    value: "{}",
    reason: "Approved platform configuration change",
  });
  const [historyKey, setHistoryKey] = useState("");
  const [categoryPricing, setCategoryPricing] = useState<
    Record<
      string,
      { enabled: boolean; monthly_amount: string; annual_amount: string; currency: string }
    >
  >({});
  const [categorySettings, setCategorySettings] = useState<
    Record<string, { enabled: boolean; starter_included: boolean; enterprise_included: boolean }>
  >({});
  const [cataloguePublication, setCataloguePublication] = useState<Row | null>(null);
  const [cataloguePublicationBusy, setCataloguePublicationBusy] = useState(false);
  useEffect(() => {
    const value = (configs.data ?? []).find(
      (row: Row) => row.config_key === "solution_category_pricing",
    )?.value;
    if (value && typeof value === "object")
      setCategoryPricing(
        Object.fromEntries(
          Object.entries(value).map(([key, item]: [string, any]) => [
            key,
            {
              enabled: item?.enabled === true,
              monthly_amount: String(item?.monthly_amount ?? ""),
              annual_amount: String(item?.annual_amount ?? ""),
              currency: String(item?.currency ?? "KES"),
            },
          ]),
        ),
      );
  }, [configs.data]);
  useEffect(() => {
    const value = (configs.data ?? []).find(
      (row: Row) => row.config_key === "solution_category_settings",
    )?.value;
    if (value && typeof value === "object")
      setCategorySettings(
        Object.fromEntries(
          Object.entries(value).map(([key, item]: [string, any]) => [
            key,
            {
              enabled: item?.enabled !== false,
              starter_included: item?.starter_included !== false,
              enterprise_included: item?.enterprise_included !== false,
            },
          ]),
        ),
      );
  }, [configs.data]);
  const [orgId, setOrgId] = useState(initialOrgId ?? "");
  useEffect(() => {
    if (initialOrgId) setOrgId(initialOrgId);
  }, [initialOrgId]);
  const [ent, setEnt] = useState({
    key: "",
    enabled: true,
    limit: "",
    source: "manual",
    reason: "Approved customer entitlement change",
    starts: "",
    expires: "",
  });
  const history = useQuery({
    queryKey: ["superadmin-global-config-history", historyKey],
    queryFn: () =>
      apiRequest<Row[]>(`/admin/platform/global-config/${encodeURIComponent(historyKey)}/history`),
    enabled: tab === "globalConfig" && !!historyKey,
    retry: false,
  });
  const tenant = useQuery({
    queryKey: ["superadmin-tenant-entitlements", orgId],
    queryFn: () => apiRequest<Row>(`/admin/platform/organizations/${orgId}/entitlements`),
    enabled: tab === "entitlements" && !!orgId,
    retry: false,
  });
  async function refresh(keys: string[]) {
    await Promise.all(keys.map((k) => qc.invalidateQueries({ queryKey: [k] })));
  }
  async function previewReadyCatalogue() {
    setCataloguePublicationBusy(true);
    try {
      const result = await apiRequest<Row>("/admin/platform/catalogue/publish-ready", {
        method: "POST",
        body: {
          dry_run: true,
          reason: "Publish catalogue entries that pass automated readiness checks",
        },
      });
      setCataloguePublication(result);
      toast.success(
        `Readiness preview: ${(result.modules_to_publish ?? []).length} modules and ${(result.products_to_publish ?? []).length + (result.products_to_list ?? []).length} products ready`,
      );
    } catch (err) {
      toast.error(describeApiError(err));
    } finally {
      setCataloguePublicationBusy(false);
    }
  }
  async function publishReadyCatalogue() {
    if (!cataloguePublication || cataloguePublication.dry_run !== true) return;
    if (
      !window.confirm(
        "Publish only the products and modules in this readiness preview? This will not grant customer subscriptions or tenant entitlements.",
      )
    )
      return;
    const reason = window.prompt(
      "Reason for publishing the ready catalogue:",
      "Approved OneCore catalogue readiness publication",
    );
    if (!reason || reason.trim().length < 3) return;
    setCataloguePublicationBusy(true);
    try {
      const result = await apiRequest<Row>("/admin/platform/catalogue/publish-ready", {
        method: "POST",
        body: { dry_run: false, reason: reason.trim() },
      });
      setCataloguePublication(result);
      toast.success(
        `Published ${(result.modules_to_publish ?? []).length} modules and ${(result.products_to_publish ?? []).length + (result.products_to_list ?? []).length} products`,
      );
      await refresh([
        "superadmin-products",
        "superadmin-modules",
        "superadmin-solution-categories",
      ]);
    } catch (err) {
      toast.error(describeApiError(err));
    } finally {
      setCataloguePublicationBusy(false);
    }
  }
  async function saveProduct(e: React.FormEvent) {
    e.preventDefault();
    try {
      const body = {
        product_key: product.product_key,
        name: product.name,
        description: product.description,
        category: product.category,
        status: product.status,
        current_version: product.current_version,
        metadata: JSON.parse(product.metadata),
      };
      await apiRequest(
        product.id ? `/admin/platform/products/${product.id}` : "/admin/platform/products",
        { method: product.id ? "PATCH" : "POST", body },
      );
      toast.success("Product saved");
      setProduct({
        id: "",
        product_key: "",
        name: "",
        description: "",
        category: "business",
        status: "draft",
        current_version: "1.0.0",
        metadata: "{}",
      });
      await refresh(["superadmin-products"]);
    } catch (err) {
      toast.error(
        err instanceof SyntaxError ? "Metadata must be valid JSON" : describeApiError(err),
      );
    }
  }
  async function reviewCompany(row: Row, decision: "verified" | "rejected") {
    const reason = window.prompt(
      decision === "verified"
        ? "Reason for verifying this company registration:"
        : "Reason for rejecting this company registration:",
    );
    if (!reason || reason.trim().length < 5) return;
    try {
      await apiRequest(
        `/admin/platform/organizations/${Number(row.organization_id)}/company-verification`,
        { method: "POST", body: { decision, reason: reason.trim() } },
      );
      toast.success(
        decision === "verified" ? "Company registration verified" : "Company registration rejected",
      );
      await refresh(["superadmin-company-verifications"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function directPublishProduct(row: Row) {
    const reason = window.prompt("Reason for publishing this product directly:");
    if (!reason || reason.trim().length < 3) return;
    try {
      await apiRequest(`/admin/platform/products/${Number(row.id)}/publish`, {
        method: "POST",
        body: { reason: reason.trim() },
      });
      toast.success("Product published to the platform catalogue");
      await refresh(["superadmin-products"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function unpublishModuleSafely(row: Row) {
    const reason = window.prompt("Reason for removing this module from the active catalogue:");
    if (!reason || reason.trim().length < 3) return;
    try {
      await apiRequest(`/admin/platform/modules/${Number(row.id)}/unpublish`, {
        method: "POST",
        body: { reason: reason.trim() },
      });
      toast.success("Module unpublished. Existing tenant entitlements are not silently changed.");
      await refresh(["superadmin-modules", "superadmin-products", "superadmin-solution-categories"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function directPublishModule(row: Row) {
    const reason = window.prompt("Reason for publishing this module directly:");
    if (!reason || reason.trim().length < 3) return;
    try {
      await apiRequest(`/admin/platform/modules/${Number(row.id)}/publish`, {
        method: "POST",
        body: { reason: reason.trim() },
      });
      toast.success("Module published to the platform catalogue");
      await refresh(["superadmin-modules"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function saveModule(e: React.FormEvent) {
    e.preventDefault();
    if (
      module.registration_enabled &&
      (!Number.isInteger(Number(module.monthly_amount)) ||
        Number(module.monthly_amount) <= 0 ||
        !Number.isInteger(Number(module.annual_amount)) ||
        Number(module.annual_amount) <= 0 ||
        module.currency !== "KES")
    ) {
      toast.error(
        "Enter positive whole-shilling monthly and annual KES prices before publishing this module for registration.",
      );
      return;
    }
    try {
      const metadata = JSON.parse(module.metadata);
      metadata.registration_pricing = {
        enabled: module.registration_enabled,
        monthly_amount: module.monthly_amount,
        annual_amount: module.annual_amount,
        currency: module.currency,
      };
      const body = {
        product_id: Number(module.product_id),
        module_key: module.module_key,
        name: module.name,
        description: module.description,
        status: module.status,
        version: module.version,
        dependencies: JSON.parse(module.dependencies),
        metadata,
      };
      await apiRequest(
        module.id ? `/admin/platform/modules/${module.id}` : "/admin/platform/modules",
        { method: module.id ? "PATCH" : "POST", body },
      );
      toast.success("Module saved");
      setModule({
        id: "",
        product_id: "",
        module_key: "",
        name: "",
        description: "",
        status: "draft",
        version: "1.0.0",
        dependencies: "[]",
        metadata: "{}",
        registration_enabled: false,
        monthly_amount: "",
        annual_amount: "",
        currency: "KES",
      });
      await refresh(["superadmin-modules"]);
    } catch (err) {
      toast.error(
        err instanceof SyntaxError
          ? "Dependencies and metadata must be valid JSON"
          : describeApiError(err),
      );
    }
  }
  async function saveCategoryPricing(e: React.FormEvent) {
    e.preventDefault();
    for (const [key, value] of Object.entries(categoryPricing)) {
      if (
        value.enabled &&
        (!Number.isInteger(Number(value.monthly_amount)) ||
          Number(value.monthly_amount) <= 0 ||
          !Number.isInteger(Number(value.annual_amount)) ||
          Number(value.annual_amount) <= 0 ||
          value.currency !== "KES")
      ) {
        toast.error(
          "Each enabled category needs positive whole-shilling monthly and annual KES prices.",
        );
        return;
      }
    }
    try {
      await apiRequest("/admin/platform/global-config/solution_category_pricing", {
        method: "PUT",
        body: {
          value: categoryPricing,
          reason: "Approved OneCore BOS solution category pricing update",
        },
      });
      toast.success("Solution category pricing published");
      await refresh(["superadmin-global-config", "superadmin-solution-categories"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function saveCategorySettings(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest("/admin/platform/global-config/solution_category_settings", {
        method: "PUT",
        body: {
          value: categorySettings,
          reason: "Approved OneCore BOS solution availability and package composition update",
        },
      });
      toast.success("Solution category settings published");
      await refresh(["superadmin-global-config", "superadmin-solution-categories"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function publish(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest(`/admin/platform/global-config/${encodeURIComponent(cfg.key)}`, {
        method: "PUT",
        body: { value: JSON.parse(cfg.value), reason: cfg.reason },
      });
      toast.success("Configuration version published");
      setHistoryKey(cfg.key);
      await refresh(["superadmin-global-config", "superadmin-global-config-history"]);
    } catch (err) {
      toast.error(err instanceof SyntaxError ? "Value must be valid JSON" : describeApiError(err));
    }
  }
  async function rollback(version: number) {
    if (!window.confirm(`Publish a new version copied from v${version}?`)) return;
    try {
      await apiRequest(
        `/admin/platform/global-config/${encodeURIComponent(historyKey)}/rollback/${version}`,
        { method: "POST", body: { value: {}, reason: cfg.reason.trim() || "Approved rollback" } },
      );
      toast.success("Rollback published as a new version");
      await refresh(["superadmin-global-config", "superadmin-global-config-history"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function saveEntitlement(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiRequest(`/admin/platform/organizations/${orgId}/entitlements`, {
        method: "PUT",
        body: {
          entitlement_key: ent.key,
          enabled: ent.enabled,
          limit_value: ent.limit === "" ? null : Number(ent.limit),
          source: ent.source,
          reason: ent.reason,
          starts_at: ent.starts ? new Date(ent.starts).toISOString() : null,
          expires_at: ent.expires ? new Date(ent.expires).toISOString() : null,
        },
      });
      toast.success("Tenant entitlement saved");
      await refresh(["superadmin-tenant-entitlements"]);
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  if (tab === "products")
    return (
      <div className="space-y-5">
        <section className="rounded-xl border bg-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div><h2 className="font-semibold">Solutions & products catalogue</h2><p className="mt-1 text-sm text-muted-foreground">Products are the customer-facing solutions. Each product contains its own capabilities and modules.</p></div>
            <span className="rounded-full border px-3 py-1 text-xs">{(products.data ?? []).length} products</span>
          </div>
          {products.isPending || modules.isPending ? <p className="mt-4 text-sm text-muted-foreground">Loading product catalogue…</p> : products.isError || modules.isError ? <p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(products.error ?? modules.error)}</p> : !(products.data ?? []).length ? <p className="mt-4 rounded-lg border border-dashed p-4 text-sm text-muted-foreground">No products have been created yet.</p> : <div className="mt-4 space-y-3">
            {(products.data ?? []).map((p: Row) => {
              const children = (modules.data ?? []).filter((m: Row) => Number(m.product_id) === Number(p.id));
              return <article key={String(p.id)} className="overflow-hidden rounded-xl border">
                <div className="flex flex-wrap items-start justify-between gap-3 bg-slate-50 p-4">
                  <div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold text-slate-900">{String(p.name)}</h3><span className="rounded-full border bg-white px-2 py-0.5 text-[11px] capitalize">{String(p.status)}</span></div><p className="mt-1 break-all text-xs text-muted-foreground">{String(p.product_key)} · v{String(p.current_version)} · {String(solutionGroups.data?.find((group: Row) => String(group.category_key) === String(p.category))?.name ?? p.category)}</p><p className="mt-2 max-w-3xl text-sm text-slate-600">{String(p.description || "No description provided.")}</p></div>
                  <div className="flex shrink-0 gap-2">{can("products.manage") && <Button size="sm" variant="outline" onClick={() => setProduct({id:String(p.id),product_key:String(p.product_key),name:String(p.name),description:String(p.description??""),category:String(p.category??"business"),status:String(p.status),current_version:String(p.current_version),metadata:JSON.stringify(p.metadata??{},null,2)})}>Edit</Button>}{isRoot && can("products.publish") && p.status !== "active" && <Button size="sm" onClick={() => void directPublishProduct(p)}>Publish</Button>}</div>
                </div>
                <div className="p-4"><div className="mb-2 flex items-center justify-between"><h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Included modules & capabilities</h4><span className="text-xs text-muted-foreground">{children.length} modules</span></div>
                  {children.length ? <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">{children.map((m: Row) => <div key={String(m.id)} className="min-w-0 rounded-lg border p-3"><div className="flex items-center justify-between gap-2"><strong className="truncate text-sm">{String(m.name)}</strong><span className="shrink-0 text-[10px] capitalize text-muted-foreground">{String(m.status)}</span></div><p className="mt-1 break-all text-[11px] text-muted-foreground">{String(m.module_key)}</p><p className="mt-2 text-xs text-muted-foreground">{String(m.description || "Capability module")}</p>{can("modules.publish") && (m.status === "active" || m.status === "beta") && <Button size="sm" variant="outline" className="mt-3 w-full" onClick={() => void unpublishModuleSafely(m)}>Remove from active catalogue</Button>}</div>)}</div> : <p className="rounded-lg border border-dashed p-3 text-xs text-muted-foreground">No modules attached. Add capabilities from the module management section.</p>}
                </div>
              </article>;
            })}
          </div>}
        </section>
        {can("products.manage") && (
          <form onSubmit={saveProduct} className="space-y-3 rounded-xl border bg-card p-5">
            <h2 className="font-semibold">{product.id ? "Edit product" : "Create product"}</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field
                label="Product key"
                value={product.product_key}
                disabled={!!product.id}
                onChange={(v) => setProduct({ ...product, product_key: v.toLowerCase() })}
              />
              <Field
                label="Name"
                value={product.name}
                onChange={(v) => setProduct({ ...product, name: v })}
              />
              <label className="text-sm">
                Solutions group
                <select
                  className={input}
                  value={product.category}
                  onChange={(e) => setProduct({ ...product, category: e.target.value })}
                >
                  <option value="business">General / business</option>
                  {(solutionGroups.data ?? []).filter((row: Row) => !["deprecated", "disabled"].includes(String(row.status))).map((row: Row) => (
                    <option key={String(row.category_key)} value={String(row.category_key)}>{String(row.name)}</option>
                  ))}
                </select>
              </label>
              <Field
                label="Version"
                value={product.current_version}
                onChange={(v) => setProduct({ ...product, current_version: v })}
              />
              <label className="text-sm">
                Status
                <select
                  className={input}
                  value={product.status}
                  onChange={(e) => setProduct({ ...product, status: e.target.value })}
                >
                  {["draft", "active", "beta", "deprecated", "disabled"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
            </div>
            <label className="block text-sm">
              Description
              <textarea
                className={area}
                rows={2}
                value={product.description}
                onChange={(e) => setProduct({ ...product, description: e.target.value })}
              />
            </label>
            <label className="block text-sm">
              Metadata JSON
              <textarea
                className={area}
                rows={3}
                value={product.metadata}
                onChange={(e) => setProduct({ ...product, metadata: e.target.value })}
              />
            </label>
            <div className="flex gap-2">
              <Button type="submit">Save product</Button>
              <Button
                type="button"
                variant="outline"
                onClick={() =>
                  setProduct({
                    id: "",
                    product_key: "",
                    name: "",
                    description: "",
                    category: "business",
                    status: "draft",
                    current_version: "1.0.0",
                    metadata: "{}",
                  })
                }
              >
                Clear
              </Button>
            </div>
          </form>
        )}
      </div>
    );
  if (tab === "modules")
    return (
      <div className="space-y-5">
        {isRoot && can("modules.publish") && (
          <section className="space-y-3 rounded-xl border bg-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold">Publish ready catalogue entries</h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Preview first. Only modules with valid monthly and annual KES pricing and
                  satisfied dependencies can be published. Customer subscriptions and tenant
                  entitlements are not changed.
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                disabled={cataloguePublicationBusy}
                onClick={() => void previewReadyCatalogue()}
              >
                {cataloguePublicationBusy ? "Checking…" : "Preview readiness"}
              </Button>
            </div>
            {cataloguePublication && (
              <div className="space-y-2 rounded-lg border p-3 text-sm">
                <p>
                  {(cataloguePublication.modules_to_publish ?? []).length} modules ready ·{" "}
                  {(cataloguePublication.products_to_publish ?? []).length +
                    (cataloguePublication.products_to_list ?? []).length}{" "}
                  products ready · {(cataloguePublication.blocked_modules ?? []).length} modules
                  blocked
                </p>
                {(cataloguePublication.blocked_modules ?? []).length > 0 && (
                  <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                    {(cataloguePublication.blocked_modules ?? []).map((item: Row) => (
                      <li key={String(item.module_key)}>
                        {String(item.module_key)}: {String(item.reason)}
                      </li>
                    ))}
                  </ul>
                )}
                {cataloguePublication.dry_run === true &&
                  ((cataloguePublication.modules_to_publish ?? []).length > 0 ||
                    (cataloguePublication.products_to_publish ?? []).length > 0 ||
                    (cataloguePublication.products_to_list ?? []).length > 0) && (
                    <Button
                      type="button"
                      disabled={cataloguePublicationBusy}
                      onClick={() => void publishReadyCatalogue()}
                    >
                      Publish previewed entries
                    </Button>
                  )}
                {cataloguePublication.published === true && (
                  <p className="text-xs text-muted-foreground">
                    Publication committed. Refresh the catalogue to verify the live state.
                  </p>
                )}
              </div>
            )}
          </section>
        )}
        <section className="rounded-xl border bg-card p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold">OneCore integrated solution catalogue</h2>
              <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
                Manage nine customer-facing business systems. Existing platform modules remain
                internal capabilities grouped within these solutions; they are not separate customer
                subscriptions.
              </p>
            </div>
            <span className="rounded-full border px-3 py-1 text-xs font-medium">
              9 solution categories
            </span>
          </div>
          {solutions.isPending ? (
            <p className="mt-3 text-sm text-muted-foreground">Loading solution categories…</p>
          ) : solutions.isError ? (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {describeApiError(solutions.error)}
            </p>
          ) : (
            <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {(solutions.data ?? []).map((solution: Row) => (
                <article key={String(solution.key)} className="rounded-lg border p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-medium">{String(solution.name)}</h3>
                    <span
                      className={
                        solution.availability === "configured"
                          ? "rounded-full bg-success/10 px-2 py-1 text-xs text-success"
                          : "rounded-full bg-muted px-2 py-1 text-xs text-muted-foreground"
                      }
                    >
                      {solution.availability === "configured" ? "Configured" : "Not configured"}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-muted-foreground">
                    {String(solution.description)}
                  </p>
                  <p className="mt-3 text-xs font-medium">
                    {Array.isArray(solution.configured_capabilities)
                      ? solution.configured_capabilities.length
                      : 0}{" "}
                    configured internal capabilities
                  </p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    Workflow: {String(solution.workflow)}
                  </p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    Shared engines:{" "}
                    {Array.isArray(solution.shared_engines)
                      ? solution.shared_engines.join(" · ")
                      : "—"}
                  </p>
                </article>
              ))}
            </div>
          )}
          <p className="mt-3 text-xs text-muted-foreground">
            Capability configuration and pricing are managed below. The category is the commercial
            boundary presented to organisations.
          </p>
        </section>
        {can("organizations.manage") && (
          <section className="space-y-3 rounded-xl border bg-card p-5">
            <div>
              <h2 className="font-semibold">Company registration verification</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Review legal registration details submitted by organisations. Activation still
                requires verified email and provider-confirmed subscription payment.
              </p>
            </div>
            {companyVerifications.isPending ? (
              <p className="text-sm text-muted-foreground">Loading company applications…</p>
            ) : companyVerifications.isError ? (
              <p role="alert" className="text-sm text-destructive">
                {describeApiError(companyVerifications.error)}
              </p>
            ) : !companyVerifications.data?.length ? (
              <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
                No company applications are awaiting review.
              </p>
            ) : (
              <div className="space-y-2">
                {companyVerifications.data.map((row) => (
                  <article
                    key={String(row.organization_id)}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
                  >
                    <div>
                      <p className="font-medium">
                        {String(row.organization_name)}{" "}
                        <span className="text-xs text-muted-foreground">
                          · {String(row.organization_slug)}
                        </span>
                      </p>
                      <p className="text-sm text-muted-foreground">
                        Registration: {String(row.registration_number)} · {String(row.country)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Submitted: {String(row.submitted_at ?? "—")}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        disabled={String(row.status) !== "pending_review"}
                        onClick={() => reviewCompany(row, "verified")}
                      >
                        Verify
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={String(row.status) !== "pending_review"}
                        onClick={() => reviewCompany(row, "rejected")}
                      >
                        Reject
                      </Button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        )}
        {can("global_config.manage") && (
          <form onSubmit={saveCategoryPricing} className="space-y-4 rounded-xl border bg-card p-5">
            <div>
              <h2 className="font-semibold">Integrated solution category pricing</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Set one monthly and annual price per integrated solution. When enabled, the category
                price replaces the sum of its internal capability prices in Starter, Custom and
                Enterprise package totals. Unconfigured categories continue using their capability
                prices.
              </p>
            </div>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {(solutions.data ?? []).map((solution: Row) => {
                const value = categoryPricing[String(solution.key)] ?? {
                  enabled: false,
                  monthly_amount: "",
                  annual_amount: "",
                  currency: "KES",
                };
                return (
                  <section key={String(solution.key)} className="space-y-3 rounded-lg border p-3">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold">{String(solution.name)}</h3>
                      <label className="flex items-center gap-2 text-xs">
                        <input
                          type="checkbox"
                          checked={value.enabled}
                          onChange={(e) =>
                            setCategoryPricing((current) => ({
                              ...current,
                              [String(solution.key)]: { ...value, enabled: e.target.checked },
                            }))
                          }
                        />{" "}
                        Use category price
                      </label>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <Field
                        label="Monthly KES"
                        type="number"
                        value={value.monthly_amount}
                        onChange={(v) =>
                          setCategoryPricing((current) => ({
                            ...current,
                            [String(solution.key)]: { ...value, monthly_amount: v },
                          }))
                        }
                      />
                      <Field
                        label="Annual KES"
                        type="number"
                        value={value.annual_amount}
                        onChange={(v) =>
                          setCategoryPricing((current) => ({
                            ...current,
                            [String(solution.key)]: { ...value, annual_amount: v },
                          }))
                        }
                      />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {solution.availability === "configured"
                        ? "Capabilities configured"
                        : "No currently configured capabilities"}
                    </p>
                  </section>
                );
              })}
            </div>
            <Button type="submit" disabled={solutions.isPending || !solutions.data?.length}>
              Publish category prices
            </Button>
          </form>
        )}
        <form onSubmit={saveCategorySettings} className="space-y-4 rounded-xl border bg-card p-5">
          <div>
            <h2 className="font-semibold">Solution category configuration</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Control whether a complete solution is offered in Custom, included in Starter, or
              included in Enterprise. Disabled categories are unavailable for new subscriptions;
              existing customer access is not silently revoked.
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {(solutions.data ?? []).map((solution: Row) => {
              const key = String(solution.key);
              const value = categorySettings[key] ?? {
                enabled: true,
                starter_included:
                  key === "finance-accounting" || key === "sales-customer-operations",
                enterprise_included: true,
              };
              return (
                <section key={key} className="space-y-2 rounded-lg border p-3">
                  <h3 className="text-sm font-semibold">{String(solution.name)}</h3>
                  {(
                    [
                      { field: "enabled", label: "Available for new subscriptions" },
                      { field: "starter_included", label: "Included in fixed Starter" },
                      { field: "enterprise_included", label: "Included in Enterprise" },
                    ] as const
                  ).map((option) => (
                    <label key={option.field} className="flex items-start gap-2 text-xs">
                      <input
                        type="checkbox"
                        checked={value[option.field]}
                        onChange={(e) =>
                          setCategorySettings((current) => ({
                            ...current,
                            [key]: { ...value, [option.field]: e.target.checked },
                          }))
                        }
                      />
                      {option.label}
                    </label>
                  ))}
                </section>
              );
            })}
          </div>
          <Button type="submit" disabled={solutions.isPending || !solutions.data?.length}>
            Publish category configuration
          </Button>
        </form>
        <Panel
          title="Product modules and online registration"
          rows={(modules.data ?? []).map((r) => ({
            ...r,
            online_registration:
              r.metadata?.registration_pricing?.enabled === true ? "Published" : "Hidden",
            registration_monthly_kes: r.metadata?.registration_pricing?.monthly_amount ?? "—",
            registration_annual_kes: r.metadata?.registration_pricing?.annual_amount ?? "—",
          }))}
          loading={modules.isPending}
          error={modules.error}
          columns={[
            "id",
            "product_id",
            "module_key",
            "name",
            "status",
            "online_registration",
            "registration_monthly_kes",
            "registration_annual_kes",
            "version",
            "dependencies",
          ]}
          publish={isRoot && can("modules.publish") ? directPublishModule : undefined}
          edit={
            can("modules.manage")
              ? (r) =>
                  setModule({
                    id: String(r.id),
                    product_id: String(r.product_id),
                    module_key: String(r.module_key),
                    name: String(r.name),
                    description: String(r.description ?? ""),
                    status: String(r.status),
                    version: String(r.version),
                    dependencies: JSON.stringify(r.dependencies ?? [], null, 2),
                    metadata: JSON.stringify(r.metadata ?? {}, null, 2),
                    registration_enabled: Boolean(r.metadata?.registration_pricing?.enabled),
                    monthly_amount: String(r.metadata?.registration_pricing?.monthly_amount ?? ""),
                    annual_amount: String(r.metadata?.registration_pricing?.annual_amount ?? ""),
                    currency: String(r.metadata?.registration_pricing?.currency ?? "KES"),
                  })
              : undefined
          }
        />
        {can("modules.manage") && (
          <form onSubmit={saveModule} className="space-y-3 rounded-xl border bg-card p-5">
            <h2 className="font-semibold">{module.id ? "Edit module" : "Create module"}</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm">
                Parent product
                <select
                  required
                  className={input}
                  value={module.product_id}
                  onChange={(e) => setModule({ ...module, product_id: e.target.value })}
                >
                  <option value="">Choose product</option>
                  {(products.data ?? []).map((p) => (
                    <option key={String(p.id)} value={String(p.id)}>
                      {String(p.name)} · {String(p.product_key)}
                    </option>
                  ))}
                </select>
              </label>
              <Field
                label="Module key"
                value={module.module_key}
                disabled={!!module.id}
                onChange={(v) => setModule({ ...module, module_key: v.toLowerCase() })}
              />
              <Field
                label="Name"
                value={module.name}
                onChange={(v) => setModule({ ...module, name: v })}
              />
              <Field
                label="Version"
                value={module.version}
                onChange={(v) => setModule({ ...module, version: v })}
              />
              <label className="text-sm">
                Status
                <select
                  className={input}
                  value={module.status}
                  onChange={(e) => setModule({ ...module, status: e.target.value })}
                >
                  {["draft", "active", "beta", "deprecated", "disabled"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
            </div>
            <label className="block text-sm">
              Description
              <textarea
                className={area}
                rows={2}
                value={module.description}
                onChange={(e) => setModule({ ...module, description: e.target.value })}
              />
            </label>
            <label className="block text-sm">
              Dependencies JSON
              <textarea
                className={area}
                rows={2}
                value={module.dependencies}
                onChange={(e) => setModule({ ...module, dependencies: e.target.value })}
              />
            </label>
            <section className="space-y-3 rounded-lg border p-3">
              <div>
                <h3 className="font-medium">Online registration pricing</h3>
                <p className="text-xs text-muted-foreground">
                  Only enabled modules with valid monthly and annual KES prices appear on the public
                  business registration form.
                </p>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={module.registration_enabled}
                  onChange={(e) => setModule({ ...module, registration_enabled: e.target.checked })}
                />{" "}
                Available for self-service registration
              </label>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field
                  label="Monthly price (KES)"
                  type="number"
                  value={module.monthly_amount}
                  onChange={(v) => setModule({ ...module, monthly_amount: v })}
                />
                <Field
                  label="Annual price (KES)"
                  type="number"
                  value={module.annual_amount}
                  onChange={(v) => setModule({ ...module, annual_amount: v })}
                />
                <Field
                  label="Currency"
                  value={module.currency}
                  onChange={(v) => setModule({ ...module, currency: v.toUpperCase() })}
                />
              </div>
            </section>
            <label className="block text-sm">
              Metadata JSON
              <textarea
                className={area}
                rows={2}
                value={module.metadata}
                onChange={(e) => setModule({ ...module, metadata: e.target.value })}
              />
            </label>
            <div className="flex gap-2">
              <Button type="submit">Save module</Button>
              <Button
                type="button"
                variant="outline"
                onClick={() =>
                  setModule({
                    id: "",
                    product_id: "",
                    module_key: "",
                    name: "",
                    description: "",
                    status: "draft",
                    version: "1.0.0",
                    dependencies: "[]",
                    metadata: "{}",
                    registration_enabled: false,
                    monthly_amount: "",
                    annual_amount: "",
                    currency: "KES",
                  })
                }
              >
                Clear
              </Button>
            </div>
          </form>
        )}
      </div>
    );
  if (tab === "globalConfig")
    return (
      <div className="space-y-5">
        <Panel
          title="Current global configuration"
          rows={configs.data ?? []}
          loading={configs.isPending}
          error={configs.error}
          columns={["config_key", "version", "value", "reason", "created_at"]}
        />
        {can("global_config.manage") && (
          <form onSubmit={publish} className="space-y-3 rounded-xl border bg-card p-5">
            <h2 className="font-semibold">Publish configuration</h2>
            <Field
              label="Configuration key"
              value={cfg.key}
              onChange={(v) => setCfg({ ...cfg, key: v.toLowerCase() })}
            />
            <label className="block text-sm">
              Value JSON
              <textarea
                required
                className={area}
                rows={4}
                value={cfg.value}
                onChange={(e) => setCfg({ ...cfg, value: e.target.value })}
              />
            </label>
            <Field
              label="Reason"
              value={cfg.reason}
              onChange={(v) => setCfg({ ...cfg, reason: v })}
            />
            <Button type="submit">Publish new version</Button>
          </form>
        )}
        <section className="rounded-xl border bg-card p-5">
          <h2 className="font-semibold">Version history and rollback</h2>
          <label className="block text-sm">
            Configuration key
            <input
              className={input}
              value={historyKey}
              onChange={(e) => setHistoryKey(e.target.value)}
            />
          </label>
          {history.isPending && historyKey ? (
            <p className="mt-3 text-sm">Loading history…</p>
          ) : history.isError ? (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {describeApiError(history.error)}
            </p>
          ) : (
            <div className="mt-3 space-y-2">
              {(history.data ?? []).map((row) => (
                <div
                  key={String(row.id)}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
                >
                  <div>
                    <p className="font-medium">
                      Version {row.version} {row.is_current ? "· current" : ""}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {row.reason} · {row.created_at}
                    </p>
                    <pre className="mt-2 max-w-xl overflow-auto text-xs">
                      {JSON.stringify(row.value, null, 2)}
                    </pre>
                  </div>
                  {can("global_config.manage") && !row.is_current && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={cfg.reason.trim().length < 3}
                      onClick={() => rollback(Number(row.version))}
                    >
                      Rollback
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    );
  return (
    <TenantEntitlementControls
      can={can}
      orgId={orgId}
      setOrgId={setOrgId}
      tenant={tenant}
      products={products}
      modules={modules}
      solutions={solutions}
      ent={ent}
      setEnt={setEnt}
      saveEntitlement={saveEntitlement}
    />
  );
}
function TenantEntitlementControls({
  can,
  orgId,
  setOrgId,
  tenant,
  products,
  modules,
  solutions,
  ent,
  setEnt,
  saveEntitlement,
}: any) {
  const rows = (tenant.data?.entitlements ?? []) as Row[];
  return (
    <div className="space-y-4">
      <section className="rounded-xl border bg-card p-5">
        <h2 className="font-semibold">Tenant entitlement assignment</h2>
        <label className="mt-3 block text-sm">
          Organization ID
          <input
            type="number"
            min="1"
            className={input}
            value={orgId}
            onChange={(e) => setOrgId(e.target.value)}
          />
        </label>
      </section>
      {orgId && (
        <>
          <Panel
            title="Effective plan and overrides"
            rows={rows}
            loading={tenant.isPending}
            error={tenant.error}
            columns={["entitlement_key", "enabled", "limit_value", "source"]}
            edit={
              can("tenant_entitlements.manage")
                ? (r) => {
                    const o = r.override ?? {};
                    setEnt({
                      key: String(r.entitlement_key),
                      enabled: Boolean(o.enabled ?? r.enabled),
                      limit: String(o.limit_value ?? r.limit_value ?? ""),
                      source: String(o.source ?? "manual"),
                      reason: "Approved customer entitlement update",
                      starts: o.starts_at ? String(o.starts_at).slice(0, 16) : "",
                      expires: o.expires_at ? String(o.expires_at).slice(0, 16) : "",
                    });
                  }
                : undefined
            }
          />
          {can("tenant_entitlements.manage") && (
            <form onSubmit={saveEntitlement} className="space-y-3 rounded-xl border bg-card p-5">
              <h2 className="font-semibold">Assign or edit product/module entitlement</h2>
              <label className="block text-sm">
                Product or module
                <select
                  required
                  className={input}
                  value={ent.key}
                  onChange={(e) => setEnt({ ...ent, key: e.target.value })}
                >
                  <option value="">Choose a catalogue entitlement</option>
                  <optgroup label="Products">
                    {(products.data ?? []).map((p: Row) => (
                      <option key={String(p.product_key)} value={String(p.product_key)}>
                        {String(p.name)} · {String(p.product_key)}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Integrated solution categories">
                    {(solutions.data ?? []).map((s: Row) => (
                      <option key={String(s.key)} value={String(s.key)}>
                        {String(s.name)}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Internal capabilities">
                    {(modules.data ?? []).map((m: Row) => (
                      <option key={String(m.module_key)} value={String(m.module_key)}>
                        {String(m.name)} · {String(m.module_key)}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={ent.enabled}
                  onChange={(e) => setEnt({ ...ent, enabled: e.target.checked })}
                />{" "}
                Enabled (unchecked explicitly denies)
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  label="Limit (optional)"
                  required={false}
                  type="number"
                  value={ent.limit}
                  onChange={(v) => setEnt({ ...ent, limit: v })}
                />
                <label className="text-sm">
                  Source
                  <select
                    className={input}
                    value={ent.source}
                    onChange={(e) => setEnt({ ...ent, source: e.target.value })}
                  >
                    <option value="manual">Manual</option>
                    <option value="contract">Contract</option>
                  </select>
                </label>
                <Field
                  label="Starts at (local, optional)"
                  required={false}
                  type="datetime-local"
                  value={ent.starts}
                  onChange={(v) => setEnt({ ...ent, starts: v })}
                />
                <Field
                  label="Expires at (local, optional)"
                  required={false}
                  type="datetime-local"
                  value={ent.expires}
                  onChange={(v) => setEnt({ ...ent, expires: v })}
                />
              </div>
              <Field
                label="Reason"
                value={ent.reason}
                onChange={(v) => setEnt({ ...ent, reason: v })}
              />
              <Button type="submit" disabled={!orgId || !ent.key}>
                Save entitlement
              </Button>
            </form>
          )}
        </>
      )}
    </div>
  );
}
