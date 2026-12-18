import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Boxes,
  BookOpen,
  Building2,
  CheckCircle2,
  Lock,
  Package,
  Plus,
  Search,
  ShieldAlert,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { describeApiError } from "@/lib/api";
import {
  checkModuleRemoval,
  productCentreApi,
  resolveModuleWithDependencies,
  type EducationModuleItem,
  type ProductCentreCatalog,
  type ProvisionedClientDetail,
  type ProvisionedClientSummary,
  type ServicePackageItem,
} from "@/lib/product-centre";
import { ClientProvisioningWizard } from "@/components/superadmin/ClientProvisioningWizard";
import { ClientSetupGuide } from "@/components/superadmin/ClientSetupGuide";

type Props = {
  canManage: boolean;
};

type CentreTab = "clients" | "guide" | "products" | "packages";

export function ProductClientCentrePanel({ canManage }: Props) {
  const [subTab, setSubTab] = useState<CentreTab>("clients");
  const [catalog, setCatalog] = useState<ProductCentreCatalog | null>(null);
  const [clients, setClients] = useState<ProvisionedClientSummary[]>([]);
  const [selectedClientId, setSelectedClientId] = useState<number | null>(null);
  const [clientDetail, setClientDetail] = useState<ProvisionedClientDetail | null>(null);
  const [showWizard, setShowWizard] = useState(false);

  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [instFilter, setInstFilter] = useState("");
  const [selectedProductKey, setSelectedProductKey] = useState<string | null>(null);

  // Editable package limits
  const [editingPackage, setEditingPackage] = useState<ServicePackageItem | null>(null);
  const [pkgMaxUsers, setPkgMaxUsers] = useState("");
  const [pkgMaxStudents, setPkgMaxStudents] = useState("");
  const [pkgStorageGb, setPkgStorageGb] = useState("");
  const [pkgTermMonths, setPkgTermMonths] = useState("12");

  // Editable client modules draft
  const [draftClientModules, setDraftClientModules] = useState<string[]>([]);
  const [clientModuleFeedback, setClientModuleFeedback] = useState<string | null>(null);
  const [brandingName, setBrandingName] = useState("");
  const [brandingColor, setBrandingColor] = useState("#b91c2b");
  const [brandingYear, setBrandingYear] = useState("2026");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [catRes, clientRes] = await Promise.all([
        productCentreApi.catalog(),
        productCentreApi.listClients({
          q: searchQuery || undefined,
          institution_type: instFilter || undefined,
        }),
      ]);
      setCatalog(catRes);
      setClients(clientRes.items);
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setLoading(false);
    }
  }, [searchQuery, instFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const loadClientDetail = useCallback(async (orgId: number) => {
    setSelectedClientId(orgId);
    setDetailLoading(true);
    setClientModuleFeedback(null);
    setNotice(null);
    try {
      const detail = await productCentreApi.getClientDetail(orgId);
      setClientDetail(detail);
      setDraftClientModules(detail.product_profile?.enabled_education_modules ?? []);
      setBrandingName(detail.product_profile?.display_name ?? detail.organization.name);
      setBrandingColor(detail.product_profile?.primary_color ?? "#b91c2b");
      setBrandingYear(detail.product_profile?.academic_year_label ?? "2026");
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const modulesByKey = useMemo(() => {
    const map = new Map<string, EducationModuleItem>();
    for (const m of catalog?.education_modules ?? []) map.set(m.key, m);
    return map;
  }, [catalog]);

  if (loading && !catalog) {
    return (
      <div role="status" className="rounded-xl border p-6 text-sm text-muted-foreground">
        Loading Product &amp; Client Management Centre…
      </div>
    );
  }

  if (error && !catalog) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-destructive/40 bg-destructive/5 p-4 text-sm"
      >
        {error}
      </div>
    );
  }

  if (!catalog) return null;

  if (showWizard) {
    return (
      <ClientProvisioningWizard
        catalog={catalog}
        onCancel={() => setShowWizard(false)}
        onProvisioned={(result) => {
          void loadAll();
          void loadClientDetail(result.organization_id);
        }}
      />
    );
  }

  function toggleDraftClientModule(mod: EducationModuleItem) {
    setClientModuleFeedback(null);
    if (!mod.selectable) {
      setClientModuleFeedback(`${mod.name} is ${mod.availability_status} and cannot be activated.`);
      return;
    }
    const active = draftClientModules.includes(mod.key);
    if (!active) {
      const next = resolveModuleWithDependencies(mod.key, draftClientModules, modulesByKey);
      const addedDeps = next.filter((k) => k !== mod.key && !draftClientModules.includes(k));
      setDraftClientModules(next);
      if (addedDeps.length) {
        setClientModuleFeedback(
          `Added required dependencies: ${addedDeps.map((k) => modulesByKey.get(k)?.name ?? k).join(", ")}.`,
        );
      }
    } else {
      const check = checkModuleRemoval(
        mod.key,
        draftClientModules,
        catalog?.education_modules ?? [],
      );
      if (!check.allowed) {
        setClientModuleFeedback(check.reason);
        return;
      }
      setDraftClientModules((prev) => prev.filter((k) => k !== mod.key));
    }
  }

  async function saveClientModules() {
    if (!selectedClientId) return;
    setSaving(true);
    setClientModuleFeedback(null);
    setNotice(null);
    try {
      const res = await productCentreApi.updateClientModules(selectedClientId, {
        enabled_modules: draftClientModules,
        auto_resolve_dependencies: false,
        reason: "Updated from Superadmin Product & Client Management Centre",
      });
      setNotice(
        `Saved ${res.enabled_education_modules.length} active modules. Historical tenant records remain intact.`,
      );
      await loadClientDetail(selectedClientId);
      await loadAll();
    } catch (cause) {
      setClientModuleFeedback(describeApiError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function handleClientPackageChange(nextPkg: string) {
    if (!selectedClientId) return;
    setSaving(true);
    setNotice(null);
    try {
      await productCentreApi.updateClientPackage(selectedClientId, {
        package_code: nextPkg,
        reason: `Package updated to ${nextPkg} via Superadmin Centre`,
      });
      setNotice(`Updated client subscription package to ${nextPkg}.`);
      await loadClientDetail(selectedClientId);
      await loadAll();
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function handleClientStatusToggle(targetStatus: "active" | "suspended") {
    if (!selectedClientId) return;
    setSaving(true);
    setNotice(null);
    try {
      await productCentreApi.updateClientStatus(selectedClientId, {
        status: targetStatus,
        reason: `Status changed to ${targetStatus} via Superadmin Centre`,
      });
      setNotice(`Client institution marked ${targetStatus}.`);
      await loadClientDetail(selectedClientId);
      await loadAll();
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function saveClientBranding() {
    if (!selectedClientId) return;
    setSaving(true);
    setNotice(null);
    try {
      await productCentreApi.updateClientProfile(selectedClientId, {
        display_name: brandingName.trim(),
        primary_color: brandingColor,
        academic_year_label: brandingYear.trim(),
        reason: "Updated branding & academic profile from Superadmin Centre",
      });
      setNotice("Updated client branding and academic profile.");
      await loadClientDetail(selectedClientId);
      await loadAll();
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setSaving(false);
    }
  }

  async function savePackageEdit() {
    if (!editingPackage) return;
    setSaving(true);
    setNotice(null);
    try {
      await productCentreApi.updatePackage(editingPackage.package_code, {
        max_users: pkgMaxUsers ? Number(pkgMaxUsers) : null,
        max_students: pkgMaxStudents ? Number(pkgMaxStudents) : null,
        storage_limit_gb: pkgStorageGb ? Number(pkgStorageGb) : null,
        subscription_term_months: Number(pkgTermMonths || 12),
        reason: "Service package limits updated by Superadmin",
      });
      setNotice(`Saved limits for ${editingPackage.name} package.`);
      setEditingPackage(null);
      await loadAll();
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setSaving(false);
    }
  }

  const selectedProduct = catalog.products.find((product) => product.product_key === selectedProductKey) ?? catalog.products[0] ?? null;
  const productModules = selectedProduct ? [...catalog.education_modules, ...catalog.healthcare_modules].filter((module) => module.product_key === selectedProduct.product_key) : [];

  return (
    <div className="space-y-5">
      {/* Header Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">
            Multi-Product SaaS Governance
          </p>
          <h3 className="text-xl font-bold">Product &amp; Client Management Centre</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage official product priority, Education module dependencies, service packages, and
            client tenant provisioning.
          </p>
        </div>
        {canManage && (
          <Button type="button" onClick={() => setShowWizard(true)}>
            <Plus className="size-4" /> Create New Client
          </Button>
        )}
      </div>

      {subTab === "clients" && (
        <section className="rounded-xl border border-primary/20 bg-primary/[0.03] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                Client delivery reference
              </p>
              <h3 className="mt-1 text-lg font-bold">OneCore implementation playbook</h3>
            </div>
            <a
              href="https://appkings.co.ke"
              target="_blank"
              rel="noreferrer"
              className="text-sm font-medium text-primary underline"
            >
              AppKings public reference
            </a>
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            AppKings’ public site highlights sector-specific products, client references and a
            contact/quote path. It does not publish its first-client setup records, so OneCore uses
            this transparent delivery sequence rather than claiming private AppKings procedures.
          </p>
          <ol className="mt-4 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
            {[
              [
                "Discover",
                "Record sector, organization structure, needs, users and success criteria.",
              ],
              ["Scope", "Agree products, modules, branches, integrations and subscription limits."],
              [
                "Provision",
                "Create the isolated tenant, administrator, roles, permissions and branding.",
              ],
              ["Configure", "Set up workflows and import validated client-owned data."],
              [
                "Accept",
                "Run client-led user acceptance, correct issues and train administrators.",
              ],
              ["Launch", "Record go-live approval, support contacts and the follow-up owner."],
            ].map(([title, detail], index) => (
              <li key={title} className="rounded-lg border bg-card p-3">
                <span className="font-semibold">
                  {index + 1}. {title}
                </span>
                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{detail}</p>
              </li>
            ))}
          </ol>
          <div className="mt-4">
            <Button type="button" variant="outline" onClick={() => setSubTab("guide")}>
              <BookOpen className="size-4" />
              Open the full client setup guide
            </Button>
          </div>
        </section>
      )}

      {/* Sub-navigation */}
      <div
        className="flex flex-wrap gap-2 border-b pb-3"
        role="tablist"
        aria-label="Product Centre sections"
      >
        {(
          [
            { id: "clients", label: "Clients & Provisioning", icon: Building2 },
            { id: "guide", label: "Client Setup Guide", icon: BookOpen },
            { id: "products", label: "Products & Modules", icon: Boxes },
            { id: "packages", label: "Service Packages", icon: Package },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = subTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSubTab(tab.id)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-semibold transition ${
                active
                  ? "border-primary bg-primary text-primary-foreground"
                  : "bg-card text-slate-700 hover:bg-muted/40"
              }`}
            >
              <Icon className="size-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {notice && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-300 bg-emerald-50/70 p-3 text-sm text-emerald-900">
          <CheckCircle2 className="size-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      {subTab === "guide" && <ClientSetupGuide catalog={catalog} />}

      {/* Products first; selecting a product reveals its registered modules. */}
      {subTab === "products" && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {catalog.products.map((prod) => {
              const active = selectedProduct?.product_key === prod.product_key;
              const moduleCount = [...catalog.education_modules, ...catalog.healthcare_modules].filter((module) => module.product_key === prod.product_key).length;
              return (
                <button key={prod.product_key} type="button" onClick={() => setSelectedProductKey(prod.product_key)} aria-pressed={active} className={`rounded-xl border p-4 text-left transition hover:border-primary ${active ? "border-primary bg-primary/[0.05] ring-1 ring-primary" : "bg-card"}`}>
                  <div className="flex items-start justify-between gap-2"><span className="font-semibold">{prod.name}</span><span className="text-xs text-muted-foreground">{moduleCount} modules</span></div>
                  <p className="mt-2 text-xs text-muted-foreground">{prod.description}</p>
                  <p className="mt-3 text-xs font-medium text-primary">{prod.available_for_provisioning ? "Available for provisioning" : "Planned"}</p>
                </button>
              );
            })}
          </div>
          {selectedProduct && (
            <section className="space-y-3 rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Selected product</p><h4 className="text-lg font-bold">{selectedProduct.name}</h4></div><span className="text-xs text-muted-foreground">{productModules.length} registered modules</span></div>
              {productModules.length ? (
                <div className="divide-y rounded-lg border">
                  {productModules.map((module) => (
                    <article key={module.key} className="flex flex-wrap items-start justify-between gap-2 p-3"><div className="min-w-0"><h5 className="text-sm font-semibold">{module.name}</h5><p className="mt-1 text-xs text-muted-foreground">{module.description}</p></div><span className="shrink-0 text-xs text-muted-foreground">{module.availability_status === "available" ? "Available" : "Not yet available"}</span></article>
                  ))}
                </div>
              ) : (
                <p className="rounded-lg border border-dashed p-5 text-sm text-muted-foreground">No modules are registered for this product yet. Modules will appear here when they are implemented and added to this product.</p>
              )}
            </section>
          )}
        </div>
      )}

      {/* SUBTAB 3: Service Packages */}
      {subTab === "packages" && (
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {catalog.service_packages.map((pkg) => (
              <article key={pkg.package_code} className="rounded-xl border bg-card p-5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h4 className="text-base font-bold">{pkg.name}</h4>
                    <p className="font-mono text-xs text-muted-foreground">{pkg.package_code}</p>
                  </div>
                  {canManage && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setEditingPackage(pkg);
                        setPkgMaxUsers(pkg.max_users ? String(pkg.max_users) : "");
                        setPkgMaxStudents(pkg.max_students ? String(pkg.max_students) : "");
                        setPkgStorageGb(pkg.storage_limit_gb ? String(pkg.storage_limit_gb) : "");
                        setPkgTermMonths(String(pkg.subscription_term_months));
                      }}
                    >
                      Configure
                    </Button>
                  )}
                </div>
                <p className="mt-2 text-xs text-muted-foreground">{pkg.description}</p>
                <dl className="mt-4 space-y-1.5 border-t pt-3 text-xs tabular-nums">
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Included Modules</dt>
                    <dd className="font-semibold">{pkg.included_modules.length}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Max Users</dt>
                    <dd className="font-semibold">{pkg.max_users ?? "Unlimited"}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Max Students/Learners</dt>
                    <dd className="font-semibold">{pkg.max_students ?? "Unlimited"}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Storage Limit</dt>
                    <dd className="font-semibold">{pkg.storage_limit_gb ?? "Custom"} GB</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Support SLA</dt>
                    <dd className="font-semibold capitalize">{pkg.support_level}</dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>

          {editingPackage && (
            <div className="rounded-xl border border-primary/40 bg-card p-5 space-y-4">
              <h4 className="font-semibold">Configure Package: {editingPackage.name}</h4>
              <div className="grid gap-3 sm:grid-cols-4">
                <div>
                  <label className="text-xs font-medium" htmlFor="pkg-max-users">
                    Max Users
                  </label>
                  <input
                    id="pkg-max-users"
                    type="number"
                    min={1}
                    value={pkgMaxUsers}
                    onChange={(e) => setPkgMaxUsers(e.target.value)}
                    placeholder="Unlimited"
                    className="mt-1 w-full rounded-lg border px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium" htmlFor="pkg-max-students">
                    Max Students
                  </label>
                  <input
                    id="pkg-max-students"
                    type="number"
                    min={1}
                    value={pkgMaxStudents}
                    onChange={(e) => setPkgMaxStudents(e.target.value)}
                    placeholder="Unlimited"
                    className="mt-1 w-full rounded-lg border px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium" htmlFor="pkg-storage">
                    Storage (GB)
                  </label>
                  <input
                    id="pkg-storage"
                    type="number"
                    min={1}
                    value={pkgStorageGb}
                    onChange={(e) => setPkgStorageGb(e.target.value)}
                    className="mt-1 w-full rounded-lg border px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium" htmlFor="pkg-term">
                    Term (Months)
                  </label>
                  <input
                    id="pkg-term"
                    type="number"
                    min={1}
                    value={pkgTermMonths}
                    onChange={(e) => setPkgTermMonths(e.target.value)}
                    className="mt-1 w-full rounded-lg border px-3 py-1.5 text-sm"
                  />
                </div>
              </div>
              <div className="flex gap-2">
                <Button type="button" onClick={() => void savePackageEdit()} disabled={saving}>
                  Save Package Limits
                </Button>
                <Button type="button" variant="outline" onClick={() => setEditingPackage(null)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* SUBTAB 4: Provisioned Clients & Post-Provisioning Manager */}
      {subTab === "clients" && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
          {/* Client Directory List */}
          <div className="space-y-3 rounded-xl border bg-card p-4">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search clients by name or slug…"
                  aria-label="Search provisioned clients"
                  className="w-full rounded-lg border py-1.5 pr-3 pl-8 text-sm"
                />
              </div>
              <select
                aria-label="Filter institution type"
                value={instFilter}
                onChange={(e) => setInstFilter(e.target.value)}
                className="rounded-lg border bg-white px-2.5 py-1.5 text-sm"
              >
                <option value="">All Institution Types</option>
                {catalog.institution_types.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>

            {clients.length === 0 ? (
              <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
                No provisioned clients found. Click &ldquo;Create New Client&rdquo; to launch the
                8-step setup wizard.
              </div>
            ) : (
              <div className="divide-y rounded-lg border">
                {clients.map((client) => {
                  const selected = selectedClientId === client.organization_id;
                  return (
                    <button
                      key={client.organization_id}
                      type="button"
                      onClick={() => void loadClientDetail(client.organization_id)}
                      className={`flex w-full items-start justify-between gap-3 p-3 text-left transition ${
                        selected ? "bg-primary/5" : "hover:bg-muted/30"
                      }`}
                    >
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-sm">{client.name}</p>
                        <p className="text-xs text-muted-foreground">
                          {client.institution_type_label} · {client.package_code ?? "legacy"} ·{" "}
                          <span className="tabular-nums">
                            {client.enabled_module_count} modules
                          </span>
                        </p>
                      </div>
                      <span
                        className={`text-xs font-semibold ${
                          client.is_active ? "text-emerald-700" : "text-destructive"
                        }`}
                      >
                        {client.is_active ? "Active" : "Suspended"}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Client Detail Manager */}
          <div className="space-y-4 rounded-xl border bg-card p-5">
            {!selectedClientId ? (
              <div className="flex min-h-[260px] flex-col items-center justify-center text-center text-sm text-muted-foreground">
                <Building2 className="mb-2 size-6 text-slate-400" />
                Select a client institution from the directory to manage modules, package limits,
                branding, lifecycle status, and usage metrics.
              </div>
            ) : detailLoading ? (
              <p role="status" className="text-sm text-muted-foreground">
                Loading client environment details…
              </p>
            ) : clientDetail ? (
              <div className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b pb-4">
                  <div>
                    <h4 className="text-lg font-bold">{clientDetail.organization.name}</h4>
                    <p className="font-mono text-xs text-muted-foreground">
                      ID #{clientDetail.organization.id} · {clientDetail.organization.slug} ·{" "}
                      {clientDetail.product_profile?.institution_type ?? "legacy"}
                    </p>
                  </div>
                  {canManage && (
                    <Button
                      type="button"
                      variant={clientDetail.organization.is_active ? "destructive" : "default"}
                      size="sm"
                      disabled={saving}
                      onClick={() =>
                        void handleClientStatusToggle(
                          clientDetail.organization.is_active ? "suspended" : "active",
                        )
                      }
                    >
                      <ShieldAlert className="size-3.5" />
                      {clientDetail.organization.is_active ? "Suspend Client" : "Activate Client"}
                    </Button>
                  )}
                </div>

                {/* Usage Metrics */}
                <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                  {(
                    [
                      ["Users", clientDetail.usage.active_users],
                      ["Branches", clientDetail.usage.branches],
                      ["Learners", clientDetail.usage.students_learners],
                      ["Classes", clientDetail.usage.classes],
                      ["Depts", clientDetail.usage.departments],
                      ["Programmes", clientDetail.usage.programmes],
                    ] as const
                  ).map(([label, val]) => (
                    <div key={label} className="rounded-lg border p-2.5 text-center">
                      <p className="text-[11px] text-muted-foreground">{label}</p>
                      <p className="text-base font-bold tabular-nums">{val}</p>
                    </div>
                  ))}
                </div>

                {/* Branding & Package Bar */}
                {clientDetail.product_profile && (
                  <div className="grid gap-3 rounded-lg border bg-muted/20 p-3.5 sm:grid-cols-4">
                    <div>
                      <label className="text-[11px] font-medium" htmlFor="detail-pkg">
                        Service Package
                      </label>
                      <select
                        id="detail-pkg"
                        disabled={!canManage || saving}
                        value={clientDetail.product_profile.package_code}
                        onChange={(e) => void handleClientPackageChange(e.target.value)}
                        className="mt-1 w-full rounded-md border bg-white px-2.5 py-1.5 text-xs"
                      >
                        {catalog.service_packages.map((p) => (
                          <option key={p.package_code} value={p.package_code}>
                            {p.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-[11px] font-medium" htmlFor="detail-name">
                        Display Name
                      </label>
                      <input
                        id="detail-name"
                        disabled={!canManage}
                        value={brandingName}
                        onChange={(e) => setBrandingName(e.target.value)}
                        className="mt-1 w-full rounded-md border bg-white px-2.5 py-1.5 text-xs"
                      />
                    </div>
                    <div>
                      <label className="text-[11px] font-medium" htmlFor="detail-ay">
                        Academic Year
                      </label>
                      <input
                        id="detail-ay"
                        disabled={!canManage}
                        value={brandingYear}
                        onChange={(e) => setBrandingYear(e.target.value)}
                        className="mt-1 w-full rounded-md border bg-white px-2.5 py-1.5 text-xs"
                      />
                    </div>
                    <div className="flex items-end gap-2">
                      <div className="flex-1">
                        <label className="text-[11px] font-medium" htmlFor="detail-color">
                          Brand Color
                        </label>
                        <input
                          id="detail-color"
                          type="color"
                          disabled={!canManage}
                          value={brandingColor}
                          onChange={(e) => setBrandingColor(e.target.value)}
                          className="mt-1 h-8 w-full rounded border bg-white p-0.5"
                        />
                      </div>
                      {canManage && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={saving}
                          onClick={() => void saveClientBranding()}
                        >
                          Save
                        </Button>
                      )}
                    </div>
                  </div>
                )}

                {/* Post-Provisioning Module Activation */}
                {clientDetail.product_profile ? (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h5 className="text-sm font-semibold">
                          Client Module Management ({draftClientModules.length} active)
                        </h5>
                        <p className="text-xs text-muted-foreground">
                          Deactivating a module hides its navigation and blocks API routes while
                          preserving all historical data.
                        </p>
                      </div>
                      {canManage && (
                        <Button
                          type="button"
                          size="sm"
                          disabled={saving}
                          onClick={() => void saveClientModules()}
                        >
                          {saving ? "Saving…" : "Save Module Changes"}
                        </Button>
                      )}
                    </div>

                    {clientModuleFeedback && (
                      <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50/70 p-3 text-xs text-amber-950">
                        <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                        <span>{clientModuleFeedback}</span>
                      </div>
                    )}

                    <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                      {catalog.education_modules.map((mod) => {
                        const checked = draftClientModules.includes(mod.key);
                        return (
                          <label
                            key={mod.key}
                            className={`flex items-start gap-2.5 rounded-lg border p-2.5 text-xs ${
                              !mod.selectable ? "bg-muted/40 opacity-60" : ""
                            }`}
                          >
                            <input
                              type="checkbox"
                              aria-label={mod.name}
                              className="mt-0.5"
                              checked={checked}
                              disabled={!canManage || !mod.selectable || mod.mandatory}
                              onChange={() => toggleDraftClientModule(mod)}
                            />
                            <div className="flex-1">
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold">{mod.name}</span>
                                <span className="text-[11px] text-muted-foreground">
                                  {mod.mandatory ? (
                                    <span className="inline-flex items-center gap-1">
                                      <Lock className="size-3" /> Mandatory
                                    </span>
                                  ) : mod.selectable ? (
                                    mod.key
                                  ) : (
                                    "Unavailable"
                                  )}
                                </span>
                              </div>
                              {mod.dependencies.length > 0 && (
                                <p className="text-[11px] text-muted-foreground">
                                  Requires: {mod.dependencies.join(", ")}
                                </p>
                              )}
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  <p className="rounded-lg border border-dashed p-4 text-xs text-muted-foreground">
                    This organization was created prior to the Product Centre and has no tenant
                    product profile yet.
                  </p>
                )}

                {/* Recent Audit Logs */}
                <div className="space-y-2 border-t pt-3">
                  <h5 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Recent Client Audit Events
                  </h5>
                  {clientDetail.audit_logs.length === 0 ? (
                    <p className="text-xs text-muted-foreground">No audit events recorded yet.</p>
                  ) : (
                    <div className="max-h-36 space-y-1.5 overflow-y-auto text-xs">
                      {clientDetail.audit_logs.slice(0, 8).map((ev) => (
                        <div
                          key={ev.id}
                          className="flex justify-between gap-3 rounded border px-2.5 py-1.5"
                        >
                          <span className="font-medium">{ev.action}</span>
                          <span className="truncate text-muted-foreground">{ev.detail}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
