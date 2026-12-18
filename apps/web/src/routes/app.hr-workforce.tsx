import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import {
  apiDownload,
  apiRequest,
  apiUpload,
  describeApiError,
  getActiveOrganizationId,
  getActiveBranchId,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

export const Route = createFileRoute("/app/hr-workforce")({
  head: () => pageHead("HR Workforce | OneCore", "Guided HR lifecycle and employee self-service."),
  component: HRWorkforcePage,
});

const candidateStatusOptions = ["draft", "applied", "screening", "shortlisted", "interview", "offered", "offer_accepted", "offer_declined", "offer_withdrawn", "hired", "rejected", "withdrawn"] as const;
const workflows = [
  {
    id: "candidates",
    label: "Recruitment & applicants",
    fields: [
      "Position applied for",
      "Candidate email",
      "Phone",
      "Application source",
      "CV/document URL",
      "Screening notes",
    ],
  },
  {
    id: "contracts",
    label: "Contracts",
    fields: [
      "Contract type",
      "Start date",
      "End date",
      "Agreed salary",
      "Currency",
      "Signed contract URL",
    ],
  },
  {
    id: "onboarding",
    label: "Onboarding",
    fields: [
      "Start date",
      "Onboarding checklist",
      "Documents required",
      "Equipment to issue",
      "Induction owner",
    ],
  },
  {
    id: "shifts",
    label: "Shifts & workforce",
    fields: [
      "Shift date",
      "Start time",
      "End time",
      "Work location",
      "Required roles",
      "Break minutes",
    ],
  },
  {
    id: "reviews",
    label: "Performance reviews",
    fields: [
      "Review period",
      "Objectives",
      "Self-assessment",
      "Manager feedback",
      "Rating",
      "Development plan",
    ],
  },
  {
    id: "training",
    label: "Training & development",
    fields: [
      "Course",
      "Provider",
      "Start date",
      "Completion date",
      "Training cost",
      "Certificate URL",
    ],
  },
  {
    id: "disciplinary",
    label: "Disciplinary management",
    fields: [
      "Case reference",
      "Allegation",
      "Incident date",
      "Investigator",
      "Hearing date",
      "Evidence summary",
      "Outcome",
    ],
  },
  {
    id: "statutory-filings",
    label: "Statutory filings",
    fields: [
      "Authority (KRA/NSSF/SHA)",
      "Filing period",
      "Return type",
      "Amount due",
      "Due date",
      "Provider reference",
      "Receipt URL",
    ],
  },
  {
    id: "payment-instructions",
    label: "External payment instructions",
    fields: [
      "Provider/bank",
      "Beneficiary",
      "Amount",
      "Currency",
      "Destination reference",
      "Payment reference",
      "Approval reference",
    ],
  },
];
export const HR_WORKFLOW_STATUSES: Record<string, string[]> = {
  candidates: [
    "draft",
    "applied",
    "screening",
    "shortlisted",
    "interview",
    "offered",
    "offer_accepted",
    "offer_declined",
    "offer_withdrawn",
    "hired",
    "rejected",
    "withdrawn",
  ],
  contracts: ["draft", "pending_signature", "active", "renewal_due", "expired", "terminated"],
  onboarding: [
    "not_started",
    "in_progress",
    "awaiting_documents",
    "ready_for_work",
    "completed",
    "cancelled",
  ],
  shifts: ["draft", "published", "assigned", "completed", "cancelled"],
  reviews: ["draft", "self_assessment", "manager_review", "calibration", "acknowledged", "closed"],
  training: ["planned", "enrolled", "in_progress", "completed", "failed", "cancelled"],
  disciplinary: [
    "open",
    "investigation",
    "hearing_scheduled",
    "decision_pending",
    "warning_issued",
    "appealed",
    "closed",
  ],
  "statutory-filings": [
    "draft",
    "review",
    "approved",
    "ready_to_submit",
    "submitted",
    "accepted",
    "rejected",
    "payment_pending",
    "paid",
    "reconciled",
  ],
  "payment-instructions": [
    "draft",
    "approved",
    "queued",
    "sent",
    "confirmed",
    "failed",
    "reversed",
  ],
};
function HRWorkforcePage() {
  const [kind, setKind] = useState("candidates"),
    [title, setTitle] = useState(""),
    [employeeId, setEmployeeId] = useState(""),
    [branchId, setBranchId] = useState(""),
    [values, setValues] = useState<Record<string, string>>({});
  const [requestTitle, setRequestTitle] = useState(""),
    [requestDetails, setRequestDetails] = useState("");
  const [leaveType, setLeaveType] = useState("annual"),
    [leaveStart, setLeaveStart] = useState(""),
    [leaveEnd, setLeaveEnd] = useState(""),
    [leaveDays, setLeaveDays] = useState("1"),
    [leaveReason, setLeaveReason] = useState("");
  const [resignationDate, setResignationDate] = useState(""),
    [resignationReason, setResignationReason] = useState("");
  const [payrollRunId, setPayrollRunId] = useState(""),
    [authority, setAuthority] = useState("KRA");
  const [hireForm, setHireForm] = useState({
    employee_number: "",
    first_name: "",
    last_name: "",
    email: "",
    phone: "",
    hire_date: "",
    branch_id: "",
  });
  const [interviewForm, setInterviewForm] = useState({
    stage: "first_round",
    starts_at: "",
    ends_at: "",
    timezone_name: "Africa/Nairobi",
    location: "",
    meeting_url: "",
    interviewer_user_ids: "",
  });
  const [interviewOutcome, setInterviewOutcome] = useState<
    Record<string, { outcome: string; feedback: string }>
  >({});
  const [candidateSearch, setCandidateSearch] = useState("");
  const [candidateStatus, setCandidateStatus] = useState("");
  const [offerAcceptanceNote, setOfferAcceptanceNote] = useState("I accept the employment offer"),
    [offerAcceptanceReference, setOfferAcceptanceReference] = useState(""),
    [offerTermsAcceptedId, setOfferTermsAcceptedId] = useState<number | null>(null),
    [offerDecisionReason, setOfferDecisionReason] = useState("");
  const [onboardingEmployeeId, setOnboardingEmployeeId] = useState(""),
    [onboardingNote, setOnboardingNote] = useState(""),
    [onboardingEvidence, setOnboardingEvidence] = useState(""),
    [activationReason, setActivationReason] = useState("");
  const [interviewCandidateId, setInterviewCandidateId] = useState<number | null>(null),
    [selectedInterviewId, setSelectedInterviewId] = useState<number | null>(null),
    [rescheduleInterviewId, setRescheduleInterviewId] = useState<number | null>(null);
  const [evaluationForm, setEvaluationForm] = useState({
    recommendation: "yes",
    feedback: "",
    strengths: "",
    weaknesses: "",
    technical: "3",
    qualifications: "3",
    communication: "3",
    problem_solving: "3",
  });
  const [offerForm, setOfferForm] = useState({
    position: "",
    department: "",
    salary: "",
    currency: "KES",
    employment_type: "permanent",
    valid_until: "",
    benefits: "",
    contract_file_id: "",
    terms_version: "employment-v1",
    terms_text: "",
  });
  const [checklistDraft, setChecklistDraft] = useState({
    title: "",
    assigned_user_id: "",
    due_date: "",
  });
  const [contractSignature, setContractSignature] = useState({
    signed_contract_url: "",
    signed_at: "",
    signed_by: "",
  });
  const [onboardingForm, setOnboardingForm] = useState({
    phone: "",
    date_of_birth: "",
    residential_address: "",
    emergency_contact_name: "",
    emergency_contact_phone: "",
  });
  const [bankForm, setBankForm] = useState({
    bank_name: "",
    branch_name: "",
    account_number: "",
    account_holder_name: "",
    bank_email: "",
    payslip_email: "",
    payslip_email_enabled: null as boolean | null,
  });
  const [bankVerification, setBankVerification] = useState({
    decision: "verified",
    evidence_reference: "",
    note: "",
  });

  const activeOrgId = getActiveOrganizationId() ?? "";
  const activeBranchId = getActiveBranchId() ?? "";
  const qc = useQueryClient(),
    selected = workflows.find((w) => w.id === kind)!;
  const records = useQuery({
    queryKey: [
      "hr-workforce",
      activeOrgId,
      activeBranchId,
      kind,
      kind === "candidates" ? candidateSearch : "",
      kind === "candidates" ? candidateStatus : "",
    ],
    queryFn: () => {
      const params = new URLSearchParams();
      if (kind === "candidates" && candidateSearch.trim())
        params.set("search", candidateSearch.trim());
      if (kind === "candidates" && candidateStatus) params.set("status", candidateStatus);
      if (activeBranchId) params.set("branch_id", activeBranchId);
      const suffix = params.toString();
      return apiRequest<any[]>("/api/v1/hr/workforce/" + kind + (suffix ? "?" + suffix : ""));
    },
  });
  const interviewers = useQuery({
    queryKey: ["hr-workforce-interviewers", activeOrgId, activeBranchId],
    queryFn: () =>
      apiRequest<Array<{ user_id: number; name: string; role: string }>>(
        "/api/v1/hr/workforce/interviewers",
      ),
    enabled: kind === "candidates",
    retry: false,
  });
  const assignees = useQuery({
    queryKey: ["hr-workforce-assignees", activeOrgId, activeBranchId],
    queryFn: () =>
      apiRequest<Array<{ user_id: number; name: string; role: string; branch_scope: string }>>(
        "/api/v1/hr/workforce/assignees",
      ),
    enabled: kind === "onboarding",
    retry: false,
  });
  const onboardingTasks = useQuery({
    queryKey: ["hr-onboarding-tasks", activeOrgId, activeBranchId, onboardingEmployeeId],
    queryFn: () =>
      apiRequest<any[]>("/api/v1/hr/employees/" + onboardingEmployeeId + "/onboarding/tasks"),
    enabled: /^[0-9]+$/.test(onboardingEmployeeId),
  });
  const completeOnboardingTask = useMutation({
    mutationFn: (taskId: number) =>
      apiRequest(
        "/api/v1/hr/employees/" +
          onboardingEmployeeId +
          "/onboarding/tasks/" +
          taskId +
          "/complete",
        {
          method: "POST",
          body: { completion_note: onboardingNote, evidence_reference: onboardingEvidence },
        },
      ),
    onSuccess: () => {
      toast.success("Onboarding task completed");
      qc.invalidateQueries({
        queryKey: ["hr-onboarding-tasks", activeOrgId, activeBranchId, onboardingEmployeeId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const activateOnboardedEmployee = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/employees/" + onboardingEmployeeId + "/onboarding/activate", {
        method: "POST",
        body: { reason: activationReason },
      }),
    onSuccess: () => {
      toast.success("Employee activated; self-service access is now enabled");
      qc.invalidateQueries({
        queryKey: ["hr-onboarding-tasks", activeOrgId, activeBranchId, onboardingEmployeeId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });

  const create = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/workforce/" + kind, {
        method: "POST",
        body: {
          title,
          employee_id: employeeId ? Number(employeeId) : null,
          branch_id: branchId || null,
          payload: values,
          employee_visible: false,
        },
      }),
    onSuccess: () => {
      toast.success("HR record created");
      setTitle("");
      setEmployeeId("");
      setBranchId("");
      setValues({});
      qc.invalidateQueries({ queryKey: ["hr-workforce", activeOrgId, activeBranchId, kind] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const transition = useMutation({
    mutationFn: (v: { id: number; status: string }) =>
      apiRequest("/api/v1/hr/workforce/" + kind + "/" + v.id + "/transition", {
        method: "POST",
        body: { status: v.status, reason: "Status updated in HR workspace" },
      }),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["hr-workforce", activeOrgId, activeBranchId, kind] }),
    onError: (e) => toast.error(describeApiError(e)),
  });
  const issueOffer = useMutation({
    mutationFn: (candidateId: number) =>
      apiRequest("/api/v1/hr/workforce/candidates/" + candidateId + "/offers", {
        method: "POST",
        body: {
          position: offerForm.position,
          department: offerForm.department,
          salary: offerForm.salary,
          currency: offerForm.currency,
          employment_type: offerForm.employment_type,
          valid_until: offerForm.valid_until,
          benefits: offerForm.benefits ? { summary: offerForm.benefits } : {},
          contract_file_id: Number(offerForm.contract_file_id),
          terms_version: offerForm.terms_version,
          terms_text: offerForm.terms_text,
        },
      }),
    onSuccess: () => {
      toast.success("Employment offer and versioned contract issued");
      setOfferForm({
        position: "",
        department: "",
        salary: "",
        currency: "KES",
        employment_type: "permanent",
        valid_until: "",
        benefits: "",
        contract_file_id: "",
        terms_version: "employment-v1",
        terms_text: "",
      });
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "candidates"],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });

  const scheduleInterview = useMutation({
    mutationFn: (id: number) => {
      const interviewerIds = [
        ...new Set(
          interviewForm.interviewer_user_ids
            .split(",")
            .map((v) => Number(v.trim()))
            .filter((v) => Number.isInteger(v) && v > 0),
        ),
      ];
      const starts = new Date(interviewForm.starts_at),
        ends = new Date(interviewForm.ends_at);
      if (
        Number.isNaN(starts.getTime()) ||
        Number.isNaN(ends.getTime()) ||
        starts.getTime() <= Date.now() ||
        ends <= starts
      )
        throw new Error("Choose a valid future interview time");
      if (!interviewerIds.length) throw new Error("Enter at least one eligible interviewer ID");
      return apiRequest("/api/v1/hr/workforce/candidates/" + id + "/interviews", {
        method: "POST",
        body: {
          stage: interviewForm.stage,
          starts_at: starts.toISOString(),
          ends_at: ends.toISOString(),
          timezone_name: interviewForm.timezone_name,
          location: interviewForm.location,
          meeting_url: interviewForm.meeting_url,
          interviewer_user_ids: interviewerIds,
        },
      });
    },
    onSuccess: () => {
      toast.success("Structured interview scheduled");
      setInterviewForm((v) => ({
        ...v,
        starts_at: "",
        ends_at: "",
        location: "",
        meeting_url: "",
      }));
      if (interviewCandidateId)
        qc.invalidateQueries({
          queryKey: ["hr-candidate-interviews", activeOrgId, activeBranchId, interviewCandidateId],
        });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const recordInterviewOutcome = useMutation({
    mutationFn: (v: { id: number; interviewId: string }) => {
      const form = interviewOutcome[v.interviewId] || { outcome: "passed", feedback: "" };
      return apiRequest(
        "/api/v1/hr/workforce/candidates/" +
          v.id +
          "/interviews/" +
          encodeURIComponent(v.interviewId) +
          "/outcome",
        { method: "POST", body: form },
      );
    },
    onSuccess: () => {
      toast.success("Interview outcome saved");
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "candidates"],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const candidateInterviews = useQuery({
    queryKey: ["hr-candidate-interviews", activeOrgId, activeBranchId, interviewCandidateId],
    queryFn: () =>
      apiRequest<any[]>("/api/v1/hr/workforce/candidates/" + interviewCandidateId + "/interviews"),
    enabled: kind === "candidates" && interviewCandidateId !== null,
  });
  const interviewEvaluations = useQuery({
    queryKey: ["hr-interview-evaluations", activeOrgId, activeBranchId, selectedInterviewId],
    queryFn: () =>
      apiRequest<any[]>("/api/v1/hr/interviews/" + selectedInterviewId + "/evaluations"),
    enabled: selectedInterviewId !== null,
  });
  const rescheduleInterview = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/api/v1/hr/interviews/" + id + "/reschedule", {
        method: "POST",
        body: {
          starts_at: new Date(interviewForm.starts_at).toISOString(),
          ends_at: new Date(interviewForm.ends_at).toISOString(),
          timezone_name: interviewForm.timezone_name,
          location: interviewForm.location,
          meeting_url: interviewForm.meeting_url,
          reason: "Rescheduled by authorized HR operator",
        },
      }),
    onSuccess: () => {
      toast.success("Interview rescheduled");
      setRescheduleInterviewId(null);
      if (interviewCandidateId)
        qc.invalidateQueries({
          queryKey: ["hr-candidate-interviews", activeOrgId, activeBranchId, interviewCandidateId],
        });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const cancelInterview = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/api/v1/hr/interviews/" + id + "/cancel", {
        method: "POST",
        body: { reason: "Cancelled by authorized HR operator" },
      }),
    onSuccess: () => {
      toast.success("Interview cancelled");
      if (interviewCandidateId)
        qc.invalidateQueries({
          queryKey: ["hr-candidate-interviews", activeOrgId, activeBranchId, interviewCandidateId],
        });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const attendance = useMutation({
    mutationFn: (v: { id: number; userId: number; status: string }) =>
      apiRequest("/api/v1/hr/interviews/" + v.id + "/attendance", {
        method: "POST",
        body: { interviewer_user_id: v.userId, attendance_status: v.status },
      }),
    onSuccess: () => {
      if (interviewCandidateId)
        qc.invalidateQueries({
          queryKey: ["hr-candidate-interviews", activeOrgId, activeBranchId, interviewCandidateId],
        });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const declareConflict = useMutation({
    mutationFn: (v: { id: number; userId: number; reason: string }) =>
      apiRequest("/api/v1/hr/interviews/" + v.id + "/panelists/" + v.userId + "/conflict", {
        method: "POST",
        body: { reason: v.reason },
      }),
    onSuccess: () => {
      toast.success("Conflict recorded; interviewer is recused");
      if (interviewCandidateId)
        qc.invalidateQueries({
          queryKey: ["hr-candidate-interviews", activeOrgId, activeBranchId, interviewCandidateId],
        });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const submitEvaluation = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/api/v1/hr/interviews/" + id + "/evaluations", {
        method: "POST",
        body: {
          recommendation: evaluationForm.recommendation,
          feedback: evaluationForm.feedback,
          strengths: evaluationForm.strengths,
          weaknesses: evaluationForm.weaknesses,
          scores: [
            {
              criterion_code: "technical_ability",
              criterion_label: "Technical ability",
              weight: "1",
              score: evaluationForm.technical,
            },
            {
              criterion_code: "qualifications",
              criterion_label: "Qualifications",
              weight: "1",
              score: evaluationForm.qualifications,
            },
            {
              criterion_code: "communication",
              criterion_label: "Communication",
              weight: "1",
              score: evaluationForm.communication,
            },
            {
              criterion_code: "problem_solving",
              criterion_label: "Problem solving",
              weight: "1",
              score: evaluationForm.problem_solving,
            },
          ],
        },
      }),
    onSuccess: () => {
      toast.success("Your independent interview evaluation was submitted");
      if (selectedInterviewId)
        qc.invalidateQueries({
          queryKey: ["hr-interview-evaluations", activeOrgId, activeBranchId, selectedInterviewId],
        });
      setEvaluationForm((v) => ({ ...v, feedback: "", strengths: "", weaknesses: "" }));
    },
    onError: (e) => toast.error(describeApiError(e)),
  });

  const addChecklistItem = useMutation({
    mutationFn: (recordId: number) =>
      apiRequest<any>("/api/v1/hr/workforce/onboarding/" + recordId + "/checklist", {
        method: "POST",
        body: {
          title: checklistDraft.title,
          assigned_user_id: checklistDraft.assigned_user_id
            ? Number(checklistDraft.assigned_user_id)
            : null,
          due_date: checklistDraft.due_date || null,
        },
      }),
    onSuccess: () => {
      toast.success("Onboarding task assigned");
      setChecklistDraft({ title: "", assigned_user_id: "", due_date: "" });
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "onboarding"],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const updateChecklistItem = useMutation({
    mutationFn: (v: { recordId: number; itemId: string; completed: boolean }) =>
      apiRequest<any>(
        "/api/v1/hr/workforce/onboarding/" +
          v.recordId +
          "/checklist/" +
          encodeURIComponent(v.itemId),
        {
          method: "PATCH",
          body: { completed: v.completed, notes: v.completed ? "Task completed and verified" : "" },
        },
      ),
    onSuccess: () => {
      toast.success("Onboarding checklist updated");
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "onboarding"],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const recordContractSignature = useMutation({
    mutationFn: (recordId: number) => {
      const signedAt = new Date(contractSignature.signed_at);
      if (!contractSignature.signed_contract_url.trim().startsWith("https://"))
        throw new Error("Provide a secure HTTPS signed-contract reference.");
      if (!contractSignature.signed_by.trim() || contractSignature.signed_by.trim().length < 2)
        throw new Error("Enter the signer's full name.");
      if (
        !contractSignature.signed_at ||
        Number.isNaN(signedAt.getTime()) ||
        signedAt.getTime() > Date.now()
      )
        throw new Error("Enter a valid past signature date and time.");
      return apiRequest<any>("/api/v1/hr/workforce/contracts/" + recordId + "/signature", {
        method: "POST",
        body: {
          signed_contract_url: contractSignature.signed_contract_url.trim(),
          signed_at: signedAt.toISOString(),
          signed_by: contractSignature.signed_by.trim(),
        },
      });
    },
    onSuccess: () => {
      toast.success("Signed contract evidence recorded");
      setContractSignature({ signed_contract_url: "", signed_at: "", signed_by: "" });
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "contracts"],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const profile = useQuery({
    queryKey: ["hr-self-service", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any>("/api/v1/hr/self-service/me"),
  });
  const employeeOnboarding = useQuery({
    queryKey: ["hr-self-service-onboarding", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any>("/api/v1/hr/self-service/onboarding"),
    enabled: !!activeOrgId,
    retry: false,
  });
  const employeeBankDetails = useQuery({
    queryKey: ["hr-self-service-bank-details", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any>("/api/v1/hr/self-service/onboarding/bank-details"),
    enabled: !!employeeOnboarding.data?.employee || !!profile.data?.employee,
    retry: false,
  });
  const saveEmployeeBankDetails = useMutation({
    mutationFn: () => {
      const saved = employeeBankDetails.data?.details || {};
      return apiRequest("/api/v1/hr/self-service/onboarding/bank-details", {
        method: "PUT",
        body: {
          bank_name: bankForm.bank_name || saved.bank_name || "",
          branch_name: bankForm.branch_name || saved.branch_name || "",
          account_number: bankForm.account_number || saved.account_number || "",
          account_holder_name: bankForm.account_holder_name || saved.account_holder_name || "",
          bank_email: bankForm.bank_email || saved.bank_email || "",
          payslip_email:
            bankForm.payslip_email ||
            saved.payslip_email ||
            employeeOnboarding.data?.employee?.email ||
            "",
          payslip_email_enabled: bankForm.payslip_email_enabled ?? !!saved.payslip_email_enabled,
        },
      });
    },
    onSuccess: () => {
      toast.success("Encrypted bank details submitted for independent verification");
      qc.invalidateQueries({
        queryKey: ["hr-self-service-bank-details", activeOrgId, activeBranchId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const onboardingReviewDocs = useQuery({
    queryKey: ["hr-onboarding-review-documents", activeOrgId, activeBranchId],
    queryFn: () =>
      apiRequest<any[]>("/api/v1/hr/employees/onboarding/documents?status=pending_review"),
    enabled: kind === "onboarding",
    retry: false,
  });
  const reviewOnboardingDocument = useMutation({
    mutationFn: (v: {
      employeeId: number;
      documentId: number;
      decision: "approved" | "rejected";
    }) =>
      apiRequest(
        "/api/v1/hr/employees/" +
          v.employeeId +
          "/onboarding/documents/" +
          v.documentId +
          "/review",
        {
          method: "POST",
          body: {
            decision: v.decision,
            note:
              v.decision === "approved"
                ? "Evidence reviewed and accepted"
                : "Please upload a clearer or corrected document",
          },
        },
      ),
    onSuccess: () => {
      toast.success("Document review recorded");
      qc.invalidateQueries({
        queryKey: ["hr-onboarding-review-documents", activeOrgId, activeBranchId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const employeeReadiness = useQuery({
    queryKey: ["hr-onboarding-readiness", activeOrgId, activeBranchId, onboardingEmployeeId],
    queryFn: () =>
      apiRequest<any>("/api/v1/hr/employees/" + onboardingEmployeeId + "/onboarding/readiness"),
    enabled: /^[0-9]+$/.test(onboardingEmployeeId),
    retry: false,
  });
  const employeeBankForReview = useQuery({
    queryKey: ["hr-onboarding-bank-review", activeOrgId, activeBranchId, onboardingEmployeeId],
    queryFn: () =>
      apiRequest<any>("/api/v1/hr/employees/" + onboardingEmployeeId + "/onboarding/bank-details"),
    enabled: /^[0-9]+$/.test(onboardingEmployeeId),
    retry: false,
  });
  const verifyEmployeeBank = useMutation({
    mutationFn: (decision: "verified" | "rejected") =>
      apiRequest(
        "/api/v1/hr/employees/" + onboardingEmployeeId + "/onboarding/bank-details/verify",
        { method: "POST", body: { ...bankVerification, decision } },
      ),
    onSuccess: () => {
      toast.success("Bank verification decision recorded");
      qc.invalidateQueries({
        queryKey: ["hr-onboarding-readiness", activeOrgId, activeBranchId, onboardingEmployeeId],
      });
      qc.invalidateQueries({
        queryKey: ["hr-onboarding-bank-review", activeOrgId, activeBranchId, onboardingEmployeeId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const saveEmployeeOnboarding = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/self-service/onboarding", {
        method: "PUT",
        body: {
          phone:
            onboardingForm.phone ||
            employeeOnboarding.data?.profile?.phone ||
            employeeOnboarding.data?.employee?.phone ||
            "",
          date_of_birth:
            onboardingForm.date_of_birth || employeeOnboarding.data?.profile?.date_of_birth || "",
          residential_address:
            onboardingForm.residential_address ||
            employeeOnboarding.data?.profile?.residential_address ||
            "",
          emergency_contact_name:
            onboardingForm.emergency_contact_name ||
            employeeOnboarding.data?.profile?.emergency_contact_name ||
            "",
          emergency_contact_phone:
            onboardingForm.emergency_contact_phone ||
            employeeOnboarding.data?.profile?.emergency_contact_phone ||
            "",
        },
      }),
    onSuccess: () => {
      toast.success("Personal onboarding details saved");
      qc.invalidateQueries({
        queryKey: ["hr-self-service-onboarding", activeOrgId, activeBranchId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const uploadOnboardingDocument = useMutation({
    mutationFn: ({ documentType, file }: { documentType: string; file: File }) => {
      const data = new FormData();
      data.append("file", file);
      return apiUpload("/api/v1/hr/self-service/onboarding/documents/" + documentType, data);
    },
    onSuccess: () => {
      toast.success("Document uploaded securely for HR review");
      qc.invalidateQueries({
        queryKey: ["hr-self-service-onboarding", activeOrgId, activeBranchId],
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const myOffers = useQuery({
    queryKey: ["hr-self-service-offers", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any[]>("/api/v1/hr/self-service/offers"),
  });
  const acceptOffer = useMutation({
    mutationFn: (offer: any) =>
      apiRequest("/api/v1/hr/self-service/offers/" + offer.id + "/accept", {
        method: "POST",
        body: {
          terms_accepted: offerTermsAcceptedId === offer.id,
          terms_version: offer.terms_version,
          acceptance_note: offerAcceptanceNote,
          acceptance_reference: offerAcceptanceReference,
        },
      }),
    onSuccess: () => {
      toast.success("Versioned employment terms accepted; HR will complete hiring and onboarding");
      setOfferAcceptanceReference("");
      setOfferTermsAcceptedId(null);
      qc.invalidateQueries({ queryKey: ["hr-self-service-offers", activeOrgId, activeBranchId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const declineOffer = useMutation({
    mutationFn: (id: number) =>
      apiRequest("/api/v1/hr/self-service/offers/" + id + "/decline", {
        method: "POST",
        body: { reason: offerDecisionReason },
      }),
    onSuccess: () => {
      toast.success("Offer declined and recorded");
      setOfferDecisionReason("");
      qc.invalidateQueries({ queryKey: ["hr-self-service-offers", activeOrgId, activeBranchId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });

  const slips = useQuery({
    queryKey: ["hr-self-payslips", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any[]>("/api/v1/hr/self-service/payslips"),
  });
  const downloadSlip = useMutation({
    mutationFn: async (id: number) => {
      const blob = await apiDownload("/api/v1/hr/self-service/payslips/" + id + ".pdf");
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "onecore-payslip-" + id + ".pdf";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const leaveRows = useQuery({
    queryKey: ["hr-self-leave", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any[]>("/api/v1/hr/self-service/leave"),
  });
  const resignationRows = useQuery({
    queryKey: ["hr-self-offboarding", activeOrgId, activeBranchId],
    queryFn: () => apiRequest<any[]>("/api/v1/hr/self-service/offboarding"),
    enabled: !!profile.data?.employee,
  });
  const leave = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/self-service/leave", {
        method: "POST",
        body: {
          leave_type: leaveType,
          start_date: leaveStart,
          end_date: leaveEnd,
          days: leaveDays,
          reason: leaveReason,
        },
      }),
    onSuccess: () => {
      toast.success("Leave request submitted");
      setLeaveReason("");
      qc.invalidateQueries({ queryKey: ["hr-self-leave"] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const resign = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/self-service/offboarding", {
        method: "POST",
        body: { final_working_date: resignationDate, reason: resignationReason },
      }),
    onSuccess: () => {
      toast.success("Resignation submitted for independent HR approval");
      setResignationReason("");
      qc.invalidateQueries({ queryKey: ["hr-self-offboarding", activeOrgId, activeBranchId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const packageReturn = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/statutory-filings/from-payroll/" + payrollRunId, {
        method: "POST",
        body: { authority },
      }),
    onSuccess: () => {
      toast.success("Statutory return package generated");
      qc.invalidateQueries({ queryKey: ["hr-workforce", "statutory-filings"] });
      setKind("statutory-filings");
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const hire = useMutation({
    mutationFn: (id: number) =>
      apiRequest<any>("/api/v1/hr/workforce/candidates/" + id + "/hire", {
        method: "POST",
        body: {
          ...hireForm,
          branch_id: hireForm.branch_id || null,
          recurring_allowances: {},
          recurring_benefits: {},
          pension_contribution: "0",
          scheduled_minutes_per_day: 480,
        },
      }),
    onSuccess: (result: any) => {
      toast.success("Candidate hired from accepted offer; onboarding tasks are now required");
      setOnboardingEmployeeId(String(result.employee_id));
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "candidates"],
      });
      qc.invalidateQueries({
        queryKey: ["hr-workforce", activeOrgId, activeBranchId, "onboarding"],
      });
      setHireForm({
        employee_number: "",
        first_name: "",
        last_name: "",
        email: "",
        phone: "",
        hire_date: "",
        branch_id: "",
      });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const request = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/hr/self-service/requests", {
        method: "POST",
        body: { request_type: "other", title: requestTitle, details: requestDetails },
      }),
    onSuccess: () => {
      toast.success("Request submitted");
      setRequestTitle("");
      setRequestDetails("");
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  return (
    <SiteLayout>
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8">
        <PageHero
          eyebrow="Customer workspace"
          title="HR & Workforce"
          intro="Guided recruitment, contracts, onboarding, shifts, performance, training, discipline, statutory workflows and employee self-service."
        />
        <div className="grid gap-4 lg:grid-cols-2">
          <Section
            title="Create HR workflow"
            intro="Choose a process and complete its fields. All records are scoped to the active organisation and branch."
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm">
                Workflow
                <select
                  className="mt-1 w-full rounded-md border bg-background p-2"
                  value={kind}
                  onChange={(e) => {
                    setKind(e.target.value);
                    setValues({});
                  }}
                >
                  {workflows.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                Title
                <input
                  className="mt-1 w-full rounded-md border bg-background p-2"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <label className="text-sm">
                Employee ID (optional)
                <input
                  className="mt-1 w-full rounded-md border bg-background p-2"
                  value={employeeId}
                  onChange={(e) => setEmployeeId(e.target.value)}
                />
              </label>
              <label className="text-sm">
                Branch ID (optional)
                <input
                  className="mt-1 w-full rounded-md border bg-background p-2"
                  value={branchId}
                  onChange={(e) => setBranchId(e.target.value)}
                />
              </label>
              {selected.fields.map((field, i) => (
                <label key={field} className="text-sm">
                  {field}
                  <textarea
                    rows={i === selected.fields.length - 1 ? 2 : 1}
                    className="mt-1 w-full rounded-md border bg-background p-2"
                    value={values[field] || ""}
                    onChange={(e) => setValues((v) => ({ ...v, [field]: e.target.value }))}
                  />
                </label>
              ))}
            </div>
            <Button
              className="mt-4"
              disabled={!title.trim() || create.isPending}
              onClick={() => create.mutate()}
            >
              {create.isPending ? "Saving…" : "Create record"}
            </Button>
          </Section>
          <Section
            title="Employee self-service"
            intro="Employee records and applicant offers are resolved from the signed-in account email."
          >
            {" "}
            {(myOffers.data ?? []).length > 0 && (
              <div className="mb-4 space-y-3 rounded-lg border p-3">
                <h3 className="font-semibold">Employment offers awaiting your response</h3>
                {(myOffers.data ?? []).map((offer: any) => (
                  <div key={offer.id} className="space-y-2 rounded-md bg-muted p-3">
                    <p className="font-semibold">
                      {offer.position} · {offer.department}
                    </p>
                    <p>
                      {offer.currency} {offer.salary} · {offer.employment_type.replaceAll("_", " ")}{" "}
                      · Valid until {offer.valid_until}
                    </p>
                    <p className="text-sm">{Object.values(offer.benefits || {}).join(" · ")}</p>
                    {offer.contract_file_id && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          try {
                            const result = await apiRequest<{ url: string }>(
                              "/api/v1/hr/self-service/offers/" + offer.id + "/contract",
                            );
                            window.open(result.url, "_blank", "noopener,noreferrer");
                          } catch (e) {
                            toast.error(describeApiError(e));
                          }
                        }}
                      >
                        Download contract PDF
                      </Button>
                    )}
                    <p className="text-xs text-muted-foreground">
                      Terms version: {offer.terms_version || "Contract not attached"}
                    </p>
                    <div className="max-h-40 overflow-auto whitespace-pre-wrap rounded-md border bg-background p-3 text-sm">
                      {offer.terms_text ||
                        "HR must attach the versioned employment contract before acceptance."}
                    </div>
                    <label className="flex items-start gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={offerTermsAcceptedId === offer.id}
                        onChange={(e) =>
                          setOfferTermsAcceptedId(e.target.checked ? offer.id : null)
                        }
                      />
                      I have reviewed and agree to the employment contract terms and conditions
                      shown above.
                    </label>
                    <input
                      className="w-full rounded-md border bg-background p-2"
                      placeholder="Acceptance reference (e.g. signed document reference)"
                      value={offerAcceptanceReference}
                      onChange={(e) => setOfferAcceptanceReference(e.target.value)}
                    />
                    <Button
                      disabled={
                        !offer.contract_file_id ||
                        !offer.terms_version ||
                        !offer.terms_text ||
                        offerTermsAcceptedId !== offer.id ||
                        offerAcceptanceNote.trim().length < 3 ||
                        offerAcceptanceReference.trim().length < 3 ||
                        acceptOffer.isPending
                      }
                      onClick={() => acceptOffer.mutate(offer)}
                    >
                      Accept this offer
                    </Button>
                    <input
                      className="w-full rounded-md border bg-background p-2"
                      placeholder="Reason if declining"
                      value={offerDecisionReason}
                      onChange={(e) => setOfferDecisionReason(e.target.value)}
                    />
                    <Button
                      variant="outline"
                      disabled={offerDecisionReason.trim().length < 3 || declineOffer.isPending}
                      onClick={() => declineOffer.mutate(offer.id)}
                    >
                      Decline offer
                    </Button>
                  </div>
                ))}
              </div>
            )}
            {myOffers.isError && (
              <p className="text-sm text-destructive">{describeApiError(myOffers.error)}</p>
            )}
            {profile.data?.employee ? (
              <div className="space-y-2 text-sm">
                <p className="font-semibold">
                  {profile.data.employee.first_name} {profile.data.employee.last_name}
                </p>
                <p>
                  {profile.data.employee.employee_number} · {profile.data.employee.job_title}
                </p>
                <p>
                  {profile.data.employee.department} · {profile.data.employee.employment_status}
                </p>
                <div className="space-y-3 border-t pt-3">
                  <h3 className="font-semibold">Bank details and payslip email preferences</h3>
                  <p className="text-xs text-muted-foreground">
                    Your bank contact email is separate from payslip delivery. Payslip emails are
                    sent only to your signed-in OneCore account email after confirmed payroll
                    settlement.
                  </p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <input
                      className="rounded-md border bg-background p-2"
                      placeholder="Bank name"
                      value={
                        bankForm.bank_name || employeeBankDetails.data?.details?.bank_name || ""
                      }
                      onChange={(e) => setBankForm((v) => ({ ...v, bank_name: e.target.value }))}
                    />
                    <input
                      className="rounded-md border bg-background p-2"
                      placeholder="Bank branch"
                      value={
                        bankForm.branch_name || employeeBankDetails.data?.details?.branch_name || ""
                      }
                      onChange={(e) => setBankForm((v) => ({ ...v, branch_name: e.target.value }))}
                    />
                    <input
                      className="rounded-md border bg-background p-2"
                      placeholder="Account holder name"
                      value={
                        bankForm.account_holder_name ||
                        employeeBankDetails.data?.details?.account_holder_name ||
                        ""
                      }
                      onChange={(e) =>
                        setBankForm((v) => ({ ...v, account_holder_name: e.target.value }))
                      }
                    />
                    <input
                      type="password"
                      autoComplete="off"
                      className="rounded-md border bg-background p-2"
                      placeholder="Account number"
                      value={
                        bankForm.account_number ||
                        employeeBankDetails.data?.details?.account_number ||
                        ""
                      }
                      onChange={(e) =>
                        setBankForm((v) => ({ ...v, account_number: e.target.value }))
                      }
                    />
                    <input
                      type="email"
                      className="rounded-md border bg-background p-2"
                      placeholder="Bank contact email"
                      value={
                        bankForm.bank_email || employeeBankDetails.data?.details?.bank_email || ""
                      }
                      onChange={(e) => setBankForm((v) => ({ ...v, bank_email: e.target.value }))}
                    />
                    <input
                      type="email"
                      className="rounded-md border bg-background p-2"
                      placeholder="Payslip email"
                      value={
                        bankForm.payslip_email ||
                        employeeBankDetails.data?.details?.payslip_email ||
                        profile.data.employee.email ||
                        ""
                      }
                      onChange={(e) =>
                        setBankForm((v) => ({ ...v, payslip_email: e.target.value }))
                      }
                    />
                  </div>
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={
                        bankForm.payslip_email_enabled ??
                        !!employeeBankDetails.data?.details?.payslip_email_enabled
                      }
                      onChange={(e) =>
                        setBankForm((v) => ({ ...v, payslip_email_enabled: e.target.checked }))
                      }
                    />
                    Email my payslip after payment is confirmed and reconciled.
                  </label>
                  <p className="text-xs text-muted-foreground">
                    Bank verification:{" "}
                    {employeeBankDetails.data?.verification_status || "not submitted"}
                  </p>
                  <Button
                    disabled={saveEmployeeBankDetails.isPending}
                    onClick={() => saveEmployeeBankDetails.mutate()}
                  >
                    Save payroll details and email preference
                  </Button>
                </div>
                <h3 className="border-t pt-3 font-semibold">Submit an HR request</h3>
                <input
                  className="w-full rounded-md border bg-background p-2"
                  placeholder="Request title"
                  value={requestTitle}
                  onChange={(e) => setRequestTitle(e.target.value)}
                />
                <textarea
                  className="w-full rounded-md border bg-background p-2"
                  rows={3}
                  placeholder="Request details"
                  value={requestDetails}
                  onChange={(e) => setRequestDetails(e.target.value)}
                />
                <Button
                  disabled={
                    !requestTitle.trim() || requestDetails.trim().length < 3 || request.isPending
                  }
                  onClick={() => request.mutate()}
                >
                  Submit request
                </Button>
                <h3 className="border-t pt-3 font-semibold">Request leave</h3>
                <select
                  className="w-full rounded-md border bg-background p-2"
                  value={leaveType}
                  onChange={(e) => setLeaveType(e.target.value)}
                >
                  <option value="annual">Annual</option>
                  <option value="sick">Sick</option>
                  <option value="maternity">Maternity</option>
                  <option value="paternity">Paternity</option>
                  <option value="compassionate">Compassionate</option>
                  <option value="unpaid">Unpaid</option>
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="date"
                    className="rounded-md border bg-background p-2"
                    value={leaveStart}
                    onChange={(e) => setLeaveStart(e.target.value)}
                  />
                  <input
                    type="date"
                    className="rounded-md border bg-background p-2"
                    value={leaveEnd}
                    onChange={(e) => setLeaveEnd(e.target.value)}
                  />
                </div>
                <input
                  className="w-full rounded-md border bg-background p-2"
                  placeholder="Leave days"
                  value={leaveDays}
                  onChange={(e) => setLeaveDays(e.target.value)}
                />
                <textarea
                  className="w-full rounded-md border bg-background p-2"
                  placeholder="Reason"
                  value={leaveReason}
                  onChange={(e) => setLeaveReason(e.target.value)}
                />
                <Button
                  disabled={!leaveStart || !leaveEnd || !leaveReason.trim() || leave.isPending}
                  onClick={() => leave.mutate()}
                >
                  Submit leave request
                </Button>
                <h3 className="border-t pt-3 font-semibold">Submit resignation</h3>
                <input
                  type="date"
                  className="w-full rounded-md border bg-background p-2"
                  value={resignationDate}
                  onChange={(e) => setResignationDate(e.target.value)}
                />
                <textarea
                  className="w-full rounded-md border bg-background p-2"
                  rows={2}
                  placeholder="Reason for resignation"
                  value={resignationReason}
                  onChange={(e) => setResignationReason(e.target.value)}
                />
                <Button
                  variant="outline"
                  disabled={
                    !resignationDate ||
                    resignationReason.trim().length < 5 ||
                    resign.isPending ||
                    resignationRows.data?.some((r: any) =>
                      ["pending_approval", "approved"].includes(r.status),
                    )
                  }
                  onClick={() => resign.mutate()}
                >
                  Submit resignation for HR approval
                </Button>
                <p className="text-xs font-semibold">My leave requests</p>
                {leaveRows.data?.map((r: any) => (
                  <p key={r.id}>
                    {r.leave_type} · {r.start_date} · {r.status}
                  </p>
                ))}
                <p className="text-xs font-semibold">My resignation requests</p>
                {resignationRows.data?.map((r: any) => (
                  <p key={r.id}>
                    Final date: {r.payload?.final_working_date || "—"} · {r.status}
                  </p>
                ))}
                <h3 className="border-t pt-3 font-semibold">Recent payslips</h3>
                {slips.data?.map((p: any) => (
                  <div
                    key={p.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2"
                  >
                    <p>
                      {p.created_at.slice(0, 10)} · {p.currency} {p.net_pay}
                    </p>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={downloadSlip.isPending}
                      onClick={() => downloadSlip.mutate(p.id)}
                    >
                      Download PDF
                    </Button>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                {profile.isLoading
                  ? "Loading employee profile…"
                  : employeeOnboarding.data?.employee
                    ? "Your employee profile is awaiting onboarding completion below."
                    : "Link this account email to an active employee profile to enable self-service."}
              </p>
            )}
            {employeeOnboarding.data?.employee && (
              <div className="space-y-4 rounded-lg border p-4">
                <div>
                  <h3 className="font-semibold">Complete employee onboarding</h3>
                  <p className="text-sm text-muted-foreground">
                    Complete your personal details and upload the required identity and statutory
                    documents. HR will review your submissions before activation.
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {employeeOnboarding.data.employee.first_name}{" "}
                    {employeeOnboarding.data.employee.last_name} ·{" "}
                    {employeeOnboarding.data.employee.employee_number} · Pending onboarding
                  </p>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="text-sm">
                    Phone number
                    <input
                      className="mt-1 w-full rounded-md border bg-background p-2"
                      value={
                        onboardingForm.phone ||
                        employeeOnboarding.data.profile?.phone ||
                        employeeOnboarding.data.employee.phone ||
                        ""
                      }
                      onChange={(e) => setOnboardingForm((v) => ({ ...v, phone: e.target.value }))}
                    />
                  </label>
                  <label className="text-sm">
                    Date of birth
                    <input
                      type="date"
                      className="mt-1 w-full rounded-md border bg-background p-2"
                      value={
                        onboardingForm.date_of_birth ||
                        employeeOnboarding.data.profile?.date_of_birth ||
                        ""
                      }
                      onChange={(e) =>
                        setOnboardingForm((v) => ({ ...v, date_of_birth: e.target.value }))
                      }
                    />
                  </label>
                  <label className="text-sm sm:col-span-2">
                    Residential address
                    <textarea
                      rows={2}
                      className="mt-1 w-full rounded-md border bg-background p-2"
                      value={
                        onboardingForm.residential_address ||
                        employeeOnboarding.data.profile?.residential_address ||
                        ""
                      }
                      onChange={(e) =>
                        setOnboardingForm((v) => ({ ...v, residential_address: e.target.value }))
                      }
                    />
                  </label>
                  <label className="text-sm">
                    Emergency contact name
                    <input
                      className="mt-1 w-full rounded-md border bg-background p-2"
                      value={
                        onboardingForm.emergency_contact_name ||
                        employeeOnboarding.data.profile?.emergency_contact_name ||
                        ""
                      }
                      onChange={(e) =>
                        setOnboardingForm((v) => ({ ...v, emergency_contact_name: e.target.value }))
                      }
                    />
                  </label>
                  <label className="text-sm">
                    Emergency contact phone
                    <input
                      className="mt-1 w-full rounded-md border bg-background p-2"
                      value={
                        onboardingForm.emergency_contact_phone ||
                        employeeOnboarding.data.profile?.emergency_contact_phone ||
                        ""
                      }
                      onChange={(e) =>
                        setOnboardingForm((v) => ({
                          ...v,
                          emergency_contact_phone: e.target.value,
                        }))
                      }
                    />
                  </label>
                </div>
                <Button
                  disabled={saveEmployeeOnboarding.isPending}
                  onClick={() => saveEmployeeOnboarding.mutate()}
                >
                  Save personal details
                </Button>
                <div className="space-y-3 border-t pt-3">
                  <h4 className="font-semibold">Bank details and payslip email</h4>
                  <p className="text-xs text-muted-foreground">
                    Bank details are encrypted. The bank contact email is separate from your payslip
                    email. Payslip email can only be sent to your signed-in OneCore account email,
                    and only after payroll payment is confirmed.
                  </p>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="text-sm">
                      Bank name
                      <input
                        className="mt-1 w-full rounded-md border bg-background p-2"
                        value={
                          bankForm.bank_name || employeeBankDetails.data?.details?.bank_name || ""
                        }
                        onChange={(e) => setBankForm((v) => ({ ...v, bank_name: e.target.value }))}
                      />
                    </label>
                    <label className="text-sm">
                      Bank branch
                      <input
                        className="mt-1 w-full rounded-md border bg-background p-2"
                        value={
                          bankForm.branch_name ||
                          employeeBankDetails.data?.details?.branch_name ||
                          ""
                        }
                        onChange={(e) =>
                          setBankForm((v) => ({ ...v, branch_name: e.target.value }))
                        }
                      />
                    </label>
                    <label className="text-sm">
                      Account holder name
                      <input
                        className="mt-1 w-full rounded-md border bg-background p-2"
                        value={
                          bankForm.account_holder_name ||
                          employeeBankDetails.data?.details?.account_holder_name ||
                          ""
                        }
                        onChange={(e) =>
                          setBankForm((v) => ({ ...v, account_holder_name: e.target.value }))
                        }
                      />
                    </label>
                    <label className="text-sm">
                      Account number
                      <input
                        type="password"
                        autoComplete="off"
                        className="mt-1 w-full rounded-md border bg-background p-2"
                        value={
                          bankForm.account_number ||
                          employeeBankDetails.data?.details?.account_number ||
                          ""
                        }
                        onChange={(e) =>
                          setBankForm((v) => ({ ...v, account_number: e.target.value }))
                        }
                      />
                    </label>
                    <label className="text-sm">
                      Bank contact email
                      <input
                        type="email"
                        className="mt-1 w-full rounded-md border bg-background p-2"
                        value={
                          bankForm.bank_email || employeeBankDetails.data?.details?.bank_email || ""
                        }
                        onChange={(e) => setBankForm((v) => ({ ...v, bank_email: e.target.value }))}
                      />
                    </label>
                    <label className="text-sm">
                      Payslip email
                      <input
                        type="email"
                        className="mt-1 w-full rounded-md border bg-background p-2"
                        value={
                          bankForm.payslip_email ||
                          employeeBankDetails.data?.details?.payslip_email ||
                          employeeOnboarding.data?.employee?.email ||
                          ""
                        }
                        onChange={(e) =>
                          setBankForm((v) => ({ ...v, payslip_email: e.target.value }))
                        }
                      />
                    </label>
                  </div>
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={
                        bankForm.payslip_email_enabled ??
                        !!employeeBankDetails.data?.details?.payslip_email_enabled
                      }
                      onChange={(e) =>
                        setBankForm((v) => ({ ...v, payslip_email_enabled: e.target.checked }))
                      }
                    />
                    Email my payslip PDF after my payroll payment has been confirmed and reconciled.
                  </label>
                  <p className="text-xs text-muted-foreground">
                    Verification status:{" "}
                    {employeeBankDetails.data?.verification_status || "not submitted"}
                  </p>
                  <Button
                    disabled={saveEmployeeBankDetails.isPending}
                    onClick={() => saveEmployeeBankDetails.mutate()}
                  >
                    Save bank details and email preference
                  </Button>
                </div>
                <div className="space-y-3 border-t pt-3">
                  <h4 className="font-semibold">Required identity and statutory documents</h4>
                  {(
                    [
                      { id: "national_id", label: "National ID" },
                      { id: "kra_pin_certificate", label: "KRA PIN certificate" },
                      { id: "sha_certificate", label: "SHA certificate" },
                      { id: "nssf_certificate", label: "NSSF certificate" },
                    ] as const
                  ).map((doc) => {
                    const current = employeeOnboarding.data.documents?.find(
                      (item: any) => item.document_type === doc.id,
                    );
                    return (
                      <div
                        key={doc.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3"
                      >
                        <div>
                          <p className="text-sm font-medium">{doc.label}</p>
                          <p className="text-xs text-muted-foreground">
                            {current
                              ? "Status: " + current.status.replaceAll("_", " ")
                              : "Not uploaded"}
                            {current?.review_note ? " · " + current.review_note : ""}
                          </p>
                        </div>
                        <label className="text-xs">
                          {current?.status === "approved" ? "Approved" : "Upload PDF, PNG or JPEG"}
                          <input
                            className="mt-1 block max-w-[220px] text-xs"
                            type="file"
                            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                            disabled={
                              current?.status === "approved" || uploadOnboardingDocument.isPending
                            }
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file)
                                uploadOnboardingDocument.mutate({ documentType: doc.id, file });
                              e.currentTarget.value = "";
                            }}
                          />
                        </label>
                      </div>
                    );
                  })}
                </div>
                <p className="text-xs text-muted-foreground">
                  Documents are malware-scanned and stored privately. Your onboarding access is
                  limited to your own employee record. Bank confirmation documents are not required.
                </p>
              </div>
            )}
          </Section>
        </div>
        {kind === "onboarding" && (
          <Section
            title="Employee onboarding review queue"
            intro="Review private employee evidence within your authorized organisation and branch scope."
          >
            {onboardingReviewDocs.isLoading ? (
              <p>Loading review queue…</p>
            ) : onboardingReviewDocs.isError ? (
              <p className="text-sm text-destructive">
                {describeApiError(onboardingReviewDocs.error)}
              </p>
            ) : onboardingReviewDocs.data?.length ? (
              <div className="space-y-2">
                {onboardingReviewDocs.data.map((doc: any) => (
                  <article
                    key={doc.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3"
                  >
                    <div>
                      <p className="font-medium">
                        {doc.document_type.replaceAll("_", " ")} · Employee #{doc.employee_id}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Branch {doc.branch_id || "unassigned"} · Uploaded{" "}
                        {new Date(doc.uploaded_at).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          try {
                            const result = await apiRequest<{ url: string }>(
                              "/api/v1/hr/employees/" +
                                doc.employee_id +
                                "/onboarding/documents/" +
                                doc.id +
                                "/private-download",
                            );
                            window.open(result.url, "_blank", "noopener,noreferrer");
                          } catch (e) {
                            toast.error(describeApiError(e));
                          }
                        }}
                      >
                        Review file
                      </Button>
                      <Button
                        size="sm"
                        onClick={() =>
                          reviewOnboardingDocument.mutate({
                            employeeId: doc.employee_id,
                            documentId: doc.id,
                            decision: "approved",
                          })
                        }
                      >
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={() =>
                          reviewOnboardingDocument.mutate({
                            employeeId: doc.employee_id,
                            documentId: doc.id,
                            decision: "rejected",
                          })
                        }
                      >
                        Request correction
                      </Button>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No documents are waiting for review.</p>
            )}
          </Section>
        )}
        <Section
          title={selected.label}
          intro="Live tenant-scoped records and controlled lifecycle transitions."
        >
          {kind === "statutory-filings" && (
            <div className="mb-4 flex flex-wrap items-end gap-3 rounded-lg border p-3">
              <label className="text-sm">
                Approved payroll run ID
                <input
                  className="mt-1 block rounded-md border bg-background p-2"
                  value={payrollRunId}
                  onChange={(e) => setPayrollRunId(e.target.value)}
                />
              </label>
              <label className="text-sm">
                Authority
                <select
                  className="mt-1 block rounded-md border bg-background p-2"
                  value={authority}
                  onChange={(e) => setAuthority(e.target.value)}
                >
                  <option>KRA</option>
                  <option>NSSF</option>
                  <option>SHA</option>
                </select>
              </label>
              <Button
                disabled={!payrollRunId || packageReturn.isPending}
                onClick={() => packageReturn.mutate()}
              >
                Generate return from payroll
              </Button>
            </div>
          )}
          {kind === "candidates" && (
            <div className="grid gap-2 rounded-lg border bg-muted/20 p-3 sm:grid-cols-[1fr_220px]">
              <label className="text-sm">
                Search applicants
                <input
                  className="mt-1 w-full rounded-md border bg-background p-2"
                  value={candidateSearch}
                  onChange={(e) => setCandidateSearch(e.target.value)}
                  placeholder="Search candidate name, email or position"
                />
              </label>
              <label className="text-sm">
                Lifecycle status
                <select
                  className="mt-1 w-full rounded-md border bg-background p-2"
                  value={candidateStatus}
                  onChange={(e) => setCandidateStatus(e.target.value)}
                >
                  <option value="">All statuses</option>
                  {candidateStatusOptions.map((value) => (
                    <option key={value} value={value}>
                      {value.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          {records.isLoading ? (
            <p>Loading…</p>
          ) : records.isError ? (
            <p>{describeApiError(records.error)}</p>
          ) : records.data?.length ? (
            <div className="space-y-3">
              {records.data.map((r: any) => (
                <article key={r.id} className="rounded-lg border p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="font-semibold">{r.title}</h3>
                      <p className="text-xs text-muted-foreground">
                        #{r.id} · {r.status} · Employee {r.employee_id || "unassigned"}
                      </p>
                    </div>
                    <select
                      className="rounded-md border bg-background p-2 text-sm"
                      defaultValue=""
                      onChange={(e) => {
                        if (e.target.value) transition.mutate({ id: r.id, status: e.target.value });
                        e.target.value = "";
                      }}
                    >
                      <option value="">Change status…</option>
                      {(HR_WORKFLOW_STATUSES[kind] || [])
                        .filter(
                          (s) =>
                            kind !== "candidates" ||
                            ![
                              "offered",
                              "offer_accepted",
                              "offer_declined",
                              "offer_withdrawn",
                            ].includes(s),
                        )
                        .map((s) => (
                          <option key={s} value={s}>
                            {s.replaceAll("_", " ")}
                          </option>
                        ))}
                    </select>
                  </div>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {Object.entries(r.payload || {}).map(([k, v]) => (
                      <p key={k} className="break-words text-sm">
                        <span className="text-muted-foreground">{k}: </span>
                        {String(v)}
                      </p>
                    ))}
                  </div>
                  {kind === "onboarding" && (
                    <div className="mt-4 space-y-3 rounded-lg border p-3">
                      <h4 className="font-semibold">Onboarding checklist</h4>
                      {(Array.isArray(r.payload?.checklist) ? r.payload.checklist : []).map(
                        (item: any) => (
                          <div
                            key={item.id}
                            className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-muted/30 p-3 text-sm"
                          >
                            <div>
                              <p
                                className={
                                  item.completed
                                    ? "line-through text-muted-foreground"
                                    : "font-medium"
                                }
                              >
                                {item.title}
                              </p>
                              <p className="text-xs text-muted-foreground">
                                {item.due_date ? "Due " + item.due_date : "No due date"}
                                {item.assigned_user_id
                                  ? " · Assigned to " +
                                    (assignees.data?.find(
                                      (person) => person.user_id === item.assigned_user_id,
                                    )?.name || "Member #" + item.assigned_user_id)
                                  : " · Unassigned"}
                              </p>
                              {item.notes && <p className="mt-1">{item.notes}</p>}
                            </div>
                            <Button
                              size="sm"
                              variant={item.completed ? "outline" : "default"}
                              disabled={
                                updateChecklistItem.isPending ||
                                r.status === "completed" ||
                                r.status === "cancelled"
                              }
                              onClick={() =>
                                updateChecklistItem.mutate({
                                  recordId: r.id,
                                  itemId: item.id,
                                  completed: !item.completed,
                                })
                              }
                            >
                              {item.completed ? "Reopen task" : "Mark complete"}
                            </Button>
                          </div>
                        ),
                      )}
                      {r.status !== "completed" && r.status !== "cancelled" && (
                        <div className="grid gap-2 sm:grid-cols-2">
                          <label className="text-xs sm:col-span-2">
                            Checklist task
                            <input
                              className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                              value={checklistDraft.title}
                              onChange={(e) =>
                                setChecklistDraft((v) => ({ ...v, title: e.target.value }))
                              }
                              placeholder="Verify identity and employment documents"
                            />
                          </label>
                          <label className="text-xs">
                            Assign to
                            <select
                              disabled={assignees.isLoading || assignees.isError}
                              className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                              value={checklistDraft.assigned_user_id}
                              onChange={(e) =>
                                setChecklistDraft((v) => ({
                                  ...v,
                                  assigned_user_id: e.target.value,
                                }))
                              }
                            >
                              <option value="">Unassigned</option>
                              {assignees.data?.map((person) => (
                                <option key={person.user_id} value={person.user_id}>
                                  {person.name} · {person.role.replaceAll("_", " ")}
                                </option>
                              ))}
                            </select>
                          </label>
                          {assignees.isLoading && (
                            <p className="text-xs text-muted-foreground">Loading active members…</p>
                          )}
                          {assignees.isError && (
                            <p role="alert" className="text-xs text-destructive">
                              {describeApiError(assignees.error)}
                            </p>
                          )}
                          <label className="text-xs">
                            Due date
                            <input
                              type="date"
                              className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                              value={checklistDraft.due_date}
                              onChange={(e) =>
                                setChecklistDraft((v) => ({ ...v, due_date: e.target.value }))
                              }
                            />
                          </label>
                          <Button
                            className="sm:col-span-2"
                            disabled={
                              checklistDraft.title.trim().length < 3 || addChecklistItem.isPending
                            }
                            onClick={() => addChecklistItem.mutate(r.id)}
                          >
                            Add onboarding task
                          </Button>
                        </div>
                      )}
                    </div>
                  )}
                  {kind === "contracts" &&
                    r.status === "pending_signature" &&
                    !r.payload?.signed_contract_url && (
                      <div className="mt-4 grid gap-2 rounded-lg border p-3 sm:grid-cols-2">
                        <h4 className="font-semibold sm:col-span-2">
                          Record externally signed contract evidence
                        </h4>
                        <label className="text-xs sm:col-span-2">
                          Secure signed contract URL
                          <input
                            type="url"
                            className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                            placeholder="https://..."
                            value={contractSignature.signed_contract_url}
                            onChange={(e) =>
                              setContractSignature((v) => ({
                                ...v,
                                signed_contract_url: e.target.value,
                              }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Signature date and time
                          <input
                            type="datetime-local"
                            className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                            value={contractSignature.signed_at}
                            onChange={(e) =>
                              setContractSignature((v) => ({ ...v, signed_at: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Signer full name
                          <input
                            className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                            value={contractSignature.signed_by}
                            onChange={(e) =>
                              setContractSignature((v) => ({ ...v, signed_by: e.target.value }))
                            }
                          />
                        </label>
                        <Button
                          className="sm:col-span-2"
                          disabled={
                            recordContractSignature.isPending ||
                            !contractSignature.signed_contract_url.trim() ||
                            !contractSignature.signed_at ||
                            contractSignature.signed_by.trim().length < 2
                          }
                          onClick={() => recordContractSignature.mutate(r.id)}
                        >
                          Record signature evidence
                        </Button>
                        <p className="text-xs text-muted-foreground sm:col-span-2">
                          This records externally signed evidence and the authenticated OneCore user
                          who captured it. Contract activation remains a separate approval decision.
                        </p>
                      </div>
                    )}
                  {kind === "candidates" &&
                    Array.isArray(r.payload?.interviews) &&
                    r.payload.interviews.length > 0 && (
                      <div className="mt-4 space-y-3 rounded-lg border p-3">
                        <h4 className="font-semibold">Interview history</h4>
                        {r.payload.interviews.map((interview: any) => (
                          <div key={interview.id} className="rounded-md bg-muted/30 p-3 text-sm">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <strong>
                                {interview.interview_type?.replaceAll("_", " ")} ·{" "}
                                {interview.status}
                              </strong>
                              <span>{new Date(interview.scheduled_at).toLocaleString()}</span>
                            </div>
                            {interview.location && (
                              <p className="mt-1">Location: {interview.location}</p>
                            )}
                            {interview.meeting_url && (
                              <p className="mt-1">
                                <a
                                  className="text-primary underline"
                                  href={interview.meeting_url}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  Open meeting link
                                </a>
                              </p>
                            )}
                            <p className="mt-1">
                              Interview panel:{" "}
                              {(interview.interviewer_user_ids || [])
                                .map((id: number) => {
                                  const person = interviewers.data?.find(
                                    (item) => item.user_id === id,
                                  );
                                  return person
                                    ? person.name + " (" + person.role.replaceAll("_", " ") + ")"
                                    : "Member #" + id;
                                })
                                .join(", ")}
                            </p>
                            {interview.outcome && (
                              <p className="mt-1">
                                Outcome: {interview.outcome} · {interview.feedback}
                              </p>
                            )}
                            {interview.status === "scheduled" && (
                              <div className="mt-3 grid gap-2 sm:grid-cols-[180px_1fr_auto]">
                                <select
                                  className="rounded-md border bg-background p-2"
                                  value={
                                    (interviewOutcome[interview.id] || { outcome: "passed" })
                                      .outcome
                                  }
                                  onChange={(e) =>
                                    setInterviewOutcome((v) => ({
                                      ...v,
                                      [interview.id]: {
                                        ...(v[interview.id] || { feedback: "" }),
                                        outcome: e.target.value,
                                      },
                                    }))
                                  }
                                >
                                  <option value="passed">Passed</option>
                                  <option value="failed">Failed</option>
                                  <option value="follow_up">Follow-up</option>
                                </select>
                                <input
                                  className="rounded-md border bg-background p-2"
                                  placeholder="Interview feedback (required)"
                                  value={
                                    (interviewOutcome[interview.id] || { feedback: "" }).feedback
                                  }
                                  onChange={(e) =>
                                    setInterviewOutcome((v) => ({
                                      ...v,
                                      [interview.id]: {
                                        ...(v[interview.id] || { outcome: "passed" }),
                                        feedback: e.target.value,
                                      },
                                    }))
                                  }
                                />
                                <Button
                                  disabled={
                                    (interviewOutcome[interview.id]?.feedback || "").trim().length <
                                      3 || recordInterviewOutcome.isPending
                                  }
                                  onClick={() =>
                                    recordInterviewOutcome.mutate({
                                      id: r.id,
                                      interviewId: interview.id,
                                    })
                                  }
                                >
                                  Save outcome
                                </Button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  {kind === "candidates" && ["shortlisted", "interview"].includes(r.status) && (
                    <div className="mt-4 rounded-lg border p-3">
                      <h4 className="font-semibold">Prepare and issue employment offer</h4>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {(
                          ["position", "department", "salary", "currency", "valid_until"] as const
                        ).map((k) => (
                          <label key={k} className="text-xs capitalize">
                            {k.replaceAll("_", " ")}
                            <input
                              type={k === "valid_until" ? "date" : "text"}
                              className="mt-1 w-full rounded-md border bg-background p-2"
                              value={offerForm[k]}
                              onChange={(e) => setOfferForm((v) => ({ ...v, [k]: e.target.value }))}
                            />
                          </label>
                        ))}
                        <label className="text-xs">
                          Employment type
                          <select
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={offerForm.employment_type}
                            onChange={(e) =>
                              setOfferForm((v) => ({ ...v, employment_type: e.target.value }))
                            }
                          >
                            <option value="permanent">Permanent</option>
                            <option value="fixed_term">Fixed term</option>
                            <option value="probationary">Probationary</option>
                            <option value="temporary">Temporary</option>
                            <option value="casual">Casual</option>
                          </select>
                        </label>
                        <label className="text-xs sm:col-span-2">
                          Benefits summary
                          <textarea
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={offerForm.benefits}
                            onChange={(e) =>
                              setOfferForm((v) => ({ ...v, benefits: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Contract PDF file ID
                          <input
                            type="number"
                            min="1"
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={offerForm.contract_file_id}
                            onChange={(e) =>
                              setOfferForm((v) => ({ ...v, contract_file_id: e.target.value }))
                            }
                          />
                          <span className="text-muted-foreground">
                            Upload a confidential/restricted, malware-cleared PDF through Documents
                            first.
                          </span>
                        </label>
                        <label className="text-xs">
                          Terms version
                          <input
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={offerForm.terms_version}
                            onChange={(e) =>
                              setOfferForm((v) => ({ ...v, terms_version: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs sm:col-span-2">
                          Exact employment terms
                          <textarea
                            rows={4}
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={offerForm.terms_text}
                            onChange={(e) =>
                              setOfferForm((v) => ({ ...v, terms_text: e.target.value }))
                            }
                          />
                        </label>
                      </div>
                      <Button
                        className="mt-3"
                        disabled={
                          !offerForm.position.trim() ||
                          !offerForm.department.trim() ||
                          !offerForm.salary ||
                          !offerForm.valid_until ||
                          !offerForm.contract_file_id ||
                          !offerForm.terms_version.trim() ||
                          offerForm.terms_text.trim().length < 50 ||
                          issueOffer.isPending
                        }
                        onClick={() => issueOffer.mutate(r.id)}
                      >
                        Issue offer with versioned contract
                      </Button>
                    </div>
                  )}
                  {kind === "candidates" && ["shortlisted", "interview"].includes(r.status) && (
                    <div className="mt-4 rounded-lg border p-3">
                      <h4 className="font-semibold">Schedule interview</h4>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        <label className="text-xs">
                          Interview stage
                          <select
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={interviewForm.stage}
                            onChange={(e) =>
                              setInterviewForm((v) => ({ ...v, stage: e.target.value }))
                            }
                          >
                            <option value="first_round">First round</option>
                            <option value="technical">Technical</option>
                            <option value="panel">Panel</option>
                            <option value="final">Final</option>
                          </select>
                        </label>
                        <label className="text-xs">
                          Time zone
                          <input
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={interviewForm.timezone_name}
                            onChange={(e) =>
                              setInterviewForm((v) => ({ ...v, timezone_name: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Starts at
                          <input
                            type="datetime-local"
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={interviewForm.starts_at}
                            onChange={(e) =>
                              setInterviewForm((v) => ({ ...v, starts_at: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Ends at
                          <input
                            type="datetime-local"
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={interviewForm.ends_at}
                            onChange={(e) =>
                              setInterviewForm((v) => ({ ...v, ends_at: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Location
                          <input
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={interviewForm.location}
                            onChange={(e) =>
                              setInterviewForm((v) => ({ ...v, location: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs">
                          Online meeting URL
                          <input
                            type="url"
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            value={interviewForm.meeting_url}
                            onChange={(e) =>
                              setInterviewForm((v) => ({ ...v, meeting_url: e.target.value }))
                            }
                          />
                        </label>
                        <label className="text-xs sm:col-span-2">
                          Interviewer user IDs (comma-separated)
                          <input
                            className="mt-1 w-full rounded-md border bg-background p-2"
                            placeholder="e.g. 12, 18"
                            value={interviewForm.interviewer_user_ids}
                            onChange={(e) =>
                              setInterviewForm((v) => ({
                                ...v,
                                interviewer_user_ids: e.target.value,
                              }))
                            }
                          />
                        </label>
                        <p className="text-xs text-muted-foreground sm:col-span-2">
                          Eligible interviewers:{" "}
                          {interviewers.data
                            ?.map(
                              (person) =>
                                person.name +
                                " (#" +
                                person.user_id +
                                ") · " +
                                person.role.replaceAll("_", " "),
                            )
                            .join(", ") || "Loading eligible interviewers…"}
                        </p>
                      </div>
                      <Button
                        className="mt-3"
                        disabled={
                          !interviewForm.starts_at ||
                          !interviewForm.ends_at ||
                          (rescheduleInterviewId === null &&
                            !interviewForm.interviewer_user_ids.trim()) ||
                          scheduleInterview.isPending ||
                          rescheduleInterview.isPending
                        }
                        onClick={() => {
                          setInterviewCandidateId(r.id);
                          if (rescheduleInterviewId !== null)
                            rescheduleInterview.mutate(rescheduleInterviewId);
                          else scheduleInterview.mutate(r.id);
                        }}
                      >
                        {rescheduleInterviewId !== null ? "Save reschedule" : "Schedule interview"}
                      </Button>
                      <Button
                        className="ml-2 mt-3"
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          setInterviewCandidateId(interviewCandidateId === r.id ? null : r.id)
                        }
                      >
                        View interview schedule
                      </Button>
                      {interviewCandidateId === r.id && (
                        <div className="mt-3 space-y-2">
                          {candidateInterviews.isLoading ? (
                            <p className="text-xs">Loading interviews…</p>
                          ) : candidateInterviews.data?.length ? (
                            candidateInterviews.data.map((iv: any) => (
                              <div key={iv.id} className="rounded border p-2 text-xs">
                                <p>
                                  {iv.stage.replaceAll("_", " ")} ·{" "}
                                  {new Date(iv.starts_at).toLocaleString()} · {iv.status} · Panel:{" "}
                                  {iv.panel.map((p: any) => p.user_id).join(", ")}
                                </p>
                                <div className="mt-2 flex flex-wrap gap-2">
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => {
                                      setRescheduleInterviewId(iv.id);
                                      setInterviewForm((v) => ({
                                        ...v,
                                        starts_at: (() => {
                                          const d = new Date(iv.starts_at);
                                          return new Date(
                                            d.getTime() - d.getTimezoneOffset() * 60000,
                                          )
                                            .toISOString()
                                            .slice(0, 16);
                                        })(),
                                        ends_at: (() => {
                                          const d = new Date(iv.ends_at);
                                          return new Date(
                                            d.getTime() - d.getTimezoneOffset() * 60000,
                                          )
                                            .toISOString()
                                            .slice(0, 16);
                                        })(),
                                        timezone_name: iv.timezone,
                                        location: iv.location || "",
                                        meeting_url: iv.meeting_url || "",
                                      }));
                                    }}
                                  >
                                    Reschedule
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="destructive"
                                    disabled={
                                      iv.status !== "scheduled" && iv.status !== "confirmed"
                                    }
                                    onClick={() => cancelInterview.mutate(iv.id)}
                                  >
                                    Cancel
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() =>
                                      setSelectedInterviewId(
                                        selectedInterviewId === iv.id ? null : iv.id,
                                      )
                                    }
                                  >
                                    Panel evaluations
                                  </Button>
                                </div>
                                <div className="mt-2 flex flex-wrap gap-3">
                                  {iv.panel.map((p: any) => (
                                    <div
                                      key={p.user_id}
                                      className="flex items-center gap-2 text-xs"
                                    >
                                      <label>
                                        Interviewer {p.user_id}
                                        <select
                                          className="ml-1 rounded border bg-background p-1"
                                          value={p.attendance_status}
                                          onChange={(e) =>
                                            attendance.mutate({
                                              id: iv.id,
                                              userId: p.user_id,
                                              status: e.target.value,
                                            })
                                          }
                                        >
                                          <option value="unknown">Not recorded</option>
                                          <option value="attended">Attended</option>
                                          <option value="no_show">No show</option>
                                          <option value="excused">Excused</option>
                                        </select>
                                      </label>
                                      {p.conflict_of_interest ? (
                                        <span className="text-destructive">
                                          Recused: {p.conflict_reason || "Conflict declared"}
                                        </span>
                                      ) : (
                                        <Button
                                          size="sm"
                                          variant="ghost"
                                          onClick={() => {
                                            const reason = window.prompt(
                                              "Reason for conflict of interest",
                                            );
                                            if (reason?.trim())
                                              declareConflict.mutate({
                                                id: iv.id,
                                                userId: p.user_id,
                                                reason: reason.trim(),
                                              });
                                          }}
                                        >
                                          Record conflict
                                        </Button>
                                      )}
                                    </div>
                                  ))}
                                </div>
                                {selectedInterviewId === iv.id && (
                                  <div className="mt-2 space-y-2">
                                    <div className="space-y-1">
                                      {interviewEvaluations.data?.map((ev: any) => (
                                        <div key={ev.id} className="rounded bg-muted p-2">
                                          <p className="font-semibold">
                                            Interviewer {ev.evaluator_user_id} · {ev.overall_score}
                                            /5 · {ev.recommendation}
                                          </p>
                                          <p>{ev.feedback}</p>
                                          <p className="text-muted-foreground">
                                            {ev.scores
                                              .map(
                                                (sc: any) =>
                                                  sc.criterion_label + ": " + sc.score + "/5",
                                              )
                                              .join(" · ")}
                                          </p>
                                        </div>
                                      ))}
                                    </div>
                                    <h5 className="font-semibold">
                                      Submit your independent evaluation
                                    </h5>
                                    <label className="block">
                                      Recommendation
                                      <select
                                        className="mt-1 w-full rounded border bg-background p-2"
                                        value={evaluationForm.recommendation}
                                        onChange={(e) =>
                                          setEvaluationForm((v) => ({
                                            ...v,
                                            recommendation: e.target.value,
                                          }))
                                        }
                                      >
                                        <option value="strong_yes">Strong yes</option>
                                        <option value="yes">Yes</option>
                                        <option value="hold">Hold</option>
                                        <option value="no">No</option>
                                        <option value="strong_no">Strong no</option>
                                      </select>
                                    </label>
                                    <div className="grid grid-cols-2 gap-2">
                                      {(
                                        [
                                          "technical",
                                          "qualifications",
                                          "communication",
                                          "problem_solving",
                                        ] as const
                                      ).map((k) => (
                                        <label key={k} className="capitalize">
                                          {k.replaceAll("_", " ")} (0–5)
                                          <input
                                            type="number"
                                            min="0"
                                            max="5"
                                            step="0.25"
                                            className="mt-1 w-full rounded border bg-background p-2"
                                            value={evaluationForm[k]}
                                            onChange={(e) =>
                                              setEvaluationForm((v) => ({
                                                ...v,
                                                [k]: e.target.value,
                                              }))
                                            }
                                          />
                                        </label>
                                      ))}
                                    </div>
                                    <textarea
                                      rows={2}
                                      className="w-full rounded border bg-background p-2"
                                      placeholder="Feedback"
                                      value={evaluationForm.feedback}
                                      onChange={(e) =>
                                        setEvaluationForm((v) => ({
                                          ...v,
                                          feedback: e.target.value,
                                        }))
                                      }
                                    />
                                    <textarea
                                      rows={2}
                                      className="w-full rounded border bg-background p-2"
                                      placeholder="Strengths"
                                      value={evaluationForm.strengths}
                                      onChange={(e) =>
                                        setEvaluationForm((v) => ({
                                          ...v,
                                          strengths: e.target.value,
                                        }))
                                      }
                                    />
                                    <textarea
                                      rows={2}
                                      className="w-full rounded border bg-background p-2"
                                      placeholder="Development areas / weaknesses"
                                      value={evaluationForm.weaknesses}
                                      onChange={(e) =>
                                        setEvaluationForm((v) => ({
                                          ...v,
                                          weaknesses: e.target.value,
                                        }))
                                      }
                                    />
                                    <Button
                                      size="sm"
                                      disabled={
                                        evaluationForm.feedback.trim().length < 3 ||
                                        submitEvaluation.isPending
                                      }
                                      onClick={() => submitEvaluation.mutate(iv.id)}
                                    >
                                      Submit evaluation
                                    </Button>
                                  </div>
                                )}
                              </div>
                            ))
                          ) : (
                            <p className="text-xs text-muted-foreground">
                              No interviews scheduled.
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                  {kind === "candidates" && r.status === "offer_accepted" && (
                    <div className="mt-4 rounded-lg border p-3">
                      <h4 className="mb-2 font-semibold">
                        Hire applicant and create employee profile
                      </h4>
                      <div className="grid gap-2 sm:grid-cols-2">
                        {(
                          [
                            "employee_number",
                            "first_name",
                            "last_name",
                            "email",
                            "phone",
                            "hire_date",
                            "branch_id",
                          ] as const
                        ).map((k) => (
                          <label key={k} className="text-xs capitalize">
                            {k.replaceAll("_", " ")}
                            <input
                              type={k === "hire_date" ? "date" : "text"}
                              className="mt-1 w-full rounded-md border bg-background p-2 text-sm"
                              value={hireForm[k]}
                              onChange={(e) => setHireForm((v) => ({ ...v, [k]: e.target.value }))}
                            />
                          </label>
                        ))}
                      </div>
                      <Button
                        className="mt-3"
                        disabled={
                          !hireForm.employee_number ||
                          !hireForm.first_name ||
                          !hireForm.last_name ||
                          !hireForm.email ||
                          !hireForm.hire_date ||
                          hire.isPending
                        }
                        onClick={() => hire.mutate(r.id)}
                      >
                        Hire and start onboarding
                      </Button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No records yet.</p>
          )}
        </Section>
        <Section
          title="Onboarding task verification"
          intro="Complete all required checks. A different authorized HR administrator must independently activate the employee after the checklist is complete."
        >
          <div className="space-y-3">
            <label className="block text-sm">
              Employee ID
              <input
                className="mt-1 w-full rounded-md border bg-background p-2"
                value={onboardingEmployeeId}
                onChange={(e) => setOnboardingEmployeeId(e.target.value)}
                placeholder="Employee ID returned after hiring"
              />
            </label>
            <label className="block text-sm">
              Completion note
              <input
                className="mt-1 w-full rounded-md border bg-background p-2"
                value={onboardingNote}
                onChange={(e) => setOnboardingNote(e.target.value)}
                placeholder="Describe the verification completed"
              />
            </label>
            <label className="block text-sm">
              Evidence reference (optional)
              <input
                className="mt-1 w-full rounded-md border bg-background p-2"
                value={onboardingEvidence}
                onChange={(e) => setOnboardingEvidence(e.target.value)}
                placeholder="Document or provider reference"
              />
            </label>
            {onboardingTasks.isLoading ? (
              <p>Loading onboarding tasks…</p>
            ) : onboardingTasks.isError ? (
              <p className="text-sm text-destructive">{describeApiError(onboardingTasks.error)}</p>
            ) : onboardingTasks.data?.length ? (
              <div className="space-y-2">
                {onboardingTasks.data.map((task: any) => (
                  <div
                    key={task.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3"
                  >
                    <div>
                      <p className="font-medium">{task.title}</p>
                      <p className="text-xs text-muted-foreground">
                        {task.task_code} · {task.required ? "Required" : "Optional"} · {task.status}
                      </p>
                    </div>
                    {task.status !== "completed" && (
                      <Button
                        size="sm"
                        disabled={
                          onboardingNote.trim().length < 3 || completeOnboardingTask.isPending
                        }
                        onClick={() => completeOnboardingTask.mutate(task.id)}
                      >
                        Mark complete
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                {/^\d+$/.test(onboardingEmployeeId)
                  ? "No onboarding tasks found for this employee."
                  : "Enter an employee ID to load the checklist."}
              </p>
            )}
            {employeeReadiness.data && (
              <div className="rounded-md border p-3 text-sm">
                <p className="font-semibold">
                  Payroll readiness:{" "}
                  {employeeReadiness.data.ready_for_activation_and_payroll ? "Ready" : "Blocked"}
                </p>
                <pre className="mt-2 whitespace-pre-wrap text-xs text-muted-foreground">
                  {JSON.stringify(employeeReadiness.data.checks, null, 2)}
                </pre>
              </div>
            )}
            {employeeBankForReview.data && (
              <div className="space-y-2 rounded-md border p-3 text-sm">
                <p className="font-semibold">Restricted bank verification</p>
                <p>
                  {employeeBankForReview.data.bank_name} · {employeeBankForReview.data.branch_name}
                </p>
                <p>Account holder: {employeeBankForReview.data.account_holder_name}</p>
                <p>Account number: {employeeBankForReview.data.account_number}</p>
                <p>Bank contact: {employeeBankForReview.data.bank_email}</p>
                <p>Current status: {employeeBankForReview.data.verification_status}</p>
                <label className="block">
                  Verification evidence
                  <input
                    className="mt-1 w-full rounded-md border bg-background p-2"
                    value={bankVerification.evidence_reference}
                    onChange={(e) =>
                      setBankVerification((v) => ({ ...v, evidence_reference: e.target.value }))
                    }
                  />
                </label>
                <label className="block">
                  Review note
                  <input
                    className="mt-1 w-full rounded-md border bg-background p-2"
                    value={bankVerification.note}
                    onChange={(e) => setBankVerification((v) => ({ ...v, note: e.target.value }))}
                  />
                </label>
                <div className="flex gap-2">
                  <Button
                    disabled={
                      bankVerification.evidence_reference.trim().length < 5 ||
                      bankVerification.note.trim().length < 5 ||
                      verifyEmployeeBank.isPending
                    }
                    onClick={() => {
                      verifyEmployeeBank.mutate("verified");
                    }}
                  >
                    Verify bank details
                  </Button>
                  <Button
                    variant="destructive"
                    disabled={
                      bankVerification.evidence_reference.trim().length < 5 ||
                      bankVerification.note.trim().length < 5 ||
                      verifyEmployeeBank.isPending
                    }
                    onClick={() => {
                      verifyEmployeeBank.mutate("rejected");
                    }}
                  >
                    Reject
                  </Button>
                </div>
              </div>
            )}
            <label className="block text-sm">
              Independent activation reason
              <input
                className="mt-1 w-full rounded-md border bg-background p-2"
                value={activationReason}
                onChange={(e) => setActivationReason(e.target.value)}
                placeholder="Reason for confirming onboarding completion"
              />
            </label>
            <Button
              disabled={
                !onboardingEmployeeId ||
                activationReason.trim().length < 3 ||
                !onboardingTasks.data?.length ||
                onboardingTasks.data.some(
                  (task: any) => task.required && task.status !== "completed",
                ) ||
                activateOnboardedEmployee.isPending
              }
              onClick={() => activateOnboardedEmployee.mutate()}
            >
              Activate employee after onboarding
            </Button>
          </div>
        </Section>
      </main>
    </SiteLayout>
  );
}
