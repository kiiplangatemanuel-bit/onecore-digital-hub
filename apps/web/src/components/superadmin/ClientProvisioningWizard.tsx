import { useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  CheckCircle2,
  Copy,
  GraduationCap,
  Layers,
  Lock,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { describeApiError } from "@/lib/api";
import {
  checkModuleRemoval,
  productCentreApi,
  resolveModuleWithDependencies,
  type ClientProvisionResult,
  type EducationModuleItem,
  type ProductCentreCatalog,
} from "@/lib/product-centre";

type Props = {
  catalog: ProductCentreCatalog;
  onCancel: () => void;
  onProvisioned: (result: ClientProvisionResult) => void;
};

const STEPS = [
  { id: 1, title: "Select Product" },
  { id: 2, title: "Institution Type" },
  { id: 3, title: "Select Modules" },
  { id: 4, title: "Service Package" },
  { id: 5, title: "Client & Branding" },
  { id: 6, title: "Academic Structure" },
  { id: 7, title: "Client Admin" },
  { id: 8, title: "Review & Provision" },
];

function slugifyName(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
}

function splitCsvLines(value: string): string[] {
  return value
    .split(/[\n,]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function ClientProvisioningWizard({ catalog, onCancel, onProvisioned }: Props) {
  const [step, setStep] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [moduleFeedback, setModuleFeedback] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [completed, setCompleted] = useState<ClientProvisionResult | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);

  const defaultInst = catalog.institution_types[0];
  const [productKey, setProductKey] = useState("onecore-education");
  const [institutionType, setInstitutionType] = useState(defaultInst?.key ?? "junior_school");
  const [customInstitutionName, setCustomInstitutionName] = useState("");
  const [selectedModules, setSelectedModules] = useState<string[]>(
    defaultInst?.default_modules ?? catalog.mandatory_education_modules,
  );
  const [packageCode, setPackageCode] = useState("standard");

  // Package / custom overrides
  const [maxUsers, setMaxUsers] = useState<string>("100");
  const [maxStudents, setMaxStudents] = useState<string>("1500");
  const [storageGb, setStorageGb] = useState<string>("50");
  const [termMonths, setTermMonths] = useState<string>("12");

  // Step 5: Client Details & Branding
  const [name, setName] = useState("");
  const [legalName, setLegalName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugManuallyEdited, setSlugManuallyEdited] = useState(false);
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [country, setCountry] = useState("KE");
  const [countyRegion, setCountyRegion] = useState("");
  const [currency, setCurrency] = useState("KES");
  const [timezone, setTimezone] = useState("Africa/Nairobi");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [logoUrl, setLogoUrl] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#b91c2b");
  const [secondaryColor, setSecondaryColor] = useState("#0f172a");
  const [defaultLanguage, setDefaultLanguage] = useState("en");
  const [primaryBranchCode, setPrimaryBranchCode] = useState("MAIN");
  const [primaryBranchName, setPrimaryBranchName] = useState("Main Campus");

  // Step 6: Institution-specific Academic Structure
  const [academicYearLabel, setAcademicYearLabel] = useState("2026");
  const [calendarCycleType, setCalendarCycleType] = useState(
    defaultInst?.default_calendar_type ?? "terms",
  );
  const [periodNamesText, setPeriodNamesText] = useState(
    (defaultInst?.default_period_names ?? ["Term 1", "Term 2", "Term 3"]).join(", "),
  );
  const [gradingSystem, setGradingSystem] = useState(defaultInst?.default_grading_system ?? "cbc");
  const [gradesText, setGradesText] = useState(
    (defaultInst?.recommended_structure.grades ?? ["Grade 7", "Grade 8", "Grade 9"]).join(", "),
  );
  const [streamsText, setStreamsText] = useState(
    (defaultInst?.recommended_structure.streams ?? ["East", "West"]).join(", "),
  );
  const [facultiesText, setFacultiesText] = useState(
    (defaultInst?.recommended_structure.faculties ?? []).join(", "),
  );
  const [departmentsText, setDepartmentsText] = useState(
    (defaultInst?.recommended_structure.departments ?? []).join(", "),
  );
  const [programmesText, setProgrammesText] = useState(
    (defaultInst?.recommended_structure.programmes ?? []).join(", "),
  );

  // Step 7: First Client Admin
  const [adminFullName, setAdminFullName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPhone, setAdminPhone] = useState("");

  const [idempotencyKey] = useState(
    () => `wiz-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  );

  const modulesByKey = useMemo(() => {
    const map = new Map<string, EducationModuleItem>();
    for (const m of catalog.education_modules) map.set(m.key, m);
    return map;
  }, [catalog.education_modules]);

  const currentInst = useMemo(
    () =>
      catalog.institution_types.find((item) => item.key === institutionType) ??
      catalog.institution_types[0],
    [catalog.institution_types, institutionType],
  );

  const selectedPkg = useMemo(
    () =>
      catalog.service_packages.find((pkg) => pkg.package_code === packageCode) ??
      catalog.service_packages[0],
    [catalog.service_packages, packageCode],
  );

  const isSchoolType =
    institutionType === "junior_school" ||
    institutionType === "senior_school" ||
    institutionType === "combined_school";
  const isUniversityType = institutionType === "university";

  function applyInstitutionDefaults(nextType: string) {
    setInstitutionType(nextType);
    const meta = catalog.institution_types.find((t) => t.key === nextType);
    if (!meta) return;
    setCalendarCycleType(meta.default_calendar_type);
    setPeriodNamesText(meta.default_period_names.join(", "));
    setGradingSystem(meta.default_grading_system);
    setGradesText((meta.recommended_structure.grades ?? []).join(", "));
    setStreamsText((meta.recommended_structure.streams ?? []).join(", "));
    setFacultiesText((meta.recommended_structure.faculties ?? []).join(", "));
    setDepartmentsText((meta.recommended_structure.departments ?? []).join(", "));
    setProgrammesText((meta.recommended_structure.programmes ?? []).join(", "));

    // Reselect recommended available modules for this institution type respecting package if needed
    const recommended = resolveMultiple(meta.default_modules, modulesByKey);
    setSelectedModules(recommended);
    setModuleFeedback(null);
  }

  function applyPackageSelection(code: string) {
    setPackageCode(code);
    const pkg = catalog.service_packages.find((p) => p.package_code === code);
    if (!pkg) return;
    setMaxUsers(pkg.max_users ? String(pkg.max_users) : "");
    setMaxStudents(pkg.max_students ? String(pkg.max_students) : "");
    setStorageGb(pkg.storage_limit_gb ? String(pkg.storage_limit_gb) : "");
    setTermMonths(String(pkg.subscription_term_months || 12));
    if (!pkg.permitted_modules.includes("*")) {
      const permitted = new Set(pkg.permitted_modules);
      setSelectedModules((prev) =>
        resolveMultiple(
          prev.filter((m) => permitted.has(m)),
          modulesByKey,
        ),
      );
    }
  }

  function toggleModule(mod: EducationModuleItem) {
    setModuleFeedback(null);
    if (!mod.selectable) {
      setModuleFeedback(
        `${mod.name} is ${mod.availability_status} (${mod.implementation_status}).`,
      );
      return;
    }
    const currentlyActive = selectedModules.includes(mod.key);
    if (!currentlyActive) {
      if (
        selectedPkg &&
        !selectedPkg.permitted_modules.includes("*") &&
        !selectedPkg.permitted_modules.includes(mod.key)
      ) {
        setModuleFeedback(
          `${mod.name} is not included in the ${selectedPkg.name} package. Upgrade the package or choose Custom in Step 4.`,
        );
        return;
      }
      const next = resolveModuleWithDependencies(mod.key, selectedModules, modulesByKey);
      const addedDeps = next.filter((k) => k !== mod.key && !selectedModules.includes(k));
      setSelectedModules(next);
      if (addedDeps.length > 0) {
        const names = addedDeps.map((k) => modulesByKey.get(k)?.name ?? k).join(", ");
        setModuleFeedback(`Automatically enabled required dependencies for ${mod.name}: ${names}.`);
      }
    } else {
      const check = checkModuleRemoval(mod.key, selectedModules, catalog.education_modules);
      if (!check.allowed) {
        setModuleFeedback(check.reason);
        return;
      }
      setSelectedModules((prev) => prev.filter((k) => k !== mod.key));
    }
  }

  function selectAllAvailable() {
    const permitted =
      selectedPkg && !selectedPkg.permitted_modules.includes("*")
        ? new Set(selectedPkg.permitted_modules)
        : null;
    const all = catalog.education_modules
      .filter((m) => m.selectable && (!permitted || permitted.has(m.key)))
      .map((m) => m.key);
    setSelectedModules(resolveMultiple(all, modulesByKey));
    setModuleFeedback(
      "Selected all verified available Education modules permitted by your package.",
    );
  }

  function selectRecommendedForInstitution() {
    const base = currentInst?.default_modules ?? catalog.mandatory_education_modules;
    setSelectedModules(resolveMultiple(base, modulesByKey));
    setModuleFeedback(
      `Applied recommended module bundle for ${currentInst?.name ?? institutionType}.`,
    );
  }

  function selectMandatoryOnly() {
    setSelectedModules([...catalog.mandatory_education_modules].sort());
    setModuleFeedback("Selected only mandatory OneCore Education foundation modules.");
  }

  function canAdvanceFrom(currentStep: number): string | null {
    if (currentStep === 1 && productKey !== "onecore-education") {
      return "Only OneCore Education is currently available for provisioning.";
    }
    if (
      currentStep === 2 &&
      institutionType === "custom" &&
      customInstitutionName.trim().length < 2
    ) {
      return "Please provide a name for the custom institution type.";
    }
    if (currentStep === 5) {
      if (name.trim().length < 2)
        return "Institution display name is required (at least 2 characters).";
      if (!/^[a-z0-9-]+$/.test(slug.trim())) {
        return "Tenant slug must contain lowercase letters, numbers, and hyphens only.";
      }
      if (!/^[A-Z]{2}$/.test(country.trim()))
        return "Country must be a 2-letter ISO code (e.g. KE).";
      if (!/^[A-Z]{3}$/.test(currency.trim()))
        return "Currency must be a 3-letter ISO code (e.g. KES).";
    }
    if (currentStep === 7) {
      if (adminFullName.trim().length < 2) return "Client administrator full name is required.";
      if (!adminEmail.includes("@")) return "Valid administrator email address is required.";
    }
    return null;
  }

  function handleNext() {
    const err = canAdvanceFrom(step);
    if (err) {
      setError(err);
      return;
    }
    setError(null);
    setStep((prev) => Math.min(8, prev + 1));
  }

  async function handleProvision() {
    setError(null);
    for (const s of [1, 2, 5, 7]) {
      const checkErr = canAdvanceFrom(s);
      if (checkErr) {
        setError(checkErr);
        setStep(s);
        return;
      }
    }

    const structureConfig: Record<string, unknown> = {};
    if (gradesText.trim()) structureConfig.grades = splitCsvLines(gradesText);
    if (streamsText.trim()) structureConfig.streams = splitCsvLines(streamsText);
    if (facultiesText.trim()) structureConfig.faculties = splitCsvLines(facultiesText);
    if (departmentsText.trim()) structureConfig.departments = splitCsvLines(departmentsText);
    if (programmesText.trim()) structureConfig.programmes = splitCsvLines(programmesText);

    setSubmitting(true);
    try {
      const res = await productCentreApi.provisionClient({
        idempotency_key: idempotencyKey,
        product_key: productKey,
        institution_type: institutionType,
        custom_institution_type_name: customInstitutionName.trim(),
        selected_modules: selectedModules,
        auto_resolve_dependencies: true,
        package_code: packageCode,
        custom_limits: {
          max_users: maxUsers ? Number(maxUsers) : null,
          max_students: maxStudents ? Number(maxStudents) : null,
          storage_limit_gb: storageGb ? Number(storageGb) : null,
          subscription_term_months: termMonths ? Number(termMonths) : 12,
        },
        name: name.trim(),
        legal_name: legalName.trim() || name.trim(),
        slug: slug.trim().toLowerCase(),
        registration_number: registrationNumber.trim(),
        country: country.trim().toUpperCase(),
        county_region: countyRegion.trim(),
        currency: currency.trim().toUpperCase(),
        timezone: timezone.trim(),
        contact_email: contactEmail.trim(),
        contact_phone: contactPhone.trim(),
        website_url: websiteUrl.trim(),
        logo_url: logoUrl.trim(),
        primary_color: primaryColor,
        secondary_color: secondaryColor,
        default_language: defaultLanguage.trim(),
        academic_year_label: academicYearLabel.trim(),
        calendar_cycle_type: calendarCycleType,
        period_names: splitCsvLines(periodNamesText),
        grading_system: gradingSystem,
        academic_structure_config: structureConfig,
        admin_full_name: adminFullName.trim(),
        admin_email: adminEmail.trim().toLowerCase(),
        admin_phone: adminPhone.trim(),
        primary_branch_code: primaryBranchCode.trim().toUpperCase() || "MAIN",
        primary_branch_name: primaryBranchName.trim() || "Main Campus",
      });
      setCompleted(res);
      onProvisioned(res);
    } catch (cause) {
      setError(describeApiError(cause));
    } finally {
      setSubmitting(false);
    }
  }

  if (completed) {
    return (
      <section
        className="space-y-5 rounded-xl border bg-card p-6"
        aria-label="Provisioning complete"
      >
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 size-6 shrink-0 text-emerald-600" />
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
              Tenant environment provisioned
            </p>
            <h3 className="text-xl font-bold">{completed.name} is live on OneCore Education</h3>
            <p className="mt-1 text-sm text-muted-foreground">
              Organization #{completed.organization_id} ({completed.slug}) provisioned with{" "}
              <span className="font-semibold tabular-nums">
                {completed.enabled_education_modules.length}
              </span>{" "}
              active modules on the <span className="font-semibold">{completed.package_code}</span>{" "}
              package.
            </p>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Academic Periods</p>
            <p className="mt-1 text-lg font-semibold tabular-nums">
              {completed.seeded_structure.periods_created}
            </p>
          </div>
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Classes / Streams</p>
            <p className="mt-1 text-lg font-semibold tabular-nums">
              {completed.seeded_structure.classes_created}
            </p>
          </div>
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Departments</p>
            <p className="mt-1 text-lg font-semibold tabular-nums">
              {completed.seeded_structure.departments_created}
            </p>
          </div>
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Programmes</p>
            <p className="mt-1 text-lg font-semibold tabular-nums">
              {completed.seeded_structure.programmes_created}
            </p>
          </div>
        </div>

        {completed.invitation_token ? (
          <div className="rounded-lg border border-amber-300 bg-amber-50/70 p-4 text-sm">
            <p className="font-semibold text-amber-950">
              One-time Administrator Invitation Token ({completed.administrator.email})
            </p>
            <p className="mt-1 text-xs text-amber-900">
              Share this single-use onboarding token securely with the client administrator. It is
              not logged or stored in plaintext.
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <code className="rounded border bg-white px-2.5 py-1 text-xs font-mono">
                {completed.invitation_token}
              </code>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  void navigator.clipboard?.writeText(completed.invitation_token ?? "");
                  setCopiedToken(true);
                }}
              >
                <Copy className="size-3.5" />
                {copiedToken ? "Copied" : "Copy token"}
              </Button>
            </div>
          </div>
        ) : (
          <div className="rounded-lg border bg-muted/30 p-4 text-sm">
            Existing user <strong>{completed.administrator.email}</strong> was assigned as
            Organization Administrator.
          </div>
        )}

        <div className="flex justify-end gap-2">
          <Button type="button" onClick={onCancel}>
            Return to Client Directory
          </Button>
        </div>
      </section>
    );
  }

  return (
    <section
      className="space-y-5 rounded-xl border bg-card p-5"
      aria-label="Guided client provisioning wizard"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">
            8-Step Client Provisioning
          </p>
          <h3 className="text-lg font-bold">Create New Client Institution</h3>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={onCancel}>
          Cancel setup
        </Button>
      </div>

      {/* Step Indicator */}
      <ol
        className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8"
        aria-label="Wizard progress"
      >
        {STEPS.map((item) => {
          const isCurrent = item.id === step;
          const isDone = item.id < step;
          return (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => {
                  if (item.id <= step) setStep(item.id);
                }}
                disabled={item.id > step}
                className={`flex w-full items-center gap-2 rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                  isCurrent
                    ? "border-primary bg-primary/5 font-semibold text-primary"
                    : isDone
                      ? "border-emerald-200 bg-emerald-50/50 text-emerald-900"
                      : "text-muted-foreground opacity-65"
                }`}
              >
                <span className="tabular-nums font-semibold">
                  {isDone ? <Check className="size-3.5 text-emerald-600" /> : `${item.id}.`}
                </span>
                <span className="truncate">{item.title}</span>
              </button>
            </li>
          );
        })}
      </ol>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Step 1: Select Product */}
      {step === 1 && (
        <div className="space-y-4">
          <div>
            <h4 className="font-semibold">Step 1: Select OneCore Product</h4>
            <p className="text-sm text-muted-foreground">
              OneCore Education is our Priority 1 commercial platform. Future products remain
              disabled until Education completes full release acceptance.
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {catalog.products.map((prod) => {
              const selected = productKey === prod.product_key;
              return (
                <button
                  key={prod.product_key}
                  type="button"
                  disabled={!prod.available_for_provisioning}
                  onClick={() => setProductKey(prod.product_key)}
                  className={`flex flex-col justify-between rounded-xl border p-4 text-left transition ${
                    selected && prod.available_for_provisioning
                      ? "border-primary bg-primary/5"
                      : prod.available_for_provisioning
                        ? "hover:border-slate-400"
                        : "cursor-not-allowed bg-muted/40 opacity-70"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-foreground">{prod.name}</span>
                      <span className="text-xs font-medium text-muted-foreground tabular-nums">
                        Priority {prod.development_priority} ·{" "}
                        {prod.available_for_provisioning ? "Active" : "Planned / Unavailable"}
                      </span>
                    </div>
                    <p className="mt-2 text-xs text-muted-foreground">{prod.description}</p>
                  </div>
                  <p className="mt-3 text-xs text-slate-600">{prod.notes}</p>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Step 2: Institution Type */}
      {step === 2 && (
        <div className="space-y-4">
          <div>
            <h4 className="font-semibold">Step 2: Select Education Institution Type</h4>
            <p className="text-sm text-muted-foreground">
              The selected institution model adapts academic structures, terminology, and
              recommended modules for this client.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {catalog.institution_types.map((inst) => {
              const active = institutionType === inst.key;
              return (
                <button
                  key={inst.key}
                  type="button"
                  onClick={() => applyInstitutionDefaults(inst.key)}
                  className={`rounded-xl border p-4 text-left transition ${
                    active ? "border-primary bg-primary/5" : "hover:border-slate-400"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold">{inst.name}</span>
                    <GraduationCap className="size-4 text-muted-foreground" />
                  </div>
                  <p className="mt-1.5 text-xs text-muted-foreground">{inst.description}</p>
                  <p className="mt-2 text-[11px] text-slate-600">
                    Structure: {inst.terminology.cohorts} · {inst.terminology.periods}
                  </p>
                </button>
              );
            })}
          </div>
          {institutionType === "custom" && (
            <div className="max-w-md space-y-1">
              <label className="text-xs font-medium" htmlFor="custom-inst-name">
                Custom Institution Type Label
              </label>
              <input
                id="custom-inst-name"
                value={customInstitutionName}
                onChange={(e) => setCustomInstitutionName(e.target.value)}
                placeholder="e.g. Aviation Training Academy"
                className="w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
          )}
        </div>
      )}

      {/* Step 3: Select Product-Specific Modules */}
      {step === 3 && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h4 className="font-semibold">
                Step 3: Select OneCore Education Modules ({selectedModules.length} selected)
              </h4>
              <p className="text-sm text-muted-foreground">
                Mandatory core modules remain locked. Unavailable or unimplemented modules cannot be
                activated.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={selectRecommendedForInstitution}
              >
                <Sparkles className="size-3.5" /> Recommended ({currentInst?.name})
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={selectAllAvailable}>
                Select All Available
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={selectMandatoryOnly}>
                Mandatory Only
              </Button>
            </div>
          </div>

          {moduleFeedback && (
            <div className="rounded-lg border border-amber-300 bg-amber-50/70 p-3 text-xs text-amber-950">
              {moduleFeedback}
            </div>
          )}

          <div className="space-y-4">
            {catalog.education_module_groups.map((group) => {
              const items = catalog.education_modules.filter((m) => m.group === group.key);
              if (!items.length) return null;
              return (
                <div key={group.key} className="rounded-xl border p-4">
                  <h5 className="mb-3 text-sm font-semibold">
                    {group.code}. {group.name}
                  </h5>
                  <div className="grid gap-2.5 md:grid-cols-2">
                    {items.map((mod) => {
                      const checked = selectedModules.includes(mod.key);
                      const relevant = mod.institution_types.includes(institutionType);
                      return (
                        <label
                          key={mod.key}
                          className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm ${
                            !mod.selectable
                              ? "cursor-not-allowed bg-muted/40 opacity-65"
                              : checked
                                ? "border-primary/60 bg-primary/5"
                                : "hover:bg-muted/20"
                          }`}
                        >
                          <input
                            type="checkbox"
                            aria-label={mod.name}
                            className="mt-1 size-4"
                            checked={checked}
                            disabled={!mod.selectable || mod.mandatory}
                            onChange={() => toggleModule(mod)}
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-medium text-foreground">{mod.name}</span>
                              <span className="text-[11px] font-medium text-muted-foreground">
                                {mod.mandatory ? (
                                  <span className="inline-flex items-center gap-1">
                                    <Lock className="size-3" /> Mandatory
                                  </span>
                                ) : !mod.selectable ? (
                                  `Unavailable (${mod.implementation_status.replaceAll("_", " ")})`
                                ) : mod.requires_configuration ? (
                                  "Requires configuration"
                                ) : relevant ? (
                                  "Optional · Fits type"
                                ) : (
                                  "Optional · Cross-type"
                                )}
                              </span>
                            </div>
                            <p className="mt-1 text-xs text-muted-foreground">{mod.description}</p>
                            {mod.dependencies.length > 0 && (
                              <p className="mt-1 text-[11px] text-slate-500">
                                Requires:{" "}
                                {mod.dependencies
                                  .map((dep) => modulesByKey.get(dep)?.name ?? dep)
                                  .join(", ")}
                              </p>
                            )}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Step 4: Service Package */}
      {step === 4 && (
        <div className="space-y-4">
          <div>
            <h4 className="font-semibold">Step 4: Select Service Package & Limits</h4>
            <p className="text-sm text-muted-foreground">
              Packages govern maximum users, student capacity, storage limits, support SLA, and
              permitted Education modules.
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-5">
            {catalog.service_packages.map((pkg) => {
              const active = packageCode === pkg.package_code;
              return (
                <button
                  key={pkg.package_code}
                  type="button"
                  onClick={() => applyPackageSelection(pkg.package_code)}
                  className={`rounded-xl border p-4 text-left transition ${
                    active ? "border-primary bg-primary/5" : "hover:border-slate-400"
                  }`}
                >
                  <p className="font-semibold">{pkg.name}</p>
                  <p className="mt-1 text-xs text-muted-foreground">{pkg.description}</p>
                  <dl className="mt-3 space-y-1 text-xs tabular-nums">
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Users</dt>
                      <dd className="font-medium">{pkg.max_users ?? "Unlimited"}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Students</dt>
                      <dd className="font-medium">{pkg.max_students ?? "Unlimited"}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Storage</dt>
                      <dd className="font-medium">
                        {pkg.storage_limit_gb ? `${pkg.storage_limit_gb} GB` : "Custom"}
                      </dd>
                    </div>
                  </dl>
                </button>
              );
            })}
          </div>
          <div className="grid gap-3 rounded-xl border bg-muted/20 p-4 sm:grid-cols-4">
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-max-users">
                Max Users
              </label>
              <input
                id="wiz-max-users"
                type="number"
                min={1}
                value={maxUsers}
                onChange={(e) => setMaxUsers(e.target.value)}
                placeholder="Unlimited"
                className="mt-1 w-full rounded-lg border bg-white px-3 py-1.5 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-max-students">
                Max Learners
              </label>
              <input
                id="wiz-max-students"
                type="number"
                min={1}
                value={maxStudents}
                onChange={(e) => setMaxStudents(e.target.value)}
                placeholder="Unlimited"
                className="mt-1 w-full rounded-lg border bg-white px-3 py-1.5 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-storage-gb">
                Storage (GB)
              </label>
              <input
                id="wiz-storage-gb"
                type="number"
                min={1}
                value={storageGb}
                onChange={(e) => setStorageGb(e.target.value)}
                className="mt-1 w-full rounded-lg border bg-white px-3 py-1.5 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-term-months">
                Term (Months)
              </label>
              <input
                id="wiz-term-months"
                type="number"
                min={1}
                value={termMonths}
                onChange={(e) => setTermMonths(e.target.value)}
                className="mt-1 w-full rounded-lg border bg-white px-3 py-1.5 text-sm tabular-nums"
              />
            </div>
          </div>
        </div>
      )}

      {/* Step 5: Client Details & Branding */}
      {step === 5 && (
        <div className="space-y-4">
          <h4 className="font-semibold">Step 5: Client Institution Details & Branding</h4>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-org-name">
                Institution Name *
              </label>
              <input
                id="wiz-org-name"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  if (!slugManuallyEdited) setSlug(slugifyName(e.target.value));
                }}
                placeholder="Greenfield Junior School"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-org-legal">
                Legal Registered Name
              </label>
              <input
                id="wiz-org-legal"
                value={legalName}
                onChange={(e) => setLegalName(e.target.value)}
                placeholder="Greenfield Education Trust"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-org-slug">
                Tenant Slug *
              </label>
              <input
                id="wiz-org-slug"
                value={slug}
                onChange={(e) => {
                  setSlugManuallyEdited(true);
                  setSlug(e.target.value.toLowerCase());
                }}
                placeholder="greenfield-junior"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-reg-no">
                Registration Number
              </label>
              <input
                id="wiz-reg-no"
                value={registrationNumber}
                onChange={(e) => setRegistrationNumber(e.target.value)}
                placeholder="MOE-REG-2026-001"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-country">
                Country (ISO-2)
              </label>
              <input
                id="wiz-country"
                value={country}
                onChange={(e) => setCountry(e.target.value.toUpperCase())}
                maxLength={2}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-county">
                County / Region
              </label>
              <input
                id="wiz-county"
                value={countyRegion}
                onChange={(e) => setCountyRegion(e.target.value)}
                placeholder="Nairobi"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-currency">
                Currency (ISO-3)
              </label>
              <input
                id="wiz-currency"
                value={currency}
                onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                maxLength={3}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-tz">
                Timezone (IANA)
              </label>
              <input
                id="wiz-tz"
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-lang">
                Default Language
              </label>
              <select
                id="wiz-lang"
                value={defaultLanguage}
                onChange={(e) => setDefaultLanguage(e.target.value)}
                className="mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm"
              >
                <option value="en">English (en)</option>
                <option value="sw">Kiswahili (sw)</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-email">
                Official Email
              </label>
              <input
                id="wiz-email"
                type="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-phone">
                Official Phone
              </label>
              <input
                id="wiz-phone"
                value={contactPhone}
                onChange={(e) => setContactPhone(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-website">
                Website URL
              </label>
              <input
                id="wiz-website"
                value={websiteUrl}
                onChange={(e) => setWebsiteUrl(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-logo">
                Logo URL
              </label>
              <input
                id="wiz-logo"
                value={logoUrl}
                onChange={(e) => setLogoUrl(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-primary-color">
                Primary Brand Color
              </label>
              <div className="mt-1 flex items-center gap-2">
                <input
                  id="wiz-primary-color"
                  type="color"
                  value={primaryColor}
                  onChange={(e) => setPrimaryColor(e.target.value)}
                  className="h-9 w-12 rounded border p-0.5"
                />
                <span className="font-mono text-xs">{primaryColor}</span>
              </div>
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-secondary-color">
                Secondary Brand Color
              </label>
              <div className="mt-1 flex items-center gap-2">
                <input
                  id="wiz-secondary-color"
                  type="color"
                  value={secondaryColor}
                  onChange={(e) => setSecondaryColor(e.target.value)}
                  className="h-9 w-12 rounded border p-0.5"
                />
                <span className="font-mono text-xs">{secondaryColor}</span>
              </div>
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-branch-code">
                Primary Campus Code
              </label>
              <input
                id="wiz-branch-code"
                value={primaryBranchCode}
                onChange={(e) => setPrimaryBranchCode(e.target.value.toUpperCase())}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-branch-name">
                Primary Campus Name
              </label>
              <input
                id="wiz-branch-name"
                value={primaryBranchName}
                onChange={(e) => setPrimaryBranchName(e.target.value)}
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>
      )}

      {/* Step 6: Institution-Specific Academic Configuration */}
      {step === 6 && (
        <div className="space-y-4">
          <div>
            <h4 className="font-semibold">
              Step 6: {currentInst?.name ?? "Institution"} Academic Configuration
            </h4>
            <p className="text-sm text-muted-foreground">
              Initial academic calendar and {isSchoolType ? "grade/stream" : "department/programme"}{" "}
              structure provisioned automatically for day-one operation.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-ay-label">
                Academic Year
              </label>
              <input
                id="wiz-ay-label"
                value={academicYearLabel}
                onChange={(e) => setAcademicYearLabel(e.target.value)}
                placeholder="2026 or 2026/2027"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-cycle">
                Calendar Cycle Type
              </label>
              <select
                id="wiz-cycle"
                value={calendarCycleType}
                onChange={(e) => setCalendarCycleType(e.target.value)}
                className="mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm"
              >
                <option value="terms">Terms</option>
                <option value="intakes">Intakes &amp; Terms</option>
                <option value="semesters">Semesters</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-grading">
                Grading System
              </label>
              <select
                id="wiz-grading"
                value={gradingSystem}
                onChange={(e) => setGradingSystem(e.target.value)}
                className="mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm"
              >
                <option value="cbc">CBC Competency Rubric</option>
                <option value="844">8-4-4 / KCSE Grade Points</option>
                <option value="percentage">Percentage &amp; Classification</option>
                <option value="competency">TVET CBET Competency</option>
                <option value="gpa_4">4.0 GPA Credit Scale</option>
              </select>
            </div>
          </div>

          <div>
            <label className="text-xs font-medium" htmlFor="wiz-periods">
              {currentInst?.terminology.periods ?? "Academic Periods"} (comma-separated)
            </label>
            <input
              id="wiz-periods"
              value={periodNamesText}
              onChange={(e) => setPeriodNamesText(e.target.value)}
              className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
            />
          </div>

          {isSchoolType || institutionType === "custom" ? (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs font-medium" htmlFor="wiz-grades">
                  Grades / Forms (comma-separated)
                </label>
                <textarea
                  id="wiz-grades"
                  rows={3}
                  value={gradesText}
                  onChange={(e) => setGradesText(e.target.value)}
                  className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium" htmlFor="wiz-streams">
                  Class Streams (comma-separated)
                </label>
                <textarea
                  id="wiz-streams"
                  rows={3}
                  value={streamsText}
                  onChange={(e) => setStreamsText(e.target.value)}
                  className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                />
              </div>
            </div>
          ) : null}

          {!isSchoolType ? (
            <div className="grid gap-3 sm:grid-cols-2">
              {isUniversityType && (
                <div className="sm:col-span-2">
                  <label className="text-xs font-medium" htmlFor="wiz-faculties">
                    Faculties / Schools (comma-separated)
                  </label>
                  <input
                    id="wiz-faculties"
                    value={facultiesText}
                    onChange={(e) => setFacultiesText(e.target.value)}
                    className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                  />
                </div>
              )}
              <div>
                <label className="text-xs font-medium" htmlFor="wiz-departments">
                  Academic Departments (comma-separated)
                </label>
                <textarea
                  id="wiz-departments"
                  rows={3}
                  value={departmentsText}
                  onChange={(e) => setDepartmentsText(e.target.value)}
                  className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium" htmlFor="wiz-programmes">
                  Initial Courses / Programmes (comma-separated)
                </label>
                <textarea
                  id="wiz-programmes"
                  rows={3}
                  value={programmesText}
                  onChange={(e) => setProgrammesText(e.target.value)}
                  className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                />
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Step 7: Client Administrator */}
      {step === 7 && (
        <div className="space-y-4">
          <div>
            <h4 className="font-semibold">Step 7: First Client Administrator Account</h4>
            <p className="text-sm text-muted-foreground">
              If the user exists on OneCore, they receive Organization Admin access immediately;
              otherwise a secure single-use invitation token is generated without storing hardcoded
              passwords.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-admin-name">
                Full Name *
              </label>
              <input
                id="wiz-admin-name"
                value={adminFullName}
                onChange={(e) => setAdminFullName(e.target.value)}
                placeholder="Jane Wanjiku"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-admin-email">
                Email Address *
              </label>
              <input
                id="wiz-admin-email"
                type="email"
                value={adminEmail}
                onChange={(e) => setAdminEmail(e.target.value)}
                placeholder="principal@institution.ac.ke"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium" htmlFor="wiz-admin-phone">
                Phone Number
              </label>
              <input
                id="wiz-admin-phone"
                value={adminPhone}
                onChange={(e) => setAdminPhone(e.target.value)}
                placeholder="+254700000000"
                className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
              />
            </div>
          </div>
        </div>
      )}

      {/* Step 8: Review & Provision */}
      {step === 8 && (
        <div className="space-y-4">
          <h4 className="font-semibold">Step 8: Review &amp; Provision Tenant Environment</h4>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="space-y-2 rounded-xl border p-4 text-sm">
              <div className="flex items-center gap-2 font-semibold">
                <Building2 className="size-4 text-primary" /> Institution &amp; Package
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Product</dt>
                  <dd className="font-medium">OneCore Education</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Institution Type</dt>
                  <dd className="font-medium">
                    {institutionType === "custom" ? customInstitutionName : currentInst?.name}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Institution Name</dt>
                  <dd className="font-medium">{name}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Slug</dt>
                  <dd className="font-mono">{slug}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Service Package</dt>
                  <dd className="font-medium">{selectedPkg?.name}</dd>
                </div>
              </dl>
            </div>
            <div className="space-y-2 rounded-xl border p-4 text-sm">
              <div className="flex items-center gap-2 font-semibold">
                <UserCheck className="size-4 text-primary" /> Administrator &amp; Academics
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Admin Name</dt>
                  <dd className="font-medium">{adminFullName}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Admin Email</dt>
                  <dd className="font-medium">{adminEmail}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Academic Year</dt>
                  <dd className="font-medium">{academicYearLabel}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Grading System</dt>
                  <dd className="font-medium">{gradingSystem.toUpperCase()}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted-foreground">Active Modules</dt>
                  <dd className="font-semibold tabular-nums">{selectedModules.length}</dd>
                </div>
              </dl>
            </div>
          </div>
          <div className="rounded-xl border bg-muted/20 p-4 text-xs text-muted-foreground">
            <div className="flex items-center gap-2 font-semibold text-foreground">
              <Layers className="size-4" /> Transactional Provisioning Guarantee
            </div>
            <p className="mt-1">
              Creates organization, primary branch, service subscription, active entitlements,
              institution academic calendar, initial{" "}
              {isSchoolType ? "classes/streams" : "departments/programmes"}, and administrator
              role/invitation atomically.
            </p>
          </div>
        </div>
      )}

      {/* Footer Navigation */}
      <div className="flex items-center justify-between border-t pt-4">
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setError(null);
            setStep((prev) => Math.max(1, prev - 1));
          }}
          disabled={step === 1 || submitting}
        >
          <ArrowLeft className="size-4" /> Previous
        </Button>

        {step < 8 ? (
          <Button type="button" onClick={handleNext}>
            Continue <ArrowRight className="size-4" />
          </Button>
        ) : (
          <Button type="button" onClick={() => void handleProvision()} disabled={submitting}>
            <ShieldCheck className="size-4" />
            {submitting ? "Provisioning Client…" : "Provision Client Environment"}
          </Button>
        )}
      </div>
    </section>
  );
}

function resolveMultiple(keys: string[], modulesByKey: Map<string, EducationModuleItem>): string[] {
  let acc = Array.from(modulesByKey.values())
    .filter((m) => m.mandatory)
    .map((m) => m.key);
  for (const key of keys) {
    acc = resolveModuleWithDependencies(key, acc, modulesByKey);
  }
  return Array.from(new Set(acc)).sort();
}
