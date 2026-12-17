import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import type { WorkspaceProductProfile } from "@/lib/product-centre";

type Props = {
  profile: WorkspaceProductProfile;
  sectionKey: string;
  branchId?: string | null;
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
};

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

export function EducationModuleWorkspace({ profile, sectionKey, branchId }: Props) {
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
    return <StudentPortalSection />;
  }
  if (sectionKey === "edu.teacher_portal") {
    return <TeacherPortalSection instructorLabel={terms.instructor} />;
  }
  if (sectionKey === "edu.education_analytics_reports") {
    return <AnalyticsSection learnersLabel={terms.learners} />;
  }

  return (
    <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">
      Operational controls for <strong className="text-foreground">{sectionKey}</strong> are active
      for {profile.display_name}. Use the API endpoints associated with this module or return to the
      workspace dashboard.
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
              <li className="py-3 text-xs text-muted-foreground">
                No academic years configured yet.
              </li>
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
    queryFn: () =>
      apiRequest<Array<{ id: number; code: string; name: string; credit_value: number }>>(
        "/education/units",
      ),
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
        },
      }),
    onSuccess: (created) => {
      setMessage(`Department "${created.name}" created.`);
      setDeptName("");
      setDeptCode("");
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
            className="grid gap-3 sm:grid-cols-3 items-end"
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
}: {
  isTertiary: boolean;
  learnerLabel: string;
  learnersLabel: string;
  branchId?: string | null;
}) {
  const queryClient = useQueryClient();
  const [admNo, setAdmNo] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [message, setMessage] = useState<string | null>(null);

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

  return (
    <div className="space-y-4">
      <StatusBanner
        error={schoolLearners.error ?? eduStudents.error ?? createSchoolApplicant.error}
        success={message}
      />
      <div className="rounded-xl border bg-card p-5 space-y-4">
        <h3 className="font-semibold text-base">{learnersLabel} Registry</h3>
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

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-4">Number</th>
                <th className="py-2 pr-4">Full Name</th>
                <th className="py-2">Status</th>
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
                    <td className="py-2 capitalize">{row.status}</td>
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
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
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
      <StatusBanner error={exams.error ?? assessments.error} />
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
      apiRequest<
        Array<{ id: number; learner_id: number; status: string; attendance_date: string }>
      >("/school/attendance"),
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
  const portal = useQuery({
    queryKey: ["school-guardian-portal"],
    queryFn: () => apiRequest<Record<string, unknown>>("/school/guardian/portal"),
    retry: false,
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={portal.error} />
      <div className="rounded-xl border bg-card p-5 space-y-2">
        <h3 className="font-semibold text-base">Linked {learnersLabel} Overview</h3>
        {portal.data ? (
          <pre className="overflow-x-auto rounded-md bg-muted/40 p-3 text-xs">
            {JSON.stringify(portal.data, null, 2)}
          </pre>
        ) : null}
      </div>
    </div>
  );
}

function StudentPortalSection() {
  const me = useQuery({
    queryKey: ["edu-student-me"],
    queryFn: () => apiRequest<EducationStudentRow>("/education/students/me"),
    retry: false,
  });

  return (
    <div className="space-y-4">
      <StatusBanner error={me.error} />
      {me.data && (
        <div className="rounded-xl border bg-card p-5 space-y-2 text-sm">
          <h3 className="font-semibold text-base">{me.data.full_name}</h3>
          <p className="text-xs text-muted-foreground">
            Student No: {me.data.student_number} · Level {me.data.current_level} · {me.data.status}
          </p>
        </div>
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
