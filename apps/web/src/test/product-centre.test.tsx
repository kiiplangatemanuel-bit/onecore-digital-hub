import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { ClientProvisioningWizard } from "@/components/superadmin/ClientProvisioningWizard";
import { ClientSetupGuide } from "@/components/superadmin/ClientSetupGuide";
import { EducationDashboard } from "@/components/workspace/EducationDashboard";
import {
  SUPERADMIN_TABS,
  visibleSuperadminTabs,
} from "@/components/superadmin/SuperadminWorkspace";
import type { ProductCentreCatalog, WorkspaceProductProfile } from "@/lib/product-centre";

vi.mock("@tanstack/react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-router")>();
  return {
    ...actual,
    Link: ({
      children,
      to,
      params,
    }: {
      children: ReactNode;
      to: string;
      params?: Record<string, string>;
    }) => {
      const href = params?.module ? to.replace("$module", params.module) : to;
      return <a href={href}>{children}</a>;
    },
  };
});

const SAMPLE_CATALOG: ProductCentreCatalog = {
  products: [
    {
      product_key: "onecore-education",
      legacy_product_keys: ["onecore-school"],
      name: "OneCore Education",
      short_name: "Education",
      category: "education",
      description: "Unified multi-tenant education platform.",
      development_priority: 1,
      development_status: "active",
      release_status: "active",
      available_for_provisioning: true,
      is_first_supported_product: true,
      badge: "Active · Priority 1",
      supported_institution_types: ["junior_school", "college", "university"],
      mandatory_modules: [
        "edu.institution_profile",
        "edu.academic_structure",
        "edu.roles_permissions",
        "edu.system_audit",
      ],
      required_permissions: ["organizations.manage", "school.read"],
      notes: "First officially supported product.",
    },
    {
      product_key: "onecore-healthcare",
      legacy_product_keys: [],
      name: "OneCore Healthcare",
      short_name: "Healthcare",
      category: "healthcare",
      description: "Hospital and clinical operations.",
      development_priority: 2,
      development_status: "active",
      release_status: "active",
      available_for_provisioning: true,
      configuration_ready: true,
      is_first_supported_product: false,
      badge: "Active · Priority 2",
      supported_institution_types: ["hospital", "clinic", "pharmacy", "laboratory"],
      mandatory_modules: ["hospital"],
      required_permissions: ["organizations.manage"],
      notes: "Provisioning requires a valid Healthcare PHI encryption key.",
    },
    {
      product_key: "onecore-sacco",
      legacy_product_keys: [],
      name: "OneCore SACCO",
      short_name: "SACCO",
      category: "financial_institutions",
      description: "Member savings and loans.",
      development_priority: 3,
      development_status: "planned",
      release_status: "unavailable",
      available_for_provisioning: false,
      is_first_supported_product: false,
      badge: "Planned · Priority 3",
      supported_institution_types: ["sacco"],
      mandatory_modules: [],
      required_permissions: [],
      notes: "Unavailable until Education and Healthcare release acceptance.",
    },
  ],
  institution_types: [
    {
      key: "junior_school",
      name: "Junior School",
      description: "Grades, streams, and terms.",
      terminology: {
        learner: "Learner",
        learners: "Learners",
        instructor: "Teacher",
        instructors: "Teachers",
        cohort: "Grade / Class",
        cohorts: "Grades & Streams",
        period: "Term",
        periods: "Terms",
        curriculum: "Learning Areas",
        assessment: "School Assessment",
      },
      default_calendar_type: "terms",
      default_period_names: ["Term 1", "Term 2", "Term 3"],
      default_grading_system: "cbc",
      recommended_structure: { grades: ["Grade 7", "Grade 8"], streams: ["East", "West"] },
      default_modules: [
        "edu.institution_profile",
        "edu.academic_structure",
        "edu.roles_permissions",
        "edu.system_audit",
        "edu.student_records",
      ],
    },
    {
      key: "university",
      name: "University",
      description: "Faculties, departments, programmes, semesters, and GPA.",
      terminology: {
        learner: "Student",
        learners: "Students",
        instructor: "Lecturer",
        instructors: "Lecturers",
        cohort: "Programme Cohort",
        cohorts: "Programmes & Cohorts",
        period: "Semester",
        periods: "Semesters",
        curriculum: "Faculties & Programmes",
        assessment: "GPA & Transcripts",
      },
      default_calendar_type: "semesters",
      default_period_names: ["Semester 1", "Semester 2"],
      default_grading_system: "gpa_4",
      recommended_structure: {
        faculties: ["Science & Technology"],
        departments: ["Computer Science"],
        programmes: ["BSc Computer Science"],
      },
      default_modules: [
        "edu.institution_profile",
        "edu.academic_structure",
        "edu.roles_permissions",
        "edu.system_audit",
        "edu.student_records",
      ],
    },
  ],
  healthcare_institution_types: [
    {
      key: "hospital",
      name: "Hospital",
      description: "Multi-department care facility.",
      default_modules: ["hospital"],
      mandatory_modules: ["hospital", "billing", "inventory"],
      recommended_structure: {},
    },
    {
      key: "clinic",
      name: "Clinic",
      description: "Outpatient care facility.",
      default_modules: ["hospital"],
      mandatory_modules: ["hospital", "billing", "inventory"],
      recommended_structure: {},
    },
    {
      key: "pharmacy",
      name: "Pharmacy",
      description: "Medicine dispensing facility.",
      default_modules: ["pharmacy"],
      mandatory_modules: ["billing", "inventory", "pharmacy"],
      recommended_structure: {},
    },
    {
      key: "laboratory",
      name: "Laboratory",
      description: "Diagnostic facility.",
      default_modules: ["laboratory"],
      mandatory_modules: ["hospital", "billing", "inventory", "laboratory"],
      recommended_structure: {},
    },
  ],
  education_module_groups: [
    { key: "institution_admin", code: "A", name: "Institution Administration", order: 10 },
    { key: "student_management", code: "C", name: "Student Management", order: 30 },
    { key: "admissions_enrolment", code: "B", name: "Admissions and Enrolment", order: 20 },
    { key: "library_campus", code: "M", name: "Library and Campus Services", order: 130 },
  ],
  education_modules: [
    {
      key: "edu.institution_profile",
      product_key: "onecore-education",
      group: "institution_admin",
      name: "Institution Profile & Governance",
      nav_label: "Institution Setup",
      description: "Core governance.",
      dependencies: [],
      mandatory: true,
      recommended: true,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "implemented",
      acceptance_status: "verified",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: ["customer-admin.read"],
      runtime_modules: ["customer-admin"],
      api_prefixes: [],
    },
    {
      key: "edu.academic_structure",
      product_key: "onecore-education",
      group: "institution_admin",
      name: "Academic Calendar, Years & Terms/Semesters",
      nav_label: "Academic Calendar",
      description: "Terms and semesters.",
      dependencies: ["edu.institution_profile"],
      mandatory: true,
      recommended: true,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "implemented",
      acceptance_status: "verified",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: ["school.read"],
      runtime_modules: ["school"],
      api_prefixes: [],
    },
    {
      key: "edu.roles_permissions",
      product_key: "onecore-education",
      group: "institution_admin",
      name: "Roles, Permissions & Access Control",
      nav_label: "Roles & Access",
      description: "Role matrix.",
      dependencies: ["edu.institution_profile"],
      mandatory: true,
      recommended: true,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "implemented",
      acceptance_status: "verified",
      availability_status: "available",
      selectable: true,
      requires_configuration: false,
      required_permissions: ["customer-admin.read"],
      runtime_modules: ["customer-admin"],
      api_prefixes: [],
    },
    {
      key: "edu.system_audit",
      product_key: "onecore-education",
      group: "institution_admin",
      name: "Institution Settings & Audit Trail",
      nav_label: "Settings & Audit",
      description: "Audit trail.",
      dependencies: ["edu.institution_profile"],
      mandatory: true,
      recommended: true,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "implemented",
      acceptance_status: "verified",
      availability_status: "available",
      selectable: true,
      requires_configuration: false,
      required_permissions: ["customer-admin.read"],
      runtime_modules: ["customer-admin"],
      api_prefixes: [],
    },
    {
      key: "edu.student_records",
      product_key: "onecore-education",
      group: "student_management",
      name: "Student & Learner Profiles",
      nav_label: "Student Directory",
      description: "Student directory.",
      dependencies: ["edu.institution_profile"],
      mandatory: false,
      recommended: true,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "implemented",
      acceptance_status: "verified",
      availability_status: "available",
      selectable: true,
      requires_configuration: false,
      required_permissions: ["school.read"],
      runtime_modules: ["school"],
      api_prefixes: [],
    },
    {
      key: "edu.admissions",
      product_key: "onecore-education",
      group: "admissions_enrolment",
      name: "Admissions & Applications Workflow",
      nav_label: "Admissions",
      description: "Applicant workflow.",
      dependencies: ["edu.institution_profile", "edu.student_records"],
      mandatory: false,
      recommended: true,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "implemented",
      acceptance_status: "verified",
      availability_status: "available",
      selectable: true,
      requires_configuration: false,
      required_permissions: ["school.read"],
      runtime_modules: ["school"],
      api_prefixes: [],
    },
    {
      key: "edu.library_management",
      product_key: "onecore-education",
      group: "library_campus",
      name: "Library Catalogue, Lending & Returns",
      nav_label: "Library (Planned)",
      description: "Not yet implemented.",
      dependencies: ["edu.institution_profile"],
      mandatory: false,
      recommended: false,
      institution_types: ["junior_school", "university"],
      institution_specific: false,
      implementation_status: "not_implemented",
      acceptance_status: "not_implemented",
      availability_status: "unavailable",
      selectable: false,
      requires_configuration: false,
      required_permissions: ["school.read"],
      runtime_modules: ["school"],
      api_prefixes: [],
    },
  ],
  mandatory_education_modules: [
    "edu.institution_profile",
    "edu.academic_structure",
    "edu.roles_permissions",
    "edu.system_audit",
  ],
  healthcare_module_groups: [
    { key: "business_core", code: "10", name: "Business Core", order: 10 },
    { key: "operations", code: "30", name: "Operations", order: 30 },
    { key: "industry", code: "40", name: "Healthcare", order: 40 },
  ],
  healthcare_modules: [
    {
      key: "billing",
      product_key: "onecore-healthcare",
      group: "business_core",
      name: "Billing & Payments",
      nav_label: "Billing & Payments",
      description: "Healthcare billing.",
      dependencies: [],
      mandatory: false,
      recommended: false,
      institution_types: ["hospital", "clinic", "pharmacy", "laboratory"],
      institution_specific: true,
      implementation_status: "implemented",
      acceptance_status: "requires_configuration",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: [],
      runtime_modules: ["billing"],
      api_prefixes: [],
    },
    {
      key: "inventory",
      product_key: "onecore-healthcare",
      group: "operations",
      name: "Inventory & Warehouse",
      nav_label: "Inventory & Warehouse",
      description: "Healthcare inventory.",
      dependencies: [],
      mandatory: false,
      recommended: false,
      institution_types: ["hospital", "clinic", "pharmacy", "laboratory"],
      institution_specific: true,
      implementation_status: "implemented",
      acceptance_status: "requires_configuration",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: [],
      runtime_modules: ["inventory"],
      api_prefixes: [],
    },
    {
      key: "hospital",
      product_key: "onecore-healthcare",
      group: "industry",
      name: "Hospital & Healthcare",
      nav_label: "Hospital & Healthcare",
      description: "Patient administration and clinical workflows.",
      dependencies: ["billing", "inventory"],
      mandatory: false,
      recommended: true,
      institution_types: ["hospital", "clinic", "pharmacy", "laboratory"],
      institution_specific: true,
      implementation_status: "implemented",
      acceptance_status: "requires_configuration",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: [],
      runtime_modules: ["hospital"],
      api_prefixes: ["/api/v1/healthcare"],
    },
    {
      key: "pharmacy",
      product_key: "onecore-healthcare",
      group: "industry",
      name: "Pharmacy",
      nav_label: "Pharmacy",
      description: "Dispensing and medicine inventory.",
      dependencies: ["inventory", "billing"],
      mandatory: false,
      recommended: true,
      institution_types: ["hospital", "clinic", "pharmacy", "laboratory"],
      institution_specific: true,
      implementation_status: "implemented",
      acceptance_status: "requires_configuration",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: [],
      runtime_modules: ["pharmacy"],
      api_prefixes: ["/api/v1/healthcare"],
    },
    {
      key: "laboratory",
      product_key: "onecore-healthcare",
      group: "industry",
      name: "Laboratory",
      nav_label: "Laboratory",
      description: "Test and result workflows.",
      dependencies: ["hospital"],
      mandatory: false,
      recommended: true,
      institution_types: ["hospital", "clinic", "pharmacy", "laboratory"],
      institution_specific: true,
      implementation_status: "implemented",
      acceptance_status: "requires_configuration",
      availability_status: "available",
      selectable: true,
      requires_configuration: true,
      required_permissions: [],
      runtime_modules: ["laboratory"],
      api_prefixes: ["/api/v1/healthcare"],
    },
  ],
  service_packages: [
    {
      id: 1,
      package_code: "standard",
      name: "Standard",
      description: "Standard academic suite.",
      product_key: "onecore-education",
      included_modules: ["edu.institution_profile"],
      permitted_modules: ["*"],
      max_users: 100,
      max_students: 1500,
      storage_limit_gb: 50,
      support_level: "priority",
      subscription_term_months: 12,
      is_system: true,
      is_active: true,
    },
    {
      id: 2,
      package_code: "healthcare-standard",
      name: "Healthcare Standard",
      description: "Hospital, pharmacy, laboratory, billing, and inventory workflows.",
      product_key: "onecore-healthcare",
      included_modules: ["hospital", "billing", "inventory"],
      permitted_modules: ["hospital", "pharmacy", "laboratory", "billing", "inventory"],
      max_users: 100,
      max_students: null,
      storage_limit_gb: 50,
      support_level: "priority",
      subscription_term_months: 12,
      is_system: true,
      is_active: true,
    },
  ],
  summary: {
    active_products: 2,
    planned_products: 2,
    total_education_modules: 7,
    implemented_education_modules: 6,
    available_education_modules: 6,
    unavailable_education_modules: 1,
  },
};

describe("Superadmin client setup guide", () => {
  it("explains the Education setup workflow and flags unavailable catalogue modules", () => {
    render(<ClientSetupGuide catalog={SAMPLE_CATALOG} />);

    expect(screen.getByRole("heading", { name: "OneCore client setup guide" })).toBeInTheDocument();
    expect(screen.getByText(/Confirm scope and readiness/)).toBeInTheDocument();
    expect(screen.getByText(/Provision an isolated client tenant/)).toBeInTheDocument();
    expect(
      screen.getByText("Library Catalogue, Lending & Returns"),
    ).toBeInTheDocument();
    expect(screen.getByText(/not implemented \/ unavailable/i)).toBeInTheDocument();
  });
});

describe("Superadmin Product & Client Management Centre", () => {
  it("exposes Product & Client Centre only to authorized Superadmin permissions", () => {
    expect(SUPERADMIN_TABS.some((t) => t.id === "productCentre")).toBe(true);
    expect(
      visibleSuperadminTabs(["organizations.read"]).some((t) => t.id === "productCentre"),
    ).toBe(true);
    expect(visibleSuperadminTabs(["support.read"]).some((t) => t.id === "productCentre")).toBe(
      false,
    );
  });

  it("keeps Education and Healthcare available while planned products remain locked", () => {
    render(
      <ClientProvisioningWizard
        catalog={SAMPLE_CATALOG}
        onCancel={vi.fn()}
        onProvisioned={vi.fn()}
      />,
    );

    // Step 1: Education and Healthcare active; SACCO remains disabled
    const eduButton = screen.getByRole("button", { name: /OneCore Education/i });
    const healthButton = screen.getByRole("button", { name: /OneCore Healthcare/i });
    const saccoButton = screen.getByRole("button", { name: /OneCore SACCO/i });
    expect(eduButton).not.toBeDisabled();
    expect(healthButton).not.toBeDisabled();
    expect(saccoButton).toBeDisabled();

    // Advance to Step 2 and select University
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    fireEvent.click(screen.getByRole("button", { name: /University/i }));

    // Advance to Step 3: Mandatory module disabled, Unavailable module disabled
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    const mandatoryCheckbox = screen.getByRole("checkbox", {
      name: /Institution Profile & Governance/i,
    });
    const unavailableCheckbox = screen.getByRole("checkbox", {
      name: /Library Catalogue, Lending & Returns/i,
    });
    expect(mandatoryCheckbox).toBeDisabled();
    expect(unavailableCheckbox).toBeDisabled();

    // Advance through Step 4 & Step 5 to Step 6
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    fireEvent.change(screen.getByLabelText(/Institution Name \*/i), {
      target: { value: "Nairobi University" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));

    // Step 6 for University renders Faculties, Departments & Programmes (not School Grades)
    expect(screen.getByLabelText(/Faculties \/ Schools/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Academic Departments/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Initial Courses \/ Programmes/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Grades \/ Forms/i)).not.toBeInTheDocument();
  });

  it("shows product-specific Healthcare types, required modules, and clinical setup", () => {
    render(
      <ClientProvisioningWizard
        catalog={SAMPLE_CATALOG}
        onCancel={vi.fn()}
        onProvisioned={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /OneCore Healthcare/i }));
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Clinic/i }));
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));

    expect(
      screen.getByRole("checkbox", { name: /Hospital & Healthcare/i }),
    ).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: /Pharmacy/i })).not.toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));
    fireEvent.change(screen.getByLabelText(/Institution Name \*/i), {
      target: { value: "Central Clinic" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Continue/i }));

    expect(screen.getByText(/Clinical data safeguards/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Academic Year/i)).not.toBeInTheDocument();
  });

  it("renders tailored client Education workspace navigation and hides disabled modules", () => {
    const juniorProfile: WorkspaceProductProfile = {
      product_key: "onecore-education",
      product_name: "OneCore Education",
      institution_type: "junior_school",
      institution_type_label: "Junior School",
      custom_institution_type_name: "",
      legal_name: "Greenfield Junior School",
      display_name: "Greenfield Junior School",
      registration_number: "MOE-01",
      county_region: "Nairobi",
      contact_email: "info@greenfield.ac.ke",
      contact_phone: "",
      website_url: "",
      logo_url: "",
      primary_color: "#b91c2b",
      secondary_color: "#0f172a",
      default_language: "en",
      academic_year_label: "2026",
      grading_system: "cbc",
      academic_structure_config: {},
      package_code: "standard",
      package_limits: {},
      status: "active",
      provisioned_at: null,
      terminology: SAMPLE_CATALOG.institution_types[0].terminology,
      enabled_education_modules: ["edu.classes_streams_subjects"],
      navigation_groups: [
        {
          key: "academic_management",
          code: "D",
          name: "Academic Management",
          items: [
            {
              key: "edu.classes_streams_subjects",
              name: "Classes, Streams & Subjects",
              nav_label: "Classes & Subjects",
              description: "Manage school grades, class streams, and subjects.",
              group: "academic_management",
              group_name: "Academic Management",
              workspace_path: "/app/school?section=edu.classes_streams_subjects",
              runtime_module: "school",
              mandatory: false,
            },
          ],
        },
      ],
      visible_modules: [
        {
          key: "edu.classes_streams_subjects",
          name: "Classes, Streams & Subjects",
          nav_label: "Classes & Subjects",
          description: "Manage school grades, class streams, and subjects.",
          group: "academic_management",
          group_name: "Academic Management",
          workspace_path: "/app/school?section=edu.classes_streams_subjects",
          runtime_module: "school",
          mandatory: false,
        },
      ],
    };

    render(<EducationDashboard profile={juniorProfile} role="org_admin" />);

    expect(screen.getByText("Greenfield Junior School")).toBeInTheDocument();
    expect(screen.getByText("Grades & Streams")).toBeInTheDocument();
    expect(screen.getByText("Classes & Subjects")).toBeInTheDocument();
    expect(screen.queryByText("Course Registration")).not.toBeInTheDocument();
    expect(screen.queryByText("Fee Structures")).not.toBeInTheDocument();
  });
});
