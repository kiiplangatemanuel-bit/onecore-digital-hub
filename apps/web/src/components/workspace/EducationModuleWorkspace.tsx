import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, ClipboardCheck, GraduationCap, Plus, ReceiptText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiDownloadAsset, apiRequest, apiUpload, describeApiError } from "@/lib/api";
import type { WorkspaceProductProfile } from "@/lib/product-centre";

type Props = {
  profile: WorkspaceProductProfile;
  sectionKey: string;
  branchId?: string | null;
  role?: string;
};

type AcademicYearRow = {
  id: number;
  name: string;
  code: string;
  status: string;
};

type SemesterRow = {
  id: number;
  academic_year_id: number;
  name: string;
  code: string;
  status: string;
};

type SchoolClassRow = {
  id: number;
  name: string;
  stream: string;
  academic_year: number;
  branch_id?: string | null;
};

type SchoolLearnerRow = {
  id: number;
  admission_number: string;
  first_name: string;
  last_name: string;
  class_id?: number | null;
  branch_id?: string | null;
  status: string;
  has_student_account?: boolean;
  student_invitation_pending?: boolean;
};

type EducationDepartmentRow = {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
};

type EducationProgrammeRow = {
  id: number;
  code: string;
  name: string;
  award_type: string;
  duration_value: number;
  duration_unit: string;
};

type EducationStudentRow = {
  id: number;
  student_number: string;
  full_name: string;
  programme_id: number;
  current_level: number;
  status: string;
  phone?: string;
  profile_data?: Record<string, unknown>;
};

type StudentLoginCredentials = {
  institution_slug: string;
  student_number: string;
  temporary_password: string;
  must_change_password: boolean;
};

type SchoolStudentPortalResponse = {
  learner: {
    id: number;
    admission_number: string;
    first_name: string;
    last_name: string;
    status: string;
    class_name: string | null;
    stream: string | null;
  };
  report_cards: Array<Record<string, unknown>>;
  competencies: Array<Record<string, unknown>>;
  attendance: Array<Record<string, unknown>>;
};

type GuardianPortalLearner = {
  learner: {
    id: number;
    admission_number: string;
    first_name: string;
    last_name: string;
  };
  fee_balance?: string;
  report_cards?: Array<Record<string, unknown>>;
};

type GuardianPortalResponse = { learners: GuardianPortalLearner[] };

type FeeStructureRow = {
  id: number;
  code: string;
  name: string;
  status: string;
  currency?: string;
  total_amount?: string | number;
};

type FeeInvoiceRow = {
  id: number;
  invoice_number: string;
  status: string;
  total: string | number;
  amount_paid: string | number;
  currency: string;
};

type ExamRow = {
  id: number;
  name: string;
  code: string;
  status: string;
};

type AssessmentRow = {
  id: number;
  title: string;
  assessment_type?: string;
  max_score?: number;
  published?: boolean;
};

const TERTIARY_INSTITUTIONS = new Set(["college", "tvet", "university"]);

export function EducationModuleWorkspace({ profile, sectionKey, branchId, role }: Props) {
  const isTertiary = TERTIARY_INSTITUTIONS.has(profile.institution_type);
  const terms = profile.terminology;

  if (sectionKey === "edu.academic_structure") {
    return <AcademicStructureSection periodLabel={terms.period} periodsLabel={terms.periods} />;
  }
  if (sectionKey === "edu.classes_streams_subjects") {
    return <ClassesStreamsSection cohortLabel={terms.cohort} branchId={branchId} />;
  }
  if (
    sectionKey === "edu.faculties_departments_programmes" ||
    sectionKey === "edu.units_prerequisites_lecturers" ||
    sectionKey === "edu.course_registration"
  ) {
    return <TertiaryAcademicsSection sectionKey={sectionKey} branchId={branchId} />;
  }
  if (
    sectionKey === "edu.admissions" ||
    sectionKey === "edu.applicant_verification" ||
    sectionKey === "edu.student_enrolment" ||
    sectionKey === "edu.class_programme_placement" ||
    sectionKey === "edu.student_records"
  ) {
    return (
      <StudentsAdmissionsSection
        isTertiary={isTertiary}
        learnerLabel={terms.learner}
        learnersLabel={terms.learners}
        branchId={branchId}
        role={role}
      />
    );
  }
  if (
    sectionKey === "edu.fee_structures" ||
    sectionKey === "edu.student_billing" ||
    sectionKey === "edu.fee_payments" ||
    sectionKey === "edu.finance_ledger_reconciliation"
  ) {
    return <EducationFinanceSection learnerLabel={terms.learner} />;
  }
  if (
    sectionKey === "edu.examinations" ||
    sectionKey === "edu.marks_moderation" ||
    sectionKey === "edu.results_publishing" ||
    sectionKey === "edu.transcripts" ||
    sectionKey === "edu.gpa_credit_engine"
  ) {
    return <ExaminationsSection isTertiary={isTertiary} assessmentLabel={terms.assessment} />;
  }
  if (sectionKey === "edu.attendance") {
    return <AttendanceSection isTertiary={isTertiary} learnerLabel={terms.learner} />;
  }
  if (sectionKey === "edu.parent_portal") {
    return <ParentPortalSection learnersLabel={terms.learners} />;
  }
  if (sectionKey === "edu.student_portal") {
    return isTertiary ? <StudentPortalSection /> : <SchoolStudentPortalSection />;
  }
  if (sectionKey === "edu.teacher_portal") {
    return <TeacherPortalSection instructorLabel={terms.instructor} />;
  }
  if (sectionKey === "edu.education_analytics_reports") {
    return <AnalyticsSection learnersLabel={terms.learners} />;
  }

  return (
    <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">
      Operational controls for <strong className="text-foreground">{sectionKey}</strong> are
      active for {profile.display_name}. Use the API endpoints associated with this module or
      return to the workspace dashboard.
    </div>
  );
}

function StatusBanner({ error, success }: { error?: unknown; success?: string | null }) {
  return (
    <>
      {Boolean(error) && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{describeApiError(error)}</span>
        </div>
      )}
      {success && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/5 p-3 text-xs text-emerald-700 dark:text-emerald-300"
        >
          <CheckCircle2 className="mt-0.5 size-4 shrink-0" />
          <span>{success}</span>
        </div>
      )}
    </>
  );
}

function AcademicStructureSection({
  periodLabel,
  periodsLabel,
}: {
  periodLabel: string;
  periodsLabel: string;
}) {
  const queryClient = useQueryClient();
  const [yearName, setYearName] = useState("2027");
  const [yearCode, setYearCode] = useState("AY2027");
  const [message, setMessage] = useState<string | null>(null);

  const years = useQuery({
    queryKey: ["edu-academic-years"],
    queryFn: () => apiRequest<AcademicYearRow[]>("/education/academic-years"),
    retry: false,
  });

  const semesters = useQuery({
    queryKey: ["edu-semesters"],
    queryFn: () => apiRequest<SemesterRow[]>("/education/semesters"),
    retry: false,
  });

  const createYear = useMutation({
    mutationFn: () =>
      apiRequest<AcademicYearRow>("/education/academic-years", {
        method: "POST",
        body: {
          name: yearName.trim(),
          code: yearCode.trim(),
          start_date: "2027-01-05",
          end_date: "2027-11-30",
        },
      }),
    onSuccess: (created) => {
      setMessage(`Academic year "${created.name}" created.`);
      void queryClient.invalidateQueries({ queryKey: ["edu-academic-years"] });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setMessage(null);
    createYear.mutate();
  };

  return (
    <div className="space-y-6">
      <StatusBanner error={years.error ?? semesters.error ?? createYear.error} success={message} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border bg-card p-5 space-y-4">
          <h3 className="font-semibold text-base">Academic Years</h3>
          <form onSubmit={handleSubmit} className="grid gap-3 sm:grid-cols-3 items-end">
            <div>
              <label className="text-xs font-medium text-muted-foreground">Year Name</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                value={yearName}
                onChange={(e) => setYearName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Code</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                value={yearCode}
                onChange={(e) => setYearCode(e.target.value)}
                required
              />
            </div>
            <Button type="submit" size="sm" disabled={createYear.isPending}>
              <Plus className="size-4" /> Add Year
            </Button>
          </form>
          <ul className="divide-y text-sm">
            {(years.data ?? []).map((y) => (
              <li key={y.id} className="flex items-center justify-between py-2">
                <span className="font-medium">{y.name}</span>
                <span className="text-xs text-muted-foreground">
                  {y.code} · {y.status}
                </span>
              </li>
            ))}
            {!years.isPending && (years.data ?? []).length === 0 && (
              <li className="py-3 text-xs text-muted-foreground">No academic years configured yet.</li>
            )}
          </ul>
        </div>

        <div className="rounded-xl border bg-card p-5 space-y-4">
          <h3 className="font-semibold text-base">{periodsLabel}</h3>
          <ul className="divide-y text-sm">
            {(semesters.data ?? []).map((s) => (
              <li key={s.id} className="flex items-center justify-between py-2">
                <span className="font-medium">{s.name}</span>
                <span className="text-xs text-muted-foreground">
                  {periodLabel} · {s.code} · {s.status}
                </span>
              </li>
            ))}
            {!semesters.isPending && (semesters.data ?? []).length === 0 && (
              <li className="py-3 text-xs text-muted-foreground">
                No {periodsLabel.toLowerCase()} configured yet.
              </li>
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}

function ClassesStreamsSection({
  cohortLabel,
  branchId,
}: {
  cohortLabel: string;
  branchId?: string | null;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [stream, setStream] = useState("East");
  const [academicYear, setAcademicYear] = useState("2026");
  const [message, setMessage] = useState<string | null>(null);

  const classes = useQuery({
    queryKey: ["school-classes"],
    queryFn: () => apiRequest<SchoolClassRow[]>("/school/classes"),
    retry: false,
  });

  const createClass = useMutation({
    mutationFn: () =>
      apiRequest<SchoolClassRow>("/school/classes", {
        method: "POST",
        body: {
          name: name.trim(),
          stream: stream.trim(),
          academic_year: Number(academicYear) || 2026,
          branch_id: branchId || null,
        },
      }),
    onSuccess: (created) => {
      setMessage(`${cohortLabel} "${created.name} ${created.stream}" created.`);
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["school-classes"] });
    },
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={classes.error ?? createClass.error} success={message} />
      <div className="rounded-xl border bg-card p-5 space-y-4">
        <h3 className="font-semibold text-base">Active {cohortLabel} Registry</h3>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setMessage(null);
            createClass.mutate();
          }}
          className="grid gap-3 sm:grid-cols-4 items-end"
        >
          <div>
            <label className="text-xs font-medium text-muted-foreground">{cohortLabel} Name</label>
            <input
              className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
              placeholder="e.g. Grade 9"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">Stream</label>
            <input
              className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
              value={stream}
              onChange={(e) => setStream(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="text-xs font-medium text-muted-foreground">Year</label>
            <input
              className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
              type="number"
              value={academicYear}
              onChange={(e) => setAcademicYear(e.target.value)}
              required
            />
          </div>
          <Button type="submit" size="sm" disabled={createClass.isPending}>
            <Plus className="size-4" /> Create {cohortLabel}
          </Button>
        </form>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Stream</th>
                <th className="py-2">Academic Year</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {(classes.data ?? []).map((cls) => (
                <tr key={cls.id}>
                  <td className="py-2 pr-4 font-medium">{cls.name}</td>
                  <td className="py-2 pr-4">{cls.stream}</td>
                  <td className="py-2">{cls.academic_year}</td>
                </tr>
              ))}
              {!classes.isPending && (classes.data ?? []).length === 0 && (
                <tr>
                  <td colSpan={3} className="py-4 text-xs text-muted-foreground">
                    No classes created yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function TertiaryAcademicsSection({
  sectionKey,
  branchId,
}: {
  sectionKey: string;
  branchId?: string | null;
}) {
  const queryClient = useQueryClient();
  const [deptName, setDeptName] = useState("");
  const [deptCode, setDeptCode] = useState("");
  const [deptHeadId, setDeptHeadId] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  const departments = useQuery({
    queryKey: ["edu-departments"],
    queryFn: () => apiRequest<EducationDepartmentRow[]>("/education/departments"),
    retry: false,
  });

  const programmes = useQuery({
    queryKey: ["edu-programmes"],
    queryFn: () => apiRequest<EducationProgrammeRow[]>("/education/programmes"),
    retry: false,
  });

  const units = useQuery({
    queryKey: ["edu-units"],
    queryFn: () => apiRequest<Array<{ id: number; code: string; name: string; credit_value: number }>>("/education/units"),
    enabled: sectionKey !== "edu.faculties_departments_programmes",
    retry: false,
  });

  const createDept = useMutation({
    mutationFn: () =>
      apiRequest<EducationDepartmentRow>("/education/departments", {
        method: "POST",
        body: {
          code: deptCode.trim().toUpperCase(),
          name: deptName.trim(),
          branch_id: branchId || null,
          head_user_id: deptHeadId ? Number(deptHeadId) : null,
        },
      }),
    onSuccess: (created) => {
      setMessage(`Department "${created.name}" created.`);
      setDeptName("");
      setDeptCode("");
      setDeptHeadId("");
      void queryClient.invalidateQueries({ queryKey: ["edu-departments"] });
    },
  });

  return (
    <div className="space-y-6">
      <StatusBanner
        error={departments.error ?? programmes.error ?? units.error ?? createDept.error}
        success={message}
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border bg-card p-5 space-y-4">
          <h3 className="font-semibold text-base">Faculties &amp; Departments</h3>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setMessage(null);
              createDept.mutate();
            }}
            className="grid gap-3 sm:grid-cols-4 items-end"
          >
            <div>
              <label className="text-xs font-medium text-muted-foreground">Code</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                placeholder="ENG"
                value={deptCode}
                onChange={(e) => setDeptCode(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Department Name</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                placeholder="Engineering"
                value={deptName}
                onChange={(e) => setDeptName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">HOD / Dean User ID</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                type="number"
                min={1}
                placeholder="Optional"
                value={deptHeadId}
                onChange={(e) => setDeptHeadId(e.target.value)}
              />
            </div>
            <Button type="submit" size="sm" disabled={createDept.isPending}>
              <Plus className="size-4" /> Add Dept
            </Button>
          </form>
          <ul className="divide-y text-sm">
            {(departments.data ?? []).map((d) => (
              <li key={d.id} className="flex items-center justify-between py-2">
                <span className="font-medium">{d.name}</span>
                <span className="text-xs text-muted-foreground">{d.code}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl border bg-card p-5 space-y-4">
          <h3 className="font-semibold text-base">Programmes &amp; Course Units</h3>
          <ul className="divide-y text-sm">
            {(programmes.data ?? []).map((p) => (
              <li key={p.id} className="flex items-center justify-between py-2">
                <div>
                  <p className="font-medium">{p.name}</p>
                  <p className="text-xs text-muted-foreground">
                    {p.code} · {p.award_type} ({p.duration_value} {p.duration_unit})
                  </p>
                </div>
              </li>
            ))}
          </ul>
          {units.data && units.data.length > 0 && (
            <div className="pt-2 border-t">
              <p className="text-xs font-semibold text-muted-foreground mb-2">Course Units</p>
              <ul className="divide-y text-xs">
                {units.data.map((u) => (
                  <li key={u.id} className="flex justify-between py-1.5">
                    <span>
                      {u.code} — {u.name}
                    </span>
                    <span className="text-muted-foreground">{u.credit_value} cr</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function StudentsAdmissionsSection({
  isTertiary,
  learnerLabel,
  learnersLabel,
  branchId,
  role,
}: {
  isTertiary: boolean;
  learnerLabel: string;
  learnersLabel: string;
  branchId?: string | null;
  role?: string;
}) {
  const queryClient = useQueryClient();
  const [admNo, setAdmNo] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [editingStudentId, setEditingStudentId] = useState<number | null>(null);
  const [editPhone, setEditPhone] = useState("");
  const [editLevel, setEditLevel] = useState("1");
  const [editStatus, setEditStatus] = useState("active");
  const [studentFile, setStudentFile] = useState<File | null>(null);
  const [invitingStudentId, setInvitingStudentId] = useState<number | null>(null);
  const [studentEmail, setStudentEmail] = useState("");
  const [issuedCredential, setIssuedCredential] = useState<StudentLoginCredentials | null>(null);

  const schoolLearners = useQuery({
    queryKey: ["school-learners"],
    queryFn: () => apiRequest<SchoolLearnerRow[]>("/school/learners"),
    enabled: !isTertiary,
    retry: false,
  });

  const eduStudents = useQuery({
    queryKey: ["edu-students"],
    queryFn: () => apiRequest<EducationStudentRow[]>("/education/students"),
    enabled: isTertiary,
    retry: false,
  });

  const createSchoolApplicant = useMutation({
    mutationFn: () =>
      apiRequest<{ id: number; admission_number: string }>("/school/admissions", {
        method: "POST",
        body: {
          admission_number: admNo.trim(),
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          branch_id: branchId || null,
        },
      }),
    onSuccess: (created) => {
      setMessage(`${learnerLabel} application "${created.admission_number}" recorded.`);
      setAdmNo("");
      setFirstName("");
      setLastName("");
      void queryClient.invalidateQueries({ queryKey: ["school-learners"] });
    },
  });

  const uploadStudents = useMutation({
    mutationFn: () => {
      if (!studentFile) throw new Error("Choose a CSV file before uploading.");
      return apiUpload<{ created?: number; updated?: number }>(
        isTertiary ? "/education/students/upload.csv" : "/school/learners/upload.csv",
        studentFile,
      );
    },
    onSuccess: async (result) => {
      setMessage(
        `Student CSV processed: ${result.created ?? 0} created, ${result.updated ?? 0} updated.`,
      );
      setStudentFile(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["edu-students"] }),
        queryClient.invalidateQueries({ queryKey: ["school-learners"] }),
      ]);
    },
  });

  const updateProfile = useMutation({
    mutationFn: () => {
      if (editingStudentId === null) throw new Error("Select a student record");
      if (isTertiary) {
        return apiRequest(`/education/students/${editingStudentId}`, {
          method: "PATCH",
          body: {
            phone: editPhone.trim(),
            current_level: Number(editLevel),
            status: editStatus,
          },
        });

      }
      return apiRequest(`/school/learners/${editingStudentId}`, {
        method: "PATCH",
        body: {
          guardian_phone: editPhone.trim(),
          status: editStatus,
        },
      });
    },
    onSuccess: () => {
      setMessage("Student profile updated. The student view is refreshing.");
      setEditingStudentId(null);
      void Promise.all([
        queryClient.invalidateQueries({ queryKey: ["edu-students"] }),
        queryClient.invalidateQueries({ queryKey: ["school-learners"] }),
        queryClient.invalidateQueries({ queryKey: ["edu-student-me"] }),
      ]);
    },
  });

  const inviteStudent = useMutation({
    mutationFn: () => {
      if (invitingStudentId === null) throw new Error("Select a learner to invite.");
      if (!studentEmail.trim()) throw new Error("Enter the student's email address.");
      return apiRequest<{ email: string }>(
        `/school/learners/${invitingStudentId}/student-invitation`,
        { method: "POST", body: { email: studentEmail.trim() } },
      );
    },
    onSuccess: async (invitation) => {
      setMessage(`Student invitation sent to ${invitation.email}.`);
      setInvitingStudentId(null);
      setStudentEmail("");
      await queryClient.invalidateQueries({ queryKey: ["school-learners"] });
    },
  });

  const issueStudentCredentials = useMutation({
    mutationFn: (studentId: number) =>
      apiRequest<StudentLoginCredentials>(
        `/education/students/${studentId}/login-credentials`,
        { method: "POST" },
      ),
    onSuccess: (credentials) => {
      setIssuedCredential(credentials);
      setMessage(`Temporary login issued for ${credentials.student_number}. Deliver it securely.`);
    },
  });

  return (
    <div className="space-y-4">
      <StatusBanner
        error={
          schoolLearners.error ??
          eduStudents.error ??
          createSchoolApplicant.error ??
          updateProfile.error ??
          uploadStudents.error ??
          inviteStudent.error ??
          issueStudentCredentials.error
        }
        success={message}
      />
      {issuedCredential && (
        <section
          aria-label="New student temporary login"
          className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-4"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0 space-y-2">
              <h3 className="font-semibold">Temporary student login</h3>
              <p className="text-sm text-muted-foreground">
                Share securely with this student. They must choose a new password before a session is created.
              </p>
              <p className="text-sm">Institution: <strong>{issuedCredential.institution_slug}</strong></p>
              <p className="text-sm">Registration number: <strong>{issuedCredential.student_number}</strong></p>
              <p className="text-sm">
                Temporary password:{" "}
                <code className="select-all break-all rounded bg-muted px-2 py-1 font-mono">
                  {issuedCredential.temporary_password}
                </code>
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setIssuedCredential(null)}
            >
              Dismiss
            </Button>
          </div>
        </section>
      )}
      <div className="rounded-xl border bg-card p-5 space-y-4">
        <h3 className="font-semibold text-base">{learnersLabel} Registry</h3>
        <div className="flex flex-wrap items-end gap-3 rounded-lg border bg-muted/20 p-3">
          <label className="text-sm">
            Upload student CSV
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setStudentFile(event.target.files?.[0] ?? null)}
              className="mt-1 block max-w-xs text-sm"
            />
          </label>
          <Button
            type="button"
            size="sm"
            disabled={!studentFile || uploadStudents.isPending}
            onClick={() => {
              setMessage(null);
              uploadStudents.mutate();
            }}
          >
            {uploadStudents.isPending ? "Uploading…" : "Upload details"}
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={async () => {
              try {
                const blob = await apiDownloadAsset(
                  isTertiary
                    ? "/education/students/export.csv"
                    : "/school/learners/export.csv",
                );
                const url = URL.createObjectURL(blob);
                const anchor = document.createElement("a");
                anchor.href = url;
                anchor.download = isTertiary ? "education-students.csv" : "school-learners.csv";
                document.body.appendChild(anchor);
                anchor.click();
                anchor.remove();
                URL.revokeObjectURL(url);
              } catch (error) {
                setMessage(describeApiError(error));
              }
            }}
          >
            Download student list
          </Button>
        </div>
        {!isTertiary && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setMessage(null);
              createSchoolApplicant.mutate();
            }}
            className="grid gap-3 sm:grid-cols-4 items-end"
          >
            <div>
              <label className="text-xs font-medium text-muted-foreground">Admission No.</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                placeholder="ADM-101"
                value={admNo}
                onChange={(e) => setAdmNo(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">First Name</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Last Name</label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                required
              />
            </div>
            <Button type="submit" size="sm" disabled={createSchoolApplicant.isPending}>
              <Plus className="size-4" /> Admit Applicant
            </Button>
          </form>
        )}

        {editingStudentId !== null && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setMessage(null);
              updateProfile.mutate();
            }}
            className="grid gap-3 rounded-lg border bg-muted/20 p-3 sm:grid-cols-4"
          >
            <div>
              <label className="text-xs font-medium text-muted-foreground">
                {isTertiary ? "Phone" : "Guardian phone"}
              </label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                value={editPhone}
                onChange={(event) => setEditPhone(event.target.value)}
              />
            </div>
            {isTertiary && (
              <div>
                <label className="text-xs font-medium text-muted-foreground">Level</label>
                <input
                  className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                  type="number"
                  min={1}
                  max={30}
                  value={editLevel}
                  onChange={(event) => setEditLevel(event.target.value)}
                />
              </div>
            )}
            <div>
              <label className="text-xs font-medium text-muted-foreground">Status</label>
              <select
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm"
                value={editStatus}
                onChange={(event) => setEditStatus(event.target.value)}
              >
                {(isTertiary
                  ? ["active", "deferred", "suspended", "withdrawn"]
                  : ["applicant", "admitted", "enrolled", "suspended", "withdrawn", "graduated"]
                ).map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end gap-2">
              <Button type="submit" size="sm" disabled={updateProfile.isPending}>
                Save profile
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setEditingStudentId(null)}
              >
                Cancel
              </Button>
            </div>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-4">Number</th>
                <th className="py-2 pr-4">Full Name</th>
                <th className="py-2">Status</th>
                <th className="py-2 pl-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {!isTertiary &&
                (schoolLearners.data ?? []).map((row) => (
                  <tr key={row.id}>
                    <td className="py-2 pr-4 font-mono text-xs">{row.admission_number}</td>
                    <td className="py-2 pr-4 font-medium">
                      {row.first_name} {row.last_name}
                    </td>
                    <td className="py-2 capitalize">
                      {row.status}
                      {row.has_student_account ? (
                        <span className="ml-2 whitespace-nowrap text-xs text-emerald-700 dark:text-emerald-300">
                          Student account linked
                        </span>
                      ) : row.student_invitation_pending ? (
                        <span className="ml-2 whitespace-nowrap text-xs text-muted-foreground">
                          Invitation pending
                        </span>
                      ) : null}
                    </td>
                    <td className="py-2 pl-4 text-right">
                      {["org_admin", "school_admin", "registrar"].includes((role ?? "").toLowerCase()) &&
                      ["active", "enrolled"].includes(row.status) &&
                      !row.has_student_account &&
                      !row.student_invitation_pending ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setInvitingStudentId(row.id);
                            setStudentEmail("");
                          }}
                        >
                          Invite student
                        </Button>
                      ) : null}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setEditingStudentId(row.id);
                          setEditPhone("");
                          setEditLevel("1");
                          setEditStatus(row.status || "applicant");
                        }}
                      >
                        Edit
                      </Button>
                    </td>
                  </tr>
                ))}
              {isTertiary &&
                (eduStudents.data ?? []).map((row) => (
                  <tr key={row.id}>
                    <td className="py-2 pr-4 font-mono text-xs">{row.student_number}</td>
                    <td className="py-2 pr-4 font-medium">{row.full_name}</td>
                    <td className="py-2 capitalize">
                      Level {row.current_level} · {row.status}
                    </td>
                    <td className="py-2 pl-4 text-right">
                      {["org_admin", "registrar", "university_admin"].includes((role ?? "").toLowerCase()) &&
                      row.status === "active" ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={issueStudentCredentials.isPending}
                          onClick={() => {
                            setIssuedCredential(null);
                            setMessage(null);
                            issueStudentCredentials.mutate(row.id);
                          }}
                        >
                          {issueStudentCredentials.isPending ? "Issuing…" : "Issue / reset login"}
                        </Button>
                      ) : null}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setEditingStudentId(row.id);
                          setEditPhone(row.phone ?? "");
                          setEditLevel(String(row.current_level));
                          setEditStatus(row.status);
                        }}
                      >
                        Edit
                      </Button>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        {!isTertiary && invitingStudentId !== null && (
          <form
            className="grid gap-3 rounded-lg border bg-muted/20 p-4 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-end"
            onSubmit={(event) => {
              event.preventDefault();
              setMessage(null);
              inviteStudent.mutate();
            }}
          >
            <label className="min-w-0 text-sm font-medium">
              Student's own email address
              <input
                type="email"
                required
                autoComplete="email"
                value={studentEmail}
                onChange={(event) => setStudentEmail(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <Button type="submit" disabled={inviteStudent.isPending}>
              {inviteStudent.isPending ? "Sending invitation…" : "Send invitation"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setInvitingStudentId(null);
                setStudentEmail("");
              }}
            >
              Cancel
            </Button>
          </form>
        )}
      </div>
    </div>
  );
}

function EducationFinanceSection({ learnerLabel }: { learnerLabel: string }) {
  const structures = useQuery({
    queryKey: ["edu-fee-structures"],
    queryFn: () => apiRequest<FeeStructureRow[]>("/education/finance/fee-structures"),
    retry: false,
  });

  const invoices = useQuery({
    queryKey: ["edu-fee-invoices"],
    queryFn: () => apiRequest<FeeInvoiceRow[]>("/education/finance/invoices"),
    retry: false,
  });

  return (
    <div className="space-y-6">
      <StatusBanner error={structures.error ?? invoices.error} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border bg-card p-5 space-y-3">
          <h3 className="font-semibold text-base">Fee Structures</h3>
          <ul className="divide-y text-sm">
            {(structures.data ?? []).map((s) => (
              <li key={s.id} className="flex items-center justify-between py-2">
                <div>
                  <p className="font-medium">{s.name}</p>
                  <p className="text-xs text-muted-foreground">{s.code}</p>
                </div>
                <span className="text-xs font-medium capitalize">{s.status}</span>
              </li>
            ))}
            {!structures.isPending && (structures.data ?? []).length === 0 && (
              <li className="py-3 text-xs text-muted-foreground">No fee structures created yet.</li>
            )}
          </ul>
        </div>
        <div className="rounded-xl border bg-card p-5 space-y-3">
          <h3 className="font-semibold text-base">{learnerLabel} Invoices</h3>
          <ul className="divide-y text-sm">
            {(invoices.data ?? []).map((inv) => (
              <li key={inv.id} className="flex items-center justify-between py-2">
                <div>
                  <p className="font-mono text-xs font-medium">{inv.invoice_number}</p>
                  <p className="text-xs text-muted-foreground capitalize">{inv.status}</p>
                </div>
                <div className="text-right text-xs">
                  <p className="font-semibold">
                    {inv.currency} {inv.total}
                  </p>
                  <p className="text-muted-foreground">Paid: {inv.amount_paid}</p>
                </div>
              </li>
            ))}
            {!invoices.isPending && (invoices.data ?? []).length === 0 && (
              <li className="py-3 text-xs text-muted-foreground">No invoices issued yet.</li>
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}

function ExaminationsSection({
  isTertiary,
  assessmentLabel,
}: {
  isTertiary: boolean;
  assessmentLabel: string;
}) {
  const [assessmentId, setAssessmentId] = useState("");
  const [marksFile, setMarksFile] = useState<File | null>(null);
  const [marksMessage, setMarksMessage] = useState<string | null>(null);
  const [marksBusy, setMarksBusy] = useState(false);
  const exams = useQuery({
    queryKey: ["edu-exams"],
    queryFn: () => apiRequest<ExamRow[]>("/education/examinations"),
    enabled: isTertiary,
    retry: false,
  });

  const assessments = useQuery({
    queryKey: ["school-assessments"],
    queryFn: () => apiRequest<AssessmentRow[]>("/school/assessments"),
    enabled: !isTertiary,
    retry: false,
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={exams.error ?? assessments.error} success={marksMessage} />
      {isTertiary && (
        <div className="grid gap-3 rounded-xl border bg-card p-5 md:grid-cols-[180px_minmax(0,1fr)_auto_auto] md:items-end">
          <label className="text-sm">
            Assessment ID
            <input
              type="number"
              min={1}
              value={assessmentId}
              onChange={(event) => setAssessmentId(event.target.value)}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              required
            />
          </label>
          <label className="text-sm">
            Marks CSV
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setMarksFile(event.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm"
            />
          </label>
          <Button
            type="button"
            disabled={marksBusy || !assessmentId || !marksFile}
            onClick={async () => {
              if (!assessmentId || !marksFile) return;
              setMarksBusy(true);
              setMarksMessage(null);
              try {
                await apiUpload(
                  `/education/examinations/assessments/${assessmentId}/marks/upload`,
                  marksFile,
                  "POST",
                );
                setMarksMessage("Exam marks uploaded and validated.");
              } catch (error) {
                setMarksMessage(describeApiError(error));
              } finally {
                setMarksBusy(false);
              }
            }}
          >
            {marksBusy ? "Uploading…" : "Upload marks"}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!assessmentId}
            onClick={async () => {
              if (!assessmentId) return;
              try {
                const blob = await apiDownloadAsset(
                  `/education/examinations/assessments/${assessmentId}/marks/export.csv`,
                );
                const url = URL.createObjectURL(blob);
                const anchor = document.createElement("a");
                anchor.href = url;
                anchor.download = `assessment-${assessmentId}-marks.csv`;
                document.body.appendChild(anchor);
                anchor.click();
                anchor.remove();
                URL.revokeObjectURL(url);
              } catch (error) {
                setMarksMessage(describeApiError(error));
              }
            }}
          >
            Download marks
          </Button>
        </div>
      )}
      <div className="rounded-xl border bg-card p-5 space-y-3">
        <h3 className="font-semibold text-base">{assessmentLabel}</h3>
        <ul className="divide-y text-sm">
          {isTertiary &&
            (exams.data ?? []).map((ex) => (
              <li key={ex.id} className="flex items-center justify-between py-2">
                <span className="font-medium">{ex.name}</span>
                <span className="text-xs text-muted-foreground">
                  {ex.code} · {ex.status}
                </span>
              </li>
            ))}
          {!isTertiary &&
            (assessments.data ?? []).map((a) => (
              <li key={a.id} className="flex items-center justify-between py-2">
                <span className="font-medium">{a.title}</span>
                <span className="text-xs text-muted-foreground">
                  {a.published ? "Published" : "Draft"}
                </span>
              </li>
            ))}
        </ul>
      </div>
    </div>
  );
}

function AttendanceSection({
  isTertiary,
  learnerLabel,
}: {
  isTertiary: boolean;
  learnerLabel: string;
}) {
  const sessions = useQuery({
    queryKey: ["edu-attendance-sessions"],
    queryFn: () =>
      apiRequest<Array<{ id: number; session_date?: string; topic?: string; status?: string }>>(
        "/education/attendance-sessions",
      ),
    enabled: isTertiary,
    retry: false,
  });

  const schoolAttendance = useQuery({
    queryKey: ["school-attendance"],
    queryFn: () =>
      apiRequest<Array<{ id: number; learner_id: number; status: string; attendance_date: string }>>(
        "/school/attendance",
      ),
    enabled: !isTertiary,
    retry: false,
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={sessions.error ?? schoolAttendance.error} />
      <div className="rounded-xl border bg-card p-5 space-y-3">
        <h3 className="font-semibold text-base">{learnerLabel} Attendance Records</h3>
        {!isTertiary && (
          <ul className="divide-y text-sm">
            {(schoolAttendance.data ?? []).slice(0, 20).map((row) => (
              <li key={row.id} className="flex justify-between py-2">
                <span>
                  {learnerLabel} #{row.learner_id}
                </span>
                <span className="text-xs capitalize text-muted-foreground">
                  {row.attendance_date} · {row.status}
                </span>
              </li>
            ))}
          </ul>
        )}
        {isTertiary && (
          <ul className="divide-y text-sm">
            {(sessions.data ?? []).slice(0, 20).map((s) => (
              <li key={s.id} className="flex justify-between py-2">
                <span>{s.topic || `Session #${s.id}`}</span>
                <span className="text-xs text-muted-foreground">{s.session_date}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function ParentPortalSection({ learnersLabel }: { learnersLabel: string }) {
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [paymentAmount, setPaymentAmount] = useState<Record<number, string>>({});
  const [paymentPhone, setPaymentPhone] = useState<Record<number, string>>({});
  const [paymentFeedback, setPaymentFeedback] = useState<Record<number, string>>({});
  const [paymentKeys, setPaymentKeys] = useState<Record<number, string>>({});
  const clearPaymentKey = (learnerId: number) =>
    setPaymentKeys((current) => {
      const next = { ...current };
      delete next[learnerId];
      return next;
    });
  const portal = useQuery({
    queryKey: ["school-guardian-portal"],
    queryFn: () => apiRequest<GuardianPortalResponse>("/school/guardian/portal"),
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
    retry: false,
  });

  return (
    <div className="min-w-0 space-y-4">
      <StatusBanner error={portal.error ?? downloadError} />
      <header className="rounded-xl border bg-card p-5">
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">Parent portal</p>
        <h3 className="mt-1 text-xl font-semibold">Linked {learnersLabel}</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          View published results and pay fees for learners linked to your account.
        </p>
      </header>
      {portal.isPending && (
        <p role="status" className="rounded-xl border p-5 text-sm text-muted-foreground">
          Loading linked learner information…
        </p>
      )}
      {!portal.isPending && !portal.error && portal.data?.learners.length === 0 && (
        <p className="rounded-xl border border-dashed p-5 text-sm text-muted-foreground">
          No learners are linked to this account yet. Contact the school office to request a secure
          guardian link.
        </p>
      )}
      <div className="grid min-w-0 gap-4">
        {(portal.data?.learners ?? []).map((linked) => {
          const learner = linked.learner;
          const reportCards = linked.report_cards ?? [];
          return (
            <section
              key={learner.id}
              aria-labelledby={`guardian-learner-${learner.id}`}
              className="min-w-0 overflow-hidden rounded-xl border bg-card"
            >
              <header className="flex flex-col gap-3 border-b p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
                <div className="min-w-0">
                  <h4 id={`guardian-learner-${learner.id}`} className="break-words text-lg font-semibold">
                    {learner.first_name} {learner.last_name}
                  </h4>
                  <p className="break-all text-sm text-muted-foreground">
                    Admission number · {learner.admission_number}
                  </p>
                </div>
                <span className="w-fit rounded-full border px-3 py-1 text-xs font-medium">
                  Linked learner
                </span>
              </header>

              <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-4 sm:p-5">
                {linked.fee_balance !== undefined && (
                  <article className="min-w-0 rounded-lg border p-3">
                    <p className="text-xs text-muted-foreground">Fee balance</p>
                    <p className="mt-1 break-all text-lg font-semibold">{linked.fee_balance}</p>
                  </article>
                )}
                {linked.report_cards !== undefined && (
                  <article className="min-w-0 rounded-lg border p-3">
                    <p className="text-xs text-muted-foreground">Published results</p>
                    <p className="mt-1 text-lg font-semibold">{reportCards.length}</p>
                  </article>
                )}
              </div>

              <div className="grid min-w-0 gap-4 px-4 pb-4 sm:grid-cols-2 sm:px-5 sm:pb-5">
                {linked.report_cards !== undefined && (
                  <article className="min-w-0 rounded-lg border p-4">
                    <h5 className="font-semibold">Report cards</h5>
                    {reportCards.length ? (
                      <ul className="mt-2 divide-y">
                        {reportCards.map((card, index) => (
                          <li
                            key={String(card.id ?? index)}
                            className="flex min-w-0 flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                          >
                            <div className="min-w-0">
                              <p className="break-words text-sm font-medium">
                                {String(card.term ?? "School report")} · {String(card.academic_year ?? "")}
                              </p>
                              {card.summary ? (
                                <p className="mt-1 break-words text-xs text-muted-foreground">
                                  {String(card.summary)}
                                </p>
                              ) : null}
                            </div>
                            {card.id ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                className="w-full shrink-0 sm:w-auto"
                                onClick={async () => {
                                  try {
                                    setDownloadError(null);
                                    const blob = await apiDownloadAsset(
                                      `/school/report-cards/${card.id}/pdf`,
                                    );
                                    const url = URL.createObjectURL(blob);
                                    const anchor = document.createElement("a");
                                    anchor.href = url;
                                    anchor.download = `report-card-${learner.admission_number}-${card.id}.pdf`;
                                    document.body.appendChild(anchor);
                                    anchor.click();
                                    anchor.remove();
                                    URL.revokeObjectURL(url);
                                  } catch (error) {
                                    setDownloadError(describeApiError(error));
                                  }
                                }}
                              >
                                Download report
                              </Button>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-2 text-sm text-muted-foreground">
                        No published report cards are available.
                      </p>
                    )}
                  </article>
                )}

                {linked.fee_balance !== undefined && (
                  <article className="min-w-0 rounded-lg border p-4">
                    <h5 className="font-semibold">Pay fees with M-Pesa</h5>
                    <form
                      className="mt-3 space-y-3"
                      onSubmit={async (event: FormEvent<HTMLFormElement>) => {
                        event.preventDefault();
                        try {
                          setDownloadError(null);
                          setPaymentFeedback((current) => ({ ...current, [learner.id]: "" }));
                          const idempotencyKey =
                            paymentKeys[learner.id] ?? crypto.randomUUID();
                          setPaymentKeys((current) => ({
                            ...current,
                            [learner.id]: idempotencyKey,
                          }));
                          const result = await apiRequest<{ customer_message?: string }>(
                            `/school/guardian/learners/${learner.id}/payments`,
                            {
                              method: "POST",
                              body: {
                                amount: paymentAmount[learner.id],
                                phone_number: paymentPhone[learner.id],
                                idempotency_key: idempotencyKey,
                              },
                            },
                          );
                          setPaymentFeedback((current) => ({
                            ...current,
                            [learner.id]:
                              result.customer_message ?? "Check your phone to complete payment.",
                          }));
                          clearPaymentKey(learner.id);
                          await portal.refetch();
                        } catch (error) {
                          setDownloadError(describeApiError(error));
                        }
                      }}
                    >
                      <label className="block text-sm">
                        Amount (KES)
                        <input
                          required
                          type="number"
                          min="1"
                          max={Math.floor(Number(linked.fee_balance))}
                          step="1"
                          inputMode="numeric"
                          value={paymentAmount[learner.id] ?? ""}
                          onChange={(event) => {
                            clearPaymentKey(learner.id);
                            setPaymentAmount((current) => ({
                              ...current,
                              [learner.id]: event.target.value,
                            }));
                          }}
                          className="mt-1 w-full rounded-md border bg-background px-3 py-2"
                        />
                      </label>
                      <label className="block text-sm">
                        M-Pesa phone number
                        <input
                          required
                          type="tel"
                          autoComplete="tel"
                          placeholder="07XXXXXXXX"
                          value={paymentPhone[learner.id] ?? ""}
                          onChange={(event) => {
                            clearPaymentKey(learner.id);
                            setPaymentPhone((current) => ({
                              ...current,
                              [learner.id]: event.target.value,
                            }));
                          }}
                          className="mt-1 w-full rounded-md border bg-background px-3 py-2"
                        />
                      </label>
                      <Button type="submit" className="w-full sm:w-auto">
                        Pay fees
                      </Button>
                      {paymentFeedback[learner.id] ? (
                        <p role="status" className="text-sm text-muted-foreground">
                          {paymentFeedback[learner.id]}
                        </p>
                      ) : null}
                    </form>
                  </article>
                )}
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}

function StudentPortalSection() {
  const [semesterId, setSemesterId] = useState("");
  const [unitId, setUnitId] = useState("");
  const [registrationMessage, setRegistrationMessage] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const me = useQuery({
    queryKey: ["edu-student-me"],
    queryFn: () => apiRequest<EducationStudentRow>("/education/students/me"),
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
    retry: false,
  });
  const statement = useQuery({
    queryKey: ["edu-student-statement"],
    queryFn: () => apiRequest<Record<string, unknown>>("/education/finance/students/me/statement"),
    refetchInterval: 10_000,
    retry: false,
  });
  const transcripts = useQuery({
    queryKey: ["edu-student-transcripts"],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/education/students/me/transcripts"),
    refetchInterval: 10_000,
    retry: false,
  });
  const payments = useQuery({
    queryKey: ["edu-student-payments"],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/education/finance/students/me/payments"),
    refetchInterval: 10_000,
    retry: false,
  });
  const serviceRequests = useQuery({
    queryKey: ["edu-student-service-requests"],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/education/service-requests"),
    retry: false,
  });
  const clearances = useQuery({
    queryKey: ["edu-student-clearances"],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/education/clearances"),
    retry: false,
  });
  const registrations = useQuery({
    queryKey: ["edu-student-course-registrations"],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/education/course-registrations"),
    refetchInterval: 10_000,
    retry: false,
  });
  const semesters = useQuery({
    queryKey: ["edu-open-semesters"],
    queryFn: () => apiRequest<Array<{ id: number; name: string; status: string }>>("/education/semesters"),
    retry: false,
  });
  const units = useQuery({
    queryKey: ["edu-student-units"],
    queryFn: () => apiRequest<Array<{ id: number; code: string; name: string; credit_value: number }>>("/education/units"),
    retry: false,
  });
  const examinations = useQuery({
    queryKey: ["edu-student-examinations"],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/education/examinations"),
    refetchInterval: 10_000,
    retry: false,
  });

  const registerUnit = useMutation({
    mutationFn: () =>
      apiRequest("/education/course-registrations", {
        method: "POST",
        body: {
          student_id: me.data?.id,
          semester_id: Number(semesterId),
          unit_id: Number(unitId),
        },
      }),
    onSuccess: () => {
      setRegistrationMessage("Unit registered successfully.");
      setUnitId("");
      void queryClient.invalidateQueries({ queryKey: ["edu-student-course-registrations"] });
    },
  });

  const outstanding =
    typeof statement.data?.outstanding_balance === "number"
      ? statement.data.outstanding_balance
      : typeof statement.data?.outstanding_balance === "string"
        ? statement.data.outstanding_balance
        : "0";

  async function downloadAsset(path: string, filename: string) {
    try {
      setDownloadError(null);
      const blob = await apiDownloadAsset(path);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      setDownloadError(describeApiError(error));
    }
  }

  return (
    <div className="min-w-0 space-y-5" data-testid="university-student-dashboard">
      <StatusBanner
        error={
          me.error ??
          statement.error ??
          transcripts.error ??
          payments.error ??
          serviceRequests.error ??
          clearances.error ??
          registrations.error ??
          semesters.error ??
          units.error ??
          examinations.error ??
          registerUnit.error ??
          downloadError
        }
        success={registrationMessage}
      />
      {me.isPending && (
        <p role="status" className="rounded-xl border p-5 text-sm text-muted-foreground">
          Loading your student profile…
        </p>
      )}
      {me.data && (
        <header className="min-w-0 overflow-hidden rounded-xl border border-emerald-900/10 bg-[#167c4b] text-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-7">
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-emerald-100">
                OneCore Education
              </p>
              <h2 className="mt-1 text-2xl font-semibold tracking-tight">Student dashboard</h2>
              <p className="mt-1 text-sm text-emerald-50/90">
                Your academic life, fees and student services in one place.
              </p>
            </div>
            <span className="rounded-full border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-medium">
              Student portal
            </span>
          </div>
        </header>
        {me.data && (
          <section className="flex min-w-0 flex-col gap-4 rounded-xl border bg-card p-4 shadow-sm sm:flex-row sm:items-center sm:p-5" aria-label="Student profile">
            <div className="flex size-16 shrink-0 items-center justify-center rounded-full border-4 border-emerald-100 bg-emerald-50 text-xl font-bold text-emerald-800" aria-hidden="true">
              {me.data.full_name.split(/\\s+/).map((part) => part[0]).filter(Boolean).slice(0, 2).join("").toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">My profile</p>
              <h3 className="mt-1 break-words text-xl font-semibold text-foreground">{me.data.full_name}</h3>
              <p className="mt-1 break-all text-sm text-muted-foreground">
                {me.data.student_number} · Level {me.data.current_level}
              </p>
            </div>
            <span className="w-fit rounded-full border border-emerald-600/20 bg-emerald-50 px-3 py-1 text-xs font-semibold capitalize text-emerald-800">
              {me.data.status}
            </span>
          </section>
        )}
      )}
      <div className="grid min-w-0 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <article className="min-w-0 overflow-hidden rounded-lg border border-amber-700/20 bg-[#e99a12] text-white shadow-sm">
          <div className="flex min-h-28 items-center">
            <div className="flex w-24 shrink-0 items-center justify-center self-stretch bg-amber-800/25">
              <GraduationCap className="size-9" aria-hidden="true" />
            </div>
            <div className="min-w-0 px-4 py-3">
              <p className="text-xs font-medium uppercase tracking-wide text-white/90">Academic level</p>
              <p className="mt-1 text-2xl font-bold">{me.data ? `Level ${me.data.current_level}` : "Loading"}</p>
              <p className="mt-1 text-xs text-white/90">Current programme stage</p>
            </div>
          </div>
        </article>
        <article className="min-w-0 overflow-hidden rounded-lg border border-emerald-800/20 bg-[#07965b] text-white shadow-sm">
          <div className="flex min-h-28 items-center">
            <div className="flex w-24 shrink-0 items-center justify-center self-stretch bg-emerald-900/25">
              <ReceiptText className="size-9" aria-hidden="true" />
            </div>
            <div className="min-w-0 px-4 py-3">
              <p className="text-xs font-medium uppercase tracking-wide text-white/90">Outstanding fees</p>
              <p className="mt-1 break-all text-2xl font-bold">KES {outstanding}</p>
              <p className="mt-1 text-xs text-white/90">Current student balance</p>
            </div>
          </div>
        </article>
        <article className="min-w-0 overflow-hidden rounded-lg border border-cyan-700/20 bg-[#08a9c7] text-white shadow-sm">
          <div className="flex min-h-28 items-center">
            <div className="flex w-24 shrink-0 items-center justify-center self-stretch bg-cyan-900/25">
              <ClipboardCheck className="size-9" aria-hidden="true" />
            </div>
            <div className="min-w-0 px-4 py-3">
              <p className="text-xs font-medium uppercase tracking-wide text-white/90">Student records</p>
              <p className="mt-1 text-2xl font-bold">{transcripts.data?.length ?? 0}</p>
              <p className="mt-1 text-xs text-white/90">Official transcripts · {clearances.data?.length ?? 0} clearances</p>
            </div>
          </div>
        </article>
      </div>
      <div className="grid min-w-0 gap-4 lg:grid-cols-2">
        <article className="min-w-0 rounded-xl border bg-card p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between gap-3 border-b pb-3">
            <h3 className="font-semibold">Student requests</h3>
            <ClipboardCheck className="size-5 text-emerald-700" aria-hidden="true" />
          </div>
          {!serviceRequests.data?.length && (
            <p className="mt-3 text-sm text-muted-foreground">No service requests submitted.</p>
          )}
          <ul className="mt-3 divide-y text-sm">
            {(serviceRequests.data ?? []).slice(0, 6).map((row) => (
              <li key={String(row.id)} className="flex items-start justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="font-medium">{String(row.subject ?? "Service request")}</p>
                  <p className="mt-1 text-xs capitalize text-muted-foreground">
                    {String(row.category ?? "general")}
                  </p>
                </div>
                <span className="shrink-0 rounded-full bg-muted px-2 py-1 text-xs capitalize">
                  {String(row.status ?? "submitted").replaceAll("_", " ")}
                </span>
              </li>
            ))}
          </ul>
        </article>
        <article className="min-w-0 rounded-xl border bg-card p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between gap-3 border-b pb-3">
            <h3 className="font-semibold">Financials &amp; receipts</h3>
            <ReceiptText className="size-5 text-emerald-700" aria-hidden="true" />
          </div>
          {!payments.data?.length && (
            <p className="mt-3 text-sm text-muted-foreground">No fee payments recorded.</p>
          )}
          <ul className="mt-3 divide-y text-sm">
            {(payments.data ?? []).slice(0, 6).map((row) => (
              <li key={String(row.id)} className="flex items-center justify-between gap-3 py-3">
                <div>
                  <p className="font-mono text-xs font-medium">
                    {String(row.reference ?? `PAY-${row.id}`)}
                  </p>
                  <p className="mt-1 text-xs capitalize text-muted-foreground">
                    {String(row.status ?? "pending")}
                  </p>
                </div>
                <p className="font-semibold">
                  {String(row.currency ?? "KES")} {String(row.amount ?? "0")}
                </p>
              </li>
            ))}
          </ul>
        </article>
      </div>
      <div className="grid min-w-0 gap-4 lg:grid-cols-2">
        <article className="min-w-0 rounded-xl border bg-card p-5 shadow-sm">
          <h3 className="border-b pb-3 font-semibold">Academics · Register a unit</h3>
          <form
            className="mt-4 grid gap-3 md:grid-cols-3"
            onSubmit={(event) => {
              event.preventDefault();
              setRegistrationMessage(null);
              if (!me.data?.id || !semesterId || !unitId) {
                setRegistrationMessage("Select a semester and unit.");
                return;
              }
              registerUnit.mutate();
            }}
          >
            <label className="text-sm">
              Semester
              <select
                value={semesterId}
                onChange={(event) => setSemesterId(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">Select semester</option>
                {(semesters.data ?? [])
                  .filter((semester) => semester.status === "open")
                  .map((semester) => (
                    <option key={semester.id} value={semester.id}>
                      {semester.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="text-sm">
              Unit
              <select
                value={unitId}
                onChange={(event) => setUnitId(event.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">Select unit</option>
                {(units.data ?? []).map((unit) => (
                  <option key={unit.id} value={unit.id}>
                    {unit.code} · {unit.name}
                  </option>
                ))}
              </select>
            </label>
            <Button type="submit" className="self-end" disabled={registerUnit.isPending}>
              <Plus className="mr-2 size-4" />
              {registerUnit.isPending ? "Registering…" : "Register unit"}
            </Button>
          </form>
          <ul className="mt-4 divide-y text-sm">
            {(registrations.data ?? []).slice(0, 8).map((row) => (
              <li key={String(row.id)} className="flex justify-between gap-3 py-2">
                <span>Unit #{String(row.unit_id)}</span>
                <span className="capitalize text-muted-foreground">
                  {String(row.status ?? "registered")}
                </span>
              </li>
            ))}
          </ul>
        </article>
        <article className="min-w-0 rounded-xl border bg-card p-5 shadow-sm">
          <h3 className="border-b pb-3 font-semibold">Academic documents</h3>
          <div className="mt-4 space-y-3">
            {(examinations.data ?? []).slice(0, 6).map((exam) => (
              <Button
                key={String(exam.id)}
                type="button"
                variant="outline"
                size="sm"
                className="w-full justify-between gap-2"
                onClick={() =>
                  void downloadAsset(
                    `/education/examinations/${exam.id}/exam-card.pdf`,
                    `exam-card-${exam.code ?? exam.id}.pdf`,
                  )
                }
              >
                <span className="min-w-0 break-all text-left">
                  Download exam card · {String(exam.code ?? exam.id)}
                </span>
                <ReceiptText className="size-4" />
              </Button>
            ))}
            {(transcripts.data ?? []).slice(0, 6).map((transcript) => (
              <Button
                key={String(transcript.id)}
                type="button"
                variant="outline"
                size="sm"
                className="w-full justify-between gap-2"
                onClick={() =>
                  void downloadAsset(
                    `/education/students/me/transcripts/${transcript.id}/pdf`,
                    `transcript-${transcript.serial_number ?? transcript.id}.pdf`,
                  )
                }
              >
                <span className="min-w-0 break-all text-left">
                  Download transcript · {String(transcript.serial_number ?? transcript.id)}
                </span>
                <GraduationCap className="size-4" />
              </Button>
            ))}
            {!examinations.data?.length && !transcripts.data?.length && (
              <p className="text-sm text-muted-foreground">
                Exam cards and transcripts will appear when the registrar issues them.
              </p>
            )}
          </div>
        </article>
      </div>
      <article className="rounded-xl border bg-card p-5 shadow-sm">
        <h3 className="border-b pb-3 font-semibold">Personal information · Departmental clearance</h3>
        {!clearances.data?.length && (
          <p className="mt-3 text-sm text-muted-foreground">
            No graduation or departmental clearance has been opened.
          </p>
        )}
        {Boolean(clearances.data?.length) && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {(clearances.data ?? []).map((row) => (
              <div key={String(row.id)} className="rounded-lg border p-3 text-sm">
                <p className="text-xs text-muted-foreground">
                  Department #{String(row.department_id)}
                </p>
                <p className="mt-1 font-medium capitalize">
                  {String(row.status ?? "pending").replaceAll("_", " ")}
                </p>
              </div>
            ))}
          </div>
        )}
      </article>
    </div>
  );
}

function SchoolStudentPortalSection() {
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const portal = useQuery({
    queryKey: ["school-student-portal"],
    queryFn: () => apiRequest<SchoolStudentPortalResponse>("/school/student/portal"),
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
    retry: false,
  });
  const learner = portal.data?.learner;
  const reportCards = portal.data?.report_cards ?? [];
  const competencies = portal.data?.competencies ?? [];
  const attendance = portal.data?.attendance ?? [];

  async function downloadReport(cardId: unknown) {
    try {
      setDownloadError(null);
      const blob = await apiDownloadAsset(`/school/report-cards/${cardId}/pdf`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `report-card-${learner?.admission_number}-${cardId}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      setDownloadError(describeApiError(error));
    }
  }

  return (
    <div className="min-w-0 space-y-4">
      <StatusBanner error={portal.error ?? downloadError} />
      {portal.isPending && (
        <p role="status" className="rounded-xl border p-5 text-sm text-muted-foreground">
          Loading your school portal…
        </p>
      )}
      {learner && (
        <>
          <header className="min-w-0 overflow-hidden rounded-xl border bg-card">
            <div className="h-1.5 bg-primary" />
            <div className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wider text-primary">
                  Student portal
                </p>
                <h3 className="mt-1 break-words text-xl font-semibold">
                  {learner.first_name} {learner.last_name}
                </h3>
                <p className="mt-1 break-all text-sm text-muted-foreground">
                  Admission number · {learner.admission_number}
                </p>
              </div>
              <p className="w-fit rounded-full border px-3 py-1 text-xs font-medium capitalize">
                {learner.class_name
                  ? `${learner.class_name}${learner.stream ? ` · ${learner.stream}` : ""}`
                  : learner.status}
              </p>
            </div>
          </header>

          <div className="grid min-w-0 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <article className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
              <p className="text-xs text-muted-foreground">Published report cards</p>
              <p className="mt-1 text-2xl font-semibold">{reportCards.length}</p>
            </article>
            <article className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
              <p className="text-xs text-muted-foreground">Academic progress records</p>
              <p className="mt-1 text-2xl font-semibold">{competencies.length}</p>
            </article>
            <article className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
              <p className="text-xs text-muted-foreground">Attendance records</p>
              <p className="mt-1 text-2xl font-semibold">{attendance.length}</p>
            </article>
          </div>

          <div className="grid min-w-0 gap-4 lg:grid-cols-2">
            <article className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
              <h4 className="font-semibold">Report cards</h4>
              {reportCards.length ? (
                <ul className="mt-3 divide-y">
                  {reportCards.map((card, index) => (
                    <li
                      key={String(card.id ?? index)}
                      className="flex min-w-0 flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <p className="break-words text-sm font-medium">
                          {String(card.term ?? "School report")} · {String(card.academic_year ?? "")}
                        </p>
                        {card.summary ? (
                          <p className="mt-1 break-words text-xs text-muted-foreground">
                            {String(card.summary)}
                          </p>
                        ) : null}
                      </div>
                      {card.id ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="w-full shrink-0 sm:w-auto"
                          onClick={() => void downloadReport(card.id)}
                        >
                          Download report
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-3 text-sm text-muted-foreground">
                  Published report cards will appear here.
                </p>
              )}
            </article>
            <article className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
              <h4 className="font-semibold">Recent attendance</h4>
              {attendance.length ? (
                <ul className="mt-3 divide-y">
                  {attendance.slice(0, 10).map((record, index) => (
                    <li key={String(record.id ?? index)} className="flex justify-between gap-3 py-2">
                      <span className="break-words text-sm">
                        {String(record.attendance_date ?? "")}
                      </span>
                      <span className="shrink-0 text-sm capitalize text-muted-foreground">
                        {String(record.status ?? "")}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-3 text-sm text-muted-foreground">
                  Attendance records will appear here when the school records them.
                </p>
              )}
            </article>
            <article className="min-w-0 rounded-xl border bg-card p-4 sm:p-5">
              <h4 className="font-semibold">Academic progress</h4>
              {competencies.length ? (
                <ul className="mt-3 divide-y">
                  {competencies.slice(0, 10).map((record, index) => (
                    <li key={String(record.id ?? index)} className="py-2">
                      <p className="break-words text-sm font-medium">
                        {String(record.name ?? record.title ?? record.competency ?? "Progress record")}
                      </p>
                      <p className="break-words text-xs capitalize text-muted-foreground">
                        {String(record.level ?? record.status ?? record.result ?? "")}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-3 text-sm text-muted-foreground">
                  Academic progress records will appear here when the school records them.
                </p>
              )}
            </article>
          </div>
        </>
      )}
    </div>
  );
}

function TeacherPortalSection({ instructorLabel }: { instructorLabel: string }) {
  const portal = useQuery({
    queryKey: ["school-teacher-portal"],
    queryFn: () => apiRequest<Record<string, unknown>>("/school/teacher/portal"),
    retry: false,
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={portal.error} />
      <div className="rounded-xl border bg-card p-5 space-y-2">
        <h3 className="font-semibold text-base">{instructorLabel} Workspace</h3>
        {portal.data && (
          <pre className="overflow-x-auto rounded-md bg-muted/40 p-3 text-xs">
            {JSON.stringify(portal.data, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}

function AnalyticsSection({ learnersLabel }: { learnersLabel: string }) {
  const dashboard = useQuery({
    queryKey: ["school-dashboard"],
    queryFn: () => apiRequest<Record<string, unknown>>("/school/dashboard"),
    retry: false,
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={dashboard.error} />
      <div className="rounded-xl border bg-card p-5 space-y-3">
        <h3 className="font-semibold text-base">{learnersLabel} &amp; Institutional Analytics</h3>
        {dashboard.data && (
          <pre className="overflow-x-auto rounded-md bg-muted/40 p-3 text-xs">
            {JSON.stringify(dashboard.data, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}
