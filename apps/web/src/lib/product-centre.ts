import { apiRequest } from "@/lib/api";

export type ProductCatalogItem = {
  product_key: string;
  legacy_product_keys: string[];
  name: string;
  short_name: string;
  category: string;
  description: string;
  development_priority: number;
  development_status: "active" | "planned" | string;
  release_status: "active" | "unavailable" | string;
  available_for_provisioning: boolean;
  configuration_ready?: boolean;
  configuration_blockers?: string[];
  is_first_supported_product: boolean;
  badge: string;
  supported_institution_types: string[];
  mandatory_modules: string[];
  required_permissions: string[];
  notes: string;
};

export type EducationTerminology = {
  learner: string;
  learners: string;
  instructor: string;
  instructors: string;
  cohort: string;
  cohorts: string;
  period: string;
  periods: string;
  curriculum: string;
  assessment: string;
};

export type EducationInstitutionType = {
  key: string;
  name: string;
  description: string;
  terminology: EducationTerminology;
  default_calendar_type: string;
  default_period_names: string[];
  default_grading_system: string;
  recommended_structure: {
    grades?: string[];
    streams?: string[];
    faculties?: string[];
    departments?: string[];
    programmes?: string[];
    intakes?: string[];
  };
  default_modules: string[];
};

export type HealthcareInstitutionType = {
  key: string;
  name: string;
  description: string;
  default_modules: string[];
  mandatory_modules: string[];
  recommended_structure: Record<string, string[]>;
};

export type EducationModuleGroup = {
  key: string;
  code: string;
  name: string;
  order: number;
};

export type EducationModuleItem = {
  key: string;
  product_key: string;
  group: string;
  name: string;
  nav_label: string;
  description: string;
  dependencies: string[];
  mandatory: boolean;
  recommended: boolean;
  institution_types: string[];
  institution_specific: boolean;
  implementation_status: "implemented" | "partial" | "not_implemented" | string;
  acceptance_status: string;
  availability_status: "available" | "unavailable" | string;
  selectable: boolean;
  requires_configuration: boolean;
  required_permissions: string[];
  runtime_modules: string[];
  api_prefixes: string[];
};

export type ServicePackageItem = {
  id: number;
  package_code: string;
  name: string;
  description: string;
  product_key: string;
  included_modules: string[];
  permitted_modules: string[];
  max_users: number | null;
  max_students: number | null;
  storage_limit_gb: number | null;
  support_level: "standard" | "priority" | "dedicated" | "custom";
  subscription_term_months: number;
  is_system: boolean;
  is_active: boolean;
};

export type ProductCentreCatalog = {
  products: ProductCatalogItem[];
  institution_types: EducationInstitutionType[];
  healthcare_institution_types: HealthcareInstitutionType[];
  education_module_groups: EducationModuleGroup[];
  education_modules: EducationModuleItem[];
  mandatory_education_modules: string[];
  healthcare_module_groups: EducationModuleGroup[];
  healthcare_modules: EducationModuleItem[];
  service_packages: ServicePackageItem[];
  summary: {
    active_products: number;
    planned_products: number;
    total_education_modules: number;
    implemented_education_modules: number;
    available_education_modules: number;
    unavailable_education_modules: number;
  };
};

export type ModuleValidationResult = {
  valid: boolean;
  normalized_modules: string[];
  resolved_modules: string[];
  mandatory_modules: string[];
  unknown_modules: string[];
  unavailable_modules: Array<{
    module: string;
    name: string;
    availability_status: string;
    implementation_status: string;
    reason: string;
  }>;
  package_disallowed_modules: string[];
  missing_mandatory_modules: Array<{ module: string; name: string; reason: string }>;
  dependency_errors: Array<{
    module: string;
    module_name: string;
    missing_dependencies: string[];
    missing_dependency_names: string[];
    reason: string;
  }>;
  warnings: string[];
  runtime_modules: string[];
};

export type ClientProvisionRequest = {
  idempotency_key?: string;
  product_key: string;
  institution_type: string;
  custom_institution_type_name?: string;
  selected_modules: string[];
  auto_resolve_dependencies?: boolean;
  package_code: string;
  custom_limits?: {
    max_users?: number | null;
    max_students?: number | null;
    storage_limit_gb?: number | null;
    support_level?: string;
    subscription_term_months?: number;
  };
  name: string;
  legal_name?: string;
  slug: string;
  registration_number?: string;
  country: string;
  county_region?: string;
  currency: string;
  timezone: string;
  contact_email?: string;
  contact_phone?: string;
  website_url?: string;
  custom_domain?: string;
  logo_url?: string;
  primary_color: string;
  secondary_color: string;
  default_language: string;
  academic_year_label: string;
  calendar_cycle_type: string;
  period_names: string[];
  grading_system: string;
  academic_structure_config: Record<string, unknown>;
  admin_full_name: string;
  admin_email: string;
  admin_phone?: string;
  primary_branch_code?: string;
  primary_branch_name?: string;
};

export type ClientProvisionResult = {
  organization_id: number;
  name: string;
  slug: string;
  product_key: string;
  institution_type: string;
  package_code: string;
  enabled_education_modules: string[];
  enabled_modules?: string[];
  runtime_modules: string[];
  branch: { id: string; code: string; name: string };
  seeded_structure: {
    academic_year_id: number | null;
    periods_created: number;
    classes_created: number;
    departments_created: number;
    programmes_created: number;
  };
  administrator: {
    email: string;
    full_name: string;
    status: string;
  };
  status: string;
  provisioned_at: string;
  domain: null | {
    id: number;
    hostname: string;
    status: string;
    tls_status: string;
    dns_record: { type: "TXT"; name: string; value: string };
  };
  portal: {
    customer_sign_in: string;
    organization_admin: string;
    custom_domain_sign_in?: string | null;
    custom_domain_admin?: string | null;
    status: string;
  };
};

export type ProvisionedClientSummary = {
  organization_id: number;
  name: string;
  slug: string;
  country: string;
  currency: string;
  timezone: string;
  is_active: boolean;
  product_key: string | null;
  institution_type: string | null;
  institution_type_label: string;
  package_code: string | null;
  enabled_module_count: number;
  status: string;
  active_users: number;
  created_at: string;
};

export type ProvisionedClientModuleState = EducationModuleItem & {
  enabled: boolean;
  can_disable: boolean;
  disable_block_reason: string;
};

export type ProvisionedClientDetail = {
  organization: {
    id: number;
    name: string;
    slug: string;
    industry: string;
    country: string;
    currency: string;
    timezone: string;
    is_active: boolean;
    created_at: string;
  };
  product_profile: {
    product_key: string;
    institution_type: string;
    custom_institution_type_name: string;
    legal_name: string;
    display_name: string;
    registration_number: string;
    county_region: string;
    contact_email: string;
    contact_phone: string;
    website_url: string;
    logo_url: string;
    primary_color: string;
    secondary_color: string;
    default_language: string;
    academic_year_label: string;
    grading_system: string;
    academic_structure_config: Record<string, unknown>;
    package_code: string;
    package_limits: Record<string, unknown>;
    enabled_education_modules: string[];
    enabled_modules?: string[];
    status: string;
    provisioned_at: string | null;
  } | null;
  modules: ProvisionedClientModuleState[];
  usage: {
    active_users: number;
    branches: number;
    students_learners: number;
    classes: number;
    departments: number;
    programmes: number;
  };
  provisioning_history: Array<{
    id: number;
    product_key: string;
    institution_type: string;
    package_code: string;
    status: string;
    result_snapshot: Record<string, unknown>;
    created_at: string;
  }>;
  audit_logs: Array<{
    id: number;
    actor_user_id: number | null;
    action: string;
    resource_type: string;
    resource_id: string;
    detail: string;
    created_at: string;
  }>;
};

export type WorkspaceNavigationModule = {
  key: string;
  name: string;
  nav_label: string;
  description: string;
  group: string;
  group_name: string;
  workspace_path: string;
  runtime_module: string;
  mandatory: boolean;
};

export type WorkspaceNavigationGroup = {
  key: string;
  code: string;
  name: string;
  items: WorkspaceNavigationModule[];
};

export type WorkspaceProductProfile = {
  product_key: string;
  product_name: string;
  institution_type: string;
  institution_type_label: string;
  custom_institution_type_name: string;
  legal_name: string;
  display_name: string;
  registration_number: string;
  county_region: string;
  contact_email: string;
  contact_phone: string;
  website_url: string;
  logo_url: string;
  primary_color: string;
  secondary_color: string;
  default_language: string;
  academic_year_label: string;
  grading_system: string;
  academic_structure_config: Record<string, unknown>;
  package_code: string;
  package_limits: Record<string, unknown>;
  status: string;
  provisioned_at: string | null;
  terminology: EducationTerminology;
  enabled_modules?: string[];
  enabled_education_modules: string[];
  navigation_groups: WorkspaceNavigationGroup[];
  visible_modules: WorkspaceNavigationModule[];
};

export function resolveModuleWithDependencies(
  moduleKey: string,
  currentSelected: string[],
  modulesByKey: Map<string, EducationModuleItem>,
): string[] {
  const next = new Set(currentSelected);
  const stack = [moduleKey];
  while (stack.length > 0) {
    const current = stack.pop()!;
    const mod = modulesByKey.get(current);
    if (!mod || !mod.selectable) continue;
    next.add(current);
    for (const dep of mod.dependencies) {
      if (!next.has(dep)) {
        stack.push(dep);
      }
    }
  }
  return Array.from(next).sort();
}

export function checkModuleRemoval(
  targetKey: string,
  currentSelected: string[],
  modules: EducationModuleItem[],
): { allowed: boolean; reason: string } {
  const target = modules.find((m) => m.key === targetKey);
  if (!target) return { allowed: false, reason: `Unknown module ${targetKey}` };
  if (target.mandatory) {
    return {
      allowed: false,
      reason: `${target.name} is mandatory for OneCore Education and cannot be disabled.`,
    };
  }
  const active = new Set(currentSelected);
  const blockers = modules.filter(
    (other) =>
      active.has(other.key) && other.key !== targetKey && other.dependencies.includes(targetKey),
  );
  if (blockers.length > 0) {
    return {
      allowed: false,
      reason: `Cannot disable ${target.name} while active modules depend on it: ${blockers
        .map((b) => b.name)
        .join(", ")}.`,
    };
  }
  return { allowed: true, reason: "" };
}

export const productCentreApi = {
  catalog: () => apiRequest<ProductCentreCatalog>("/admin/platform/product-centre/catalog"),
  validateModules: (payload: {
    product_key: string;
    institution_type: string;
    package_code?: string;
    selected_modules: string[];
    auto_resolve_dependencies?: boolean;
  }) =>
    apiRequest<ModuleValidationResult>("/admin/platform/product-centre/validate-modules", {
      method: "POST",
      body: payload,
    }),
  updatePackage: (
    packageCode: string,
    payload: {
      name?: string;
      description?: string;
      included_modules?: string[];
      permitted_modules?: string[];
      max_users?: number | null;
      max_students?: number | null;
      storage_limit_gb?: number | null;
      support_level?: string;
      subscription_term_months?: number;
      reason: string;
    },
  ) =>
    apiRequest<ServicePackageItem>(`/admin/platform/product-centre/packages/${packageCode}`, {
      method: "PUT",
      body: payload,
    }),
  provisionClient: (payload: ClientProvisionRequest) =>
    apiRequest<ClientProvisionResult>("/admin/platform/product-centre/clients/provision", {
      method: "POST",
      body: payload,
    }),
  listClients: (params?: { q?: string; institution_type?: string; status?: string }) => {
    const query = new URLSearchParams();
    if (params?.q?.trim()) query.set("q", params.q.trim());
    if (params?.institution_type) query.set("institution_type", params.institution_type);
    if (params?.status) query.set("status", params.status);
    const qs = query.toString();
    return apiRequest<{ items: ProvisionedClientSummary[]; total: number }>(
      `/admin/platform/product-centre/clients${qs ? `?${qs}` : ""}`,
    );
  },
  getClientDetail: (organizationId: number) =>
    apiRequest<ProvisionedClientDetail>(`/admin/platform/product-centre/clients/${organizationId}`),
  updateClientModules: (
    organizationId: number,
    payload: { enabled_modules: string[]; auto_resolve_dependencies?: boolean; reason: string },
  ) =>
    apiRequest<{
      organization_id: number;
      enabled_education_modules: string[];
      enabled_modules?: string[];
      historical_data_preserved: boolean;
    }>(`/admin/platform/product-centre/clients/${organizationId}/modules`, {
      method: "PUT",
      body: payload,
    }),
  updateClientPackage: (
    organizationId: number,
    payload: { package_code: string; custom_limits?: Record<string, unknown>; reason: string },
  ) =>
    apiRequest<{
      organization_id: number;
      package_code: string;
      enabled_education_modules: string[];
      enabled_modules?: string[];
    }>(`/admin/platform/product-centre/clients/${organizationId}/package`, {
      method: "PUT",
      body: payload,
    }),
  updateClientProfile: (organizationId: number, payload: Record<string, unknown>) =>
    apiRequest<{ organization_id: number; updated: boolean }>(
      `/admin/platform/product-centre/clients/${organizationId}/profile`,
      { method: "PUT", body: payload },
    ),
  updateClientStatus: (
    organizationId: number,
    payload: { status: "active" | "suspended"; reason: string },
  ) =>
    apiRequest<{ organization_id: number; status: string; is_active: boolean }>(
      `/admin/platform/product-centre/clients/${organizationId}/status`,
      { method: "PATCH", body: payload },
    ),
};
