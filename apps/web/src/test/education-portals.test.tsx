import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { EducationModuleWorkspace } from "@/components/workspace/EducationModuleWorkspace";
import { educationHomePortalSection } from "@/components/workspace/EducationDashboard";
import type { WorkspaceProductProfile } from "@/lib/product-centre";

const { apiRequest, apiUpload, apiDownloadAsset } = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  apiUpload: vi.fn(),
  apiDownloadAsset: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  apiRequest,
  apiUpload,
  apiDownloadAsset,
  describeApiError: (error: unknown) =>
    error instanceof Error ? error.message : String(error),
}));

const profile: WorkspaceProductProfile = {
  product_key: "education",
  product_name: "Education",
  institution_type: "school",
  institution_type_label: "School",
  custom_institution_type_name: "",
  legal_name: "Example School",
  display_name: "Example School",
  registration_number: "",
  county_region: "",
  contact_email: "",
  contact_phone: "",
  website_url: "",
  logo_url: "",
  primary_color: "",
  secondary_color: "",
  default_language: "en",
  academic_year_label: "Academic year",
  grading_system: "",
  academic_structure_config: {},
  package_code: "",
  package_limits: {},
  status: "active",
  provisioned_at: null,
  terminology: {
    learner: "student",
    learners: "students",
    instructor: "teacher",
    instructors: "teachers",
    cohort: "class",
    cohorts: "classes",
    period: "term",
    periods: "terms",
    curriculum: "curriculum",
    assessment: "assessment",
  },
  enabled_education_modules: [],
  navigation_groups: [],
  visible_modules: [],
};

function renderWorkspace(
  sectionKey: string,
  workspaceProfile: WorkspaceProductProfile = profile,
  role?: string,
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <EducationModuleWorkspace profile={workspaceProfile} sectionKey={sectionKey} role={role} />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

it("lets authorised tertiary registrars issue a one-time student login", async () => {
  apiRequest.mockImplementation((path: string) => {
    if (path === "/education/students") {
      return Promise.resolve([
        {
          id: 51,
          student_number: "REG-1001",
          full_name: "Sam Student",
          programme_id: 7,
          current_level: 1,
          status: "active",
        },
      ]);
    }
    if (path === "/education/students/51/login-credentials") {
      return Promise.resolve({
        institution_slug: "example-university",
        student_number: "REG-1001",
        temporary_password: "one-time-secret",
        must_change_password: true,
      });
    }
    return Promise.resolve([]);
  });
  renderWorkspace("edu.student_records", { ...profile, institution_type: "university" }, "registrar");

  fireEvent.click(await screen.findByRole("button", { name: "Issue / reset login" }));

  expect(await screen.findByText("one-time-secret")).toBeInTheDocument();
  expect(apiRequest).toHaveBeenCalledWith(
    "/education/students/51/login-credentials",
    { method: "POST" },
  );
  fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
  expect(screen.queryByText("one-time-secret")).not.toBeInTheDocument();
});

it("renders permission-approved parent data in a responsive dashboard", async () => {
  apiRequest.mockResolvedValue({
    learners: [
      {
        learner: {
          id: 21,
          admission_number: "ADM-000000000012345",
          first_name: "Maya",
          last_name: "Njeri",
        },
        fee_balance: "1250.00",
        report_cards: [
          {
            id: 31,
            academic_year: "2026",
            term: "Term 1",
            summary: "Good progress",
          },
        ],
        attendance: [{ id: 41, message: "Present", attendance_date: "2026-03-10" }],
        notifications: [{ id: 42, message: "School update" }],
      },
    ],
  });

  const { container } = renderWorkspace("edu.parent_portal");

  const learner = await screen.findByRole("region", { name: "Maya Njeri" });
  expect(screen.getByText("1250.00")).toBeInTheDocument();
  expect(screen.getByText("Good progress")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Download report" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Pay fees with M-Pesa" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Pay fees" })).toBeInTheDocument();
  expect(screen.queryByText("Attendance")).not.toBeInTheDocument();
  expect(screen.queryByText("School messages")).not.toBeInTheDocument();
  expect(learner.className).toContain("min-w-0");
  expect(container.querySelector(".grid.gap-3")?.className).toContain("sm:grid-cols-2");
});

it("keeps the university student portal responsive and supports student CSV upload", async () => {
  apiRequest.mockImplementation(async (path: string) => {
    if (path === "/school/learners") return [];
    if (path === "/education/students/me") {
      return {
        id: 8,
        student_number: "STU-0000000000008",
        full_name: "Kiprono Chebet",
        programme_id: 2,
        current_level: 3,
        status: "active",
      };
    }
    if (path === "/education/finance/students/me/statement") {
      return { outstanding_balance: "0" };
    }
    return [];
  });
  apiUpload.mockResolvedValue({ created: 1, updated: 0 });

  const { container } = renderWorkspace("edu.student_portal", {
    ...profile,
    institution_type: "university",
    institution_type_label: "University",
  });
  expect(await screen.findByText("Kiprono Chebet")).toBeInTheDocument();
  expect(container.querySelector(".grid.min-w-0.gap-4")?.className).toContain(
    "sm:grid-cols-2",
  );

  cleanup();
  renderWorkspace("edu.student_records");
  const csv = new File(["admission_number,first_name,last_name"], "students.csv", {
    type: "text/csv",
  });
  fireEvent.change(screen.getByLabelText("Upload student CSV"), {
    target: { files: [csv] },
  });
  fireEvent.click(screen.getByRole("button", { name: "Upload details" }));

  await waitFor(() => {
    expect(apiUpload).toHaveBeenCalledWith("/school/learners/upload.csv", csv);
  });
  expect(await screen.findByText(/1 created, 0 updated/)).toBeInTheDocument();
});

it("renders a responsive K-12 student self-service portal", async () => {
  apiRequest.mockResolvedValue({
    learner: {
      id: 21,
      admission_number: "ADM-21",
      first_name: "Maya",
      last_name: "Njeri",
      status: "enrolled",
      class_name: "Grade 8",
      stream: "Blue",
    },
    report_cards: [{ id: 31, academic_year: "2026", term: "Term 1", summary: "Good progress" }],
    competencies: [{ id: 51, name: "Scientific enquiry", level: "secure" }],
    attendance: [{ id: 41, attendance_date: "2026-03-10", status: "present" }],
  });

  const { container } = renderWorkspace("edu.student_portal");

  expect(await screen.findByText("Maya Njeri")).toBeInTheDocument();
  expect(screen.getByText("Grade 8 · Blue")).toBeInTheDocument();
  expect(screen.getByText("Good progress")).toBeInTheDocument();
  expect(screen.getByText("present")).toBeInTheDocument();
  expect(screen.getByText("Scientific enquiry")).toBeInTheDocument();
  expect(container.querySelector(".grid.min-w-0.gap-4.sm\\:grid-cols-2")?.className).toContain(
    "xl:grid-cols-3",
  );
  expect(apiRequest).toHaveBeenCalledWith("/school/student/portal");
});

it("lets school admins invite an active learner using the learner's own email", async () => {
  apiRequest.mockImplementation(async (path: string, options?: { method?: string; body?: { email?: string } }) => {
    if (path === "/school/learners") {
      return [{
        id: 21,
        admission_number: "ADM-21",
        first_name: "Maya",
        last_name: "Njeri",
        class_id: 3,
        status: "enrolled",
        has_student_account: false,
        student_invitation_pending: false,
      }];
    }
    if (path === "/school/learners/21/student-invitation" && options?.method === "POST") {
      return { email: options.body?.email };
    }
    return [];
  });

  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <EducationModuleWorkspace profile={profile} sectionKey="edu.student_records" role="school_admin" />
    </QueryClientProvider>,
  );

  fireEvent.click(await screen.findByRole("button", { name: "Invite student" }));
  fireEvent.change(screen.getByLabelText("Student's own email address"), {
    target: { value: "maya.student@example.test" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send invitation" }));

  await waitFor(() => {
    expect(apiRequest).toHaveBeenCalledWith(
      "/school/learners/21/student-invitation",
      expect.objectContaining({
        method: "POST",
        body: { email: "maya.student@example.test" },
      }),
    );
  });
  expect(await screen.findByText(/Student invitation sent to maya.student@example.test/)).toBeInTheDocument();
});


it("routes student, parent and teacher roles only to their enabled personal portal", async () => {
  const enabled = ["edu.student_portal", "edu.parent_portal", "edu.teacher_portal"];
  expect(educationHomePortalSection("student", enabled, enabled)).toBe("edu.student_portal");
  expect(educationHomePortalSection("school_student", enabled, enabled)).toBe("edu.student_portal");
  expect(educationHomePortalSection("parent", enabled, enabled)).toBe("edu.parent_portal");
  expect(educationHomePortalSection("guardian", enabled, enabled)).toBe("edu.parent_portal");
  expect(educationHomePortalSection("teacher", enabled, enabled)).toBe("edu.teacher_portal");
  expect(educationHomePortalSection("registrar", enabled, enabled)).toBeNull();
});

it("fails closed when a personal portal is not both enabled and role-visible", () => {
  expect(educationHomePortalSection("student", [], ["edu.student_portal"])).toBeNull();
  expect(educationHomePortalSection("parent", ["edu.parent_portal"], [])).toBeNull();
});
