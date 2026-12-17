import { useEffect, useMemo, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Clock3,
  GitBranch,
  RefreshCw,
  ShieldCheck,
  Workflow,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
import { apiRequest, describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type WorkflowRow = {
  id: number;
  title?: string;
  name?: string;
  description?: string;
  module_key?: string;
  resource_type?: string;
  resource_id?: string;
  status?: string;
  current_step?: number;
  steps?: Array<{
    name: string;
    assignee_role?: string | null;
    assignee_user_ids?: number[];
    sla_hours: number;
  }>;
  assignee_role?: string | null;
  due_at?: string;
  maker_user_id?: number;
  history?: Array<{
    step_name: string;
    decision: string;
    actor_user_id: number;
    comment?: string;
    at: string;
  }>;
  notification_type?: string;
  message?: string;
  recipient_role?: string | null;
  read_by_user_ids?: number[];
  is_read?: boolean;
  branch_id?: string | null;
};

type WorkflowMember = { user_id: number; email: string; full_name: string; role: string };
type NotificationPreferences = {
  email: boolean;
  sms: boolean;
  whatsapp: boolean;
  sms_available: boolean;
  whatsapp_available: boolean;
};
type NotificationDelivery = {
  id: number;
  branch_id: string | null;
  recipient_user_id: number;
  channel: string;
  status: string;
  attempts: number;
  next_attempt_at: string;
  expires_at: string;
  provider_message_id: string | null;
  provider_status: string | null;
  provider_updated_at: string | null;
  delivered_at: string | null;
  last_error: string;
  created_at: string;
};
type DepartmentRow = {
  id: number;
  name: string;
  code: string;
  description?: string;
  manager_user_ids?: number[];
  branch_id?: string | null;
};
type DepartmentMember = { user_id: number; full_name: string; email: string; role: string };
type DepartmentTask = {
  id: number;
  department_id: number;
  title: string;
  description?: string;
  assignee_user_id: number;
  status: string;
  priority: string;
  due_at?: string | null;
  submissions?: Array<{ submission: string; submitted_at: string; evidence_urls?: string[] }>;
  review_history?: Array<{ decision: string; comment?: string; reviewed_at: string }>;
};
type EmployeeDashboard = {
  employee_user_id: number;
  summary: {
    assigned_tasks: number;
    awaiting_submission: number;
    awaiting_review: number;
    approved_tasks: number;
    overdue_tasks: number;
    completion_rate: number;
    on_time_approved_tasks: number;
    unread_notifications: number;
  };
  recent_tasks: DepartmentTask[];
};

export const Route = createFileRoute("/app/workflows")({
  head: () =>
    pageHead({
      title: "Approval workflows",
      description: "Manage approval tasks and workflow definitions in your OneCore workspace.",
      path: "/app/workflows",
      noindex: true,
    }),
  component: WorkflowWorkspace,
});

function WorkflowWorkspace() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [moduleKey, setModuleKey] = useState("finance");
  const [branchId, setBranchId] = useState("");
  const [definitionId, setDefinitionId] = useState("");
  const [comment, setComment] = useState<Record<number, string>>({});
  const [definitionName, setDefinitionName] = useState("");
  const [definitionRole, setDefinitionRole] = useState("manager");
  const [definitionEscalationRole, setDefinitionEscalationRole] = useState("org_admin");
  const [definitionModules, setDefinitionModules] = useState("finance,accounting,procurement,hr");
  const [slaHours, setSlaHours] = useState("24");
  const [makerChecker, setMakerChecker] = useState(true);
  const [approvalMode, setApprovalMode] = useState<"any" | "all" | "quorum">("any");
  const [approverIds, setApproverIds] = useState<number[]>([]);
  const [requiredApprovals, setRequiredApprovals] = useState("2");
  const [notificationPrefs, setNotificationPrefs] = useState<{
    email: boolean;
    sms: boolean;
    whatsapp: boolean;
  } | null>(null);
  const [departmentName, setDepartmentName] = useState("");
  const [departmentCode, setDepartmentCode] = useState("");
  const [departmentManagerIds, setDepartmentManagerIds] = useState<number[]>([]);
  const [departmentBranchId, setDepartmentBranchId] = useState("");
  const [taskDepartmentId, setTaskDepartmentId] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [taskAssigneeId, setTaskAssigneeId] = useState("");
  const [taskBranchId, setTaskBranchId] = useState("");
  const [taskPriority, setTaskPriority] = useState("normal");
  const [taskDueAt, setTaskDueAt] = useState("");
  const [submissions, setSubmissions] = useState<Record<number, string>>({});
  const [reviews, setReviews] = useState<Record<number, string>>({});

  const workspaceAccess = useQuery({
    queryKey: ["workflow-workspace-access", organizationId],
    queryFn: () =>
      apiRequest<{
        role: string;
        actions?: string[];
        workflow_actions?: string[];
        modules?: string[];
        branches?: Array<{ id: string; code: string; name: string }>;
        branch_scope?: string | string[];
      }>("/workspace/access"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const workflowApprovers = useQuery({
    queryKey: ["workflow-approvers", organizationId, branchId],
    queryFn: () =>
      apiRequest<WorkflowMember[]>(
        `/workflows/approvers${branchId ? `?branch_id=${encodeURIComponent(branchId)}` : ""}`,
      ),
    enabled:
      !!token &&
      !!organizationId &&
      (workspaceAccess.data?.workflow_actions ?? workspaceAccess.data?.actions ?? []).includes(
        "manage",
      ) &&
      (workspaceAccess.data?.branch_scope === "*" || !!branchId),
    retry: false,
  });
  const departmentApprovers = useQuery({
    queryKey: ["workflow-department-approvers", organizationId, departmentBranchId],
    queryFn: () =>
      apiRequest<WorkflowMember[]>(
        `/workflows/approvers${departmentBranchId ? `?branch_id=${encodeURIComponent(departmentBranchId)}` : ""}`,
      ),
    enabled:
      !!token &&
      !!organizationId &&
      (workspaceAccess.data?.actions ?? []).includes("manage") &&
      (workspaceAccess.data?.branch_scope === "*" || !!departmentBranchId),
    retry: false,
  });
  const definitions = useQuery({
    queryKey: ["workflow-definitions", organizationId],
    queryFn: () => apiRequest<WorkflowRow[]>("/workflows/definitions"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const tasks = useQuery({
    queryKey: ["workflow-tasks", organizationId],
    queryFn: () => apiRequest<WorkflowRow[]>("/workflows/tasks?status=pending"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const notifications = useQuery({
    queryKey: ["workflow-notifications", organizationId],
    queryFn: () => apiRequest<WorkflowRow[]>("/workflows/notifications"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const notificationPreferences = useQuery({
    queryKey: ["workflow-notification-preferences", organizationId],
    queryFn: () => apiRequest<NotificationPreferences>("/workflows/notifications/preferences"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const notificationDeliveries = useQuery({
    queryKey: ["workflow-notification-deliveries", organizationId],
    queryFn: () =>
      apiRequest<NotificationDelivery[]>("/workflows/notifications/deliveries?limit=50"),
    enabled:
      !!token && !!organizationId && (workspaceAccess.data?.actions ?? []).includes("manage"),
    retry: false,
  });
  const escalations = useQuery({
    queryKey: ["workflow-escalations", organizationId],
    queryFn: () => apiRequest<WorkflowRow[]>("/workflows/escalations/due"),
    enabled: !!token && !!organizationId,
    retry: false,
  });

  const departments = useQuery({
    queryKey: ["departments", organizationId],
    queryFn: () => apiRequest<DepartmentRow[]>("/workflows/departments"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const departmentTasks = useQuery({
    queryKey: ["department-tasks", organizationId],
    queryFn: () => apiRequest<DepartmentTask[]>("/workflows/department-tasks"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const departmentPerformance = useQuery({
    queryKey: ["department-performance", organizationId],
    queryFn: () =>
      apiRequest<
        Array<{
          department_id: number;
          department: string;
          total_tasks: number;
          approved_tasks: number;
          submitted_tasks: number;
          overdue_tasks: number;
          completion_rate: number;
          employee_performance: Array<{
            employee_user_id: number;
            employee_name: string;
            assigned_tasks: number;
            approved_tasks: number;
            submitted_tasks: number;
            overdue_tasks: number;
            completion_rate: number;
          }>;
        }>
      >("/workflows/department-performance"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const employeeDashboard = useQuery({
    queryKey: ["employee-dashboard", organizationId],
    queryFn: () => apiRequest<EmployeeDashboard>("/workflows/my-dashboard"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const departmentMembers = useQuery({
    queryKey: ["department-members", organizationId, taskDepartmentId],
    queryFn: () =>
      apiRequest<DepartmentMember[]>(`/workflows/departments/${taskDepartmentId}/members`),
    enabled: !!token && !!organizationId && !!taskDepartmentId,
    retry: false,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["workflow-definitions", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["workflow-tasks", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["workflow-escalations", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["workflow-notifications", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["departments", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["department-tasks", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["department-performance", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["department-members", organizationId] });
    void queryClient.invalidateQueries({ queryKey: ["employee-dashboard", organizationId] });
  };
  useEffect(() => {
    if (notificationPreferences.data)
      setNotificationPrefs({
        email: notificationPreferences.data.email,
        sms: notificationPreferences.data.sms,
        whatsapp: notificationPreferences.data.whatsapp,
      });
  }, [notificationPreferences.data]);

  const saveNotificationPreferences = useMutation({
    mutationFn: () =>
      apiRequest("/workflows/notifications/preferences", {
        method: "PUT",
        body: notificationPrefs ?? {},
      }),
    onSuccess: () => {
      toast.success("Notification preferences saved");
      void queryClient.invalidateQueries({
        queryKey: ["workflow-notification-preferences", organizationId],
      });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  const createDefinition = useMutation({
    mutationFn: () =>
      apiRequest<WorkflowRow>("/workflows/definitions", {
        method: "POST",
        body: {
          name: definitionName.trim(),
          maker_checker: makerChecker,
          module_keys: definitionModules
            .split(",")
            .map((value) => value.trim())
            .filter(Boolean),
          branch_id: branchId.trim() || null,
          steps: [
            {
              name: "Approval",
              approval_mode: approvalMode,
              assignee_role: approvalMode === "any" ? definitionRole.trim() : "",
              assignee_user_ids: approvalMode === "any" ? [] : approverIds,
              required_approvals: approvalMode === "quorum" ? Number(requiredApprovals) : undefined,
              escalation_role: definitionEscalationRole.trim(),
              sla_hours: Number(slaHours),
            },
          ],
        },
      }),
    onSuccess: () => {
      toast.success("Approval workflow created");
      setDefinitionName("");
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const startWorkflow = useMutation({
    mutationFn: () =>
      apiRequest<WorkflowRow>("/workflows/instances", {
        method: "POST",
        body: {
          definition_id: Number(definitionId),
          module_key: moduleKey,
          title: title.trim(),
          description: "",
          branch_id: branchId.trim() || null,
        },
      }),
    onSuccess: () => {
      toast.success("Approval request submitted");
      setTitle("");
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const markNotificationRead = useMutation({
    mutationFn: (id: number) =>
      apiRequest<WorkflowRow>(`/workflows/notifications/${id}/read`, { method: "POST", body: {} }),
    onSuccess: () => refresh(),
    onError: (error) => toast.error(describeApiError(error)),
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "approve" | "reject" }) =>
      apiRequest<WorkflowRow>(`/workflows/instances/${id}/decision`, {
        method: "POST",
        body: { decision, comment: comment[id] ?? "" },
      }),
    onSuccess: (_result, variables) => {
      toast.success(variables.decision === "approve" ? "Approval recorded" : "Request rejected");
      setComment((current) => ({ ...current, [variables.id]: "" }));
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  const createDepartment = useMutation({
    mutationFn: () =>
      apiRequest<DepartmentRow>("/workflows/departments", {
        method: "POST",
        body: {
          name: departmentName.trim(),
          code: departmentCode.trim(),
          manager_user_ids: departmentManagerIds,
          branch_id: departmentBranchId.trim() || null,
        },
      }),
    onSuccess: () => {
      toast.success("Department created");
      setDepartmentName("");
      setDepartmentCode("");
      setDepartmentManagerIds([]);
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const createDepartmentTask = useMutation({
    mutationFn: () =>
      apiRequest<DepartmentTask>("/workflows/department-tasks", {
        method: "POST",
        body: {
          department_id: Number(taskDepartmentId),
          title: taskTitle.trim(),
          description: taskDescription.trim(),
          assignee_user_id: Number(taskAssigneeId),
          priority: taskPriority,
          due_at: taskDueAt ? new Date(taskDueAt).toISOString() : null,
          branch_id: taskBranchId.trim() || null,
        },
      }),
    onSuccess: () => {
      toast.success("Task assigned");
      setTaskTitle("");
      setTaskDescription("");
      setTaskAssigneeId("");
      setTaskDueAt("");
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const submitDepartmentTask = useMutation({
    mutationFn: ({ id, submission }: { id: number; submission: string }) =>
      apiRequest<DepartmentTask>(`/workflows/department-tasks/${id}/submission`, {
        method: "POST",
        body: { submission, evidence_urls: [] },
      }),
    onSuccess: (_result, variables) => {
      toast.success("Work submitted for review");
      setSubmissions((current) => ({ ...current, [variables.id]: "" }));
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const reviewDepartmentTask = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "approved" | "rejected" }) =>
      apiRequest<DepartmentTask>(`/workflows/department-tasks/${id}/review`, {
        method: "PATCH",
        body: { decision, comment: reviews[id] ?? "" },
      }),
    onSuccess: (_result, variables) => {
      toast.success(`Task ${variables.decision}`);
      setReviews((current) => ({ ...current, [variables.id]: "" }));
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  const activeDefinitions = useMemo(
    () => (definitions.data ?? []).filter((item) => item.status === "active"),
    [definitions.data],
  );
  const pendingTasks = tasks.data ?? [];
  const unreadNotifications = (notifications.data ?? []).filter((item) => !item.is_read);

  const submitDefinition = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    createDefinition.mutate();
  };
  const submitRequest = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    startWorkflow.mutate();
  };

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Operations and governance"
        title="Approvals and workflows"
        intro="Coordinate requests, review assigned decisions, enforce maker-checker controls and monitor overdue work across your organization."
      />
      <Section>
        <div className="grid gap-5 pb-8 lg:grid-cols-[232px_minmax(0,1fr)] xl:gap-7">
          <WorkspaceSidebar />
          <div>
            {!token ? (
              <EmptyNotice
                title="Sign in required"
                body="Approval tasks are private to your organization."
                action={
                  <Link to="/login" className="font-semibold text-primary underline">
                    Sign in
                  </Link>
                }
              />
            ) : !organizationId ? (
              <EmptyNotice
                title="Select an organization"
                body="Choose an active organization before opening its approval queue."
                action={
                  <Link to="/app" className="font-semibold text-primary underline">
                    Open workspace
                  </Link>
                }
              />
            ) : (
              <div className="min-w-0 space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-sm text-muted-foreground">
                    Organization-scoped approvals · branch access is enforced by the API
                  </div>
                  <Button
                    variant="outline"
                    onClick={refresh}
                    disabled={definitions.isFetching || tasks.isFetching || escalations.isFetching}
                  >
                    <RefreshCw className="mr-2 size-4" />
                    Refresh queue
                  </Button>
                </div>
                {(definitions.isError || tasks.isError) && (
                  <div
                    role="alert"
                    className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive"
                  >
                    {describeApiError(definitions.error ?? tasks.error)}
                  </div>
                )}

                <section className="space-y-4 rounded-2xl border border-border/80 bg-card p-5 shadow-elevated">
                  <div>
                    <h2 className="text-lg font-semibold">My employee dashboard</h2>
                    <p className="text-sm text-muted-foreground">
                      Assigned work, submissions, performance and notifications.
                    </p>
                  </div>
                  {employeeDashboard.isError ? (
                    <p className="text-sm text-muted-foreground">
                      {describeApiError(employeeDashboard.error)}
                    </p>
                  ) : employeeDashboard.isPending ? (
                    <p className="text-sm text-muted-foreground">Loading dashboard…</p>
                  ) : (
                    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Assigned</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.assigned_tasks}
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">To submit</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.awaiting_submission}
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Awaiting review</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.awaiting_review}
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Approved</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.approved_tasks}
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Overdue</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.overdue_tasks}
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Unread alerts</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.unread_notifications}
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Completion</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.completion_rate}%
                        </p>
                      </div>
                      <div className="rounded-lg border p-3">
                        <p className="text-xs text-muted-foreground">Approved on time</p>
                        <p className="text-2xl font-semibold">
                          {employeeDashboard.data?.summary.on_time_approved_tasks}
                        </p>
                      </div>
                    </div>
                  )}
                </section>
                <section className="space-y-5 rounded-2xl border border-border/80 bg-card p-5 shadow-elevated">
                  <div>
                    <h2 className="text-lg font-semibold">Department operations</h2>
                    <p className="text-sm text-muted-foreground">
                      Organization setup, manager task assignment, employee submissions and
                      department reporting.
                    </p>
                  </div>
                  <div className="grid gap-5 xl:grid-cols-2">
                    {["org_admin", "hr_admin"].includes(workspaceAccess.data?.role ?? "") && (
                      <form
                        onSubmit={(event) => {
                          event.preventDefault();
                          createDepartment.mutate();
                        }}
                        className="space-y-3 rounded-lg border p-4"
                      >
                        <h3 className="font-semibold">
                          Organization administrator · Create department
                        </h3>
                        <label className="block text-sm">
                          Department name
                          <input
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={departmentName}
                            onChange={(event) => setDepartmentName(event.target.value)}
                            required
                            minLength={2}
                          />
                        </label>
                        <label className="block text-sm">
                          Department code
                          <input
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={departmentCode}
                            onChange={(event) => setDepartmentCode(event.target.value)}
                            required
                          />
                        </label>
                        <fieldset className="space-y-2 rounded-lg border p-3">
                          <legend className="px-1 text-sm">Department managers</legend>
                          {departmentApprovers.isPending ? (
                            <p className="text-xs text-muted-foreground">Loading members…</p>
                          ) : departmentApprovers.isError ? (
                            <p role="alert" className="text-xs text-destructive">
                              {describeApiError(departmentApprovers.error)}
                            </p>
                          ) : (
                            (departmentApprovers.data ?? []).map((member) => (
                              <label
                                key={member.user_id}
                                className="flex items-center gap-2 text-sm"
                              >
                                <input
                                  type="checkbox"
                                  checked={departmentManagerIds.includes(member.user_id)}
                                  onChange={(event) =>
                                    setDepartmentManagerIds((current) =>
                                      event.target.checked
                                        ? [...new Set([...current, member.user_id])]
                                        : current.filter((id) => id !== member.user_id),
                                    )
                                  }
                                />
                                {member.full_name || member.email}{" "}
                                <span className="text-xs text-muted-foreground">
                                  · {member.role}
                                </span>
                              </label>
                            ))
                          )}
                        </fieldset>
                        <label className="block text-sm">
                          Department branch
                          <select
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={departmentBranchId}
                            onChange={(event) => setDepartmentBranchId(event.target.value)}
                          >
                            <option value="">Organization-wide / choose branch</option>
                            {(workspaceAccess.data?.branches ?? []).map((branch) => (
                              <option key={branch.id} value={branch.id}>
                                {branch.name} ({branch.code})
                              </option>
                            ))}
                          </select>
                        </label>
                        <Button
                          type="submit"
                          disabled={
                            createDepartment.isPending ||
                            !departmentName.trim() ||
                            !departmentCode.trim()
                          }
                        >
                          Create department
                        </Button>
                      </form>
                    )}
                    {["org_admin", "hr_admin", "hr_manager", "manager", "branch_admin"].includes(
                      workspaceAccess.data?.role ?? "",
                    ) && (
                      <form
                        onSubmit={(event) => {
                          event.preventDefault();
                          createDepartmentTask.mutate();
                        }}
                        className="space-y-3 rounded-lg border p-4"
                      >
                        <h3 className="font-semibold">Department manager · Assign task</h3>
                        <label className="block text-sm">
                          Department
                          <select
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={taskDepartmentId}
                            onChange={(event) => {
                              setTaskDepartmentId(event.target.value);
                              setTaskAssigneeId("");
                            }}
                            required
                          >
                            <option value="">Select department</option>
                            {(departments.data ?? []).map((item) => (
                              <option key={item.id} value={item.id}>
                                {item.name} ({item.code})
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="block text-sm">
                          Employee
                          <select
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={taskAssigneeId}
                            onChange={(event) => setTaskAssigneeId(event.target.value)}
                            required
                          >
                            <option value="">Select active member</option>
                            {(departmentMembers.data ?? []).map((item) => (
                              <option key={item.user_id} value={item.user_id}>
                                {item.full_name} · {item.role}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="block text-sm">
                          Task title
                          <input
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={taskTitle}
                            onChange={(event) => setTaskTitle(event.target.value)}
                            required
                            minLength={3}
                          />
                        </label>
                        <label className="block text-sm">
                          Instructions
                          <textarea
                            className="mt-1 min-h-20 w-full rounded-md border bg-background p-3"
                            value={taskDescription}
                            onChange={(event) => setTaskDescription(event.target.value)}
                          />
                        </label>
                        <div className="grid gap-3 sm:grid-cols-2">
                          <label className="block text-sm">
                            Priority
                            <select
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                              value={taskPriority}
                              onChange={(event) => setTaskPriority(event.target.value)}
                            >
                              <option value="low">Low</option>
                              <option value="normal">Normal</option>
                              <option value="high">High</option>
                              <option value="urgent">Urgent</option>
                            </select>
                          </label>
                          <label className="block text-sm">
                            Due date/time
                            <input
                              type="datetime-local"
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                              value={taskDueAt}
                              onChange={(event) => setTaskDueAt(event.target.value)}
                            />
                          </label>
                        </div>
                        <label className="block text-sm">
                          Task branch
                          <select
                            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            value={taskBranchId}
                            onChange={(event) => setTaskBranchId(event.target.value)}
                          >
                            <option value="">Organization-wide / choose branch</option>
                            {(workspaceAccess.data?.branches ?? []).map((branch) => (
                              <option key={branch.id} value={branch.id}>
                                {branch.name} ({branch.code})
                              </option>
                            ))}
                          </select>
                        </label>
                        <Button
                          type="submit"
                          disabled={
                            createDepartmentTask.isPending ||
                            !taskDepartmentId ||
                            !taskAssigneeId ||
                            !taskTitle.trim()
                          }
                        >
                          Assign task
                        </Button>
                      </form>
                    )}
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {(departmentPerformance.data ?? []).map((item) => (
                      <div key={item.department_id} className="rounded-lg border p-3">
                        <p className="text-sm text-muted-foreground">{item.department}</p>
                        <p className="mt-1 text-2xl font-semibold">{item.completion_rate}%</p>
                        <p className="text-xs text-muted-foreground">
                          {item.approved_tasks}/{item.total_tasks} approved · {item.overdue_tasks}{" "}
                          overdue
                        </p>
                      </div>
                    ))}
                  </div>
                  {(departmentPerformance.data ?? []).map((item) => (
                    <div key={item.department_id} className="overflow-x-auto rounded-lg border p-3">
                      <h3 className="mb-3 font-semibold">
                        {item.department} · Employee performance report
                      </h3>
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="border-b text-left">
                            <th className="p-2">Employee</th>
                            <th className="p-2">Assigned</th>
                            <th className="p-2">Approved</th>
                            <th className="p-2">Submitted</th>
                            <th className="p-2">Overdue</th>
                            <th className="p-2">Completion</th>
                          </tr>
                        </thead>
                        <tbody>
                          {item.employee_performance.map((employee) => (
                            <tr key={employee.employee_user_id} className="border-b last:border-0">
                              <td className="p-2">{employee.employee_name}</td>
                              <td className="p-2">{employee.assigned_tasks}</td>
                              <td className="p-2">{employee.approved_tasks}</td>
                              <td className="p-2">{employee.submitted_tasks}</td>
                              <td className="p-2">{employee.overdue_tasks}</td>
                              <td className="p-2">{employee.completion_rate}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ))}
                  <div className="space-y-3">
                    <h3 className="font-semibold">Department tasks and submissions</h3>
                    {departmentTasks.isPending ? (
                      <p className="text-sm text-muted-foreground">Loading department tasks…</p>
                    ) : departmentTasks.isError ? (
                      <p className="text-sm text-muted-foreground">
                        {describeApiError(departmentTasks.error)}
                      </p>
                    ) : (departmentTasks.data ?? []).length === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        No department tasks are assigned or available yet.
                      </p>
                    ) : (
                      <div className="space-y-3">
                        {departmentTasks.data?.map((task) => (
                          <article key={task.id} className="rounded-lg border p-4">
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <div>
                                <h4 className="font-medium">{task.title}</h4>
                                <p className="text-xs text-muted-foreground">
                                  Department #{task.department_id} · Employee #
                                  {task.assignee_user_id} · {task.priority}
                                </p>
                              </div>
                              <span className="rounded-full bg-muted px-2 py-1 text-xs">
                                {task.status}
                              </span>
                            </div>
                            {task.description && (
                              <p className="mt-2 text-sm text-muted-foreground">
                                {task.description}
                              </p>
                            )}
                            {(task.status === "assigned" || task.status === "rejected") &&
                            task.assignee_user_id === employeeDashboard.data?.employee_user_id ? (
                              <div className="mt-3 space-y-2">
                                <textarea
                                  className="min-h-20 w-full rounded-md border bg-background p-3 text-sm"
                                  value={submissions[task.id] ?? ""}
                                  onChange={(event) =>
                                    setSubmissions((current) => ({
                                      ...current,
                                      [task.id]: event.target.value,
                                    }))
                                  }
                                  placeholder="Describe completed work…"
                                />
                                <Button
                                  size="sm"
                                  disabled={
                                    submitDepartmentTask.isPending ||
                                    !(submissions[task.id] ?? "").trim()
                                  }
                                  onClick={() =>
                                    submitDepartmentTask.mutate({
                                      id: task.id,
                                      submission: submissions[task.id] ?? "",
                                    })
                                  }
                                >
                                  Submit work
                                </Button>
                              </div>
                            ) : null}
                            {task.status === "submitted" &&
                            [
                              "org_admin",
                              "hr_admin",
                              "hr_manager",
                              "manager",
                              "branch_admin",
                            ].includes(workspaceAccess.data?.role ?? "") ? (
                              <div className="mt-3 space-y-2">
                                <div className="rounded-md bg-muted p-3 text-sm">
                                  {task.submissions?.[
                                    Math.max(0, (task.submissions?.length ?? 1) - 1)
                                  ]?.submission ?? "Submission received"}
                                </div>
                                <textarea
                                  className="min-h-16 w-full rounded-md border bg-background p-3 text-sm"
                                  value={reviews[task.id] ?? ""}
                                  onChange={(event) =>
                                    setReviews((current) => ({
                                      ...current,
                                      [task.id]: event.target.value,
                                    }))
                                  }
                                  placeholder="Review note"
                                />
                                <div className="flex flex-wrap gap-2">
                                  <Button
                                    size="sm"
                                    disabled={reviewDepartmentTask.isPending}
                                    onClick={() =>
                                      reviewDepartmentTask.mutate({
                                        id: task.id,
                                        decision: "approved",
                                      })
                                    }
                                  >
                                    Approve submission
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="destructive"
                                    disabled={reviewDepartmentTask.isPending}
                                    onClick={() =>
                                      reviewDepartmentTask.mutate({
                                        id: task.id,
                                        decision: "rejected",
                                      })
                                    }
                                  >
                                    Return for correction
                                  </Button>
                                </div>
                              </div>
                            ) : null}
                          </article>
                        ))}
                      </div>
                    )}
                  </div>
                </section>

                <div className="grid gap-6 lg:grid-cols-2">
                  <form
                    onSubmit={submitRequest}
                    className="space-y-3 rounded-xl border bg-card p-5"
                  >
                    <div className="flex items-center gap-2">
                      <Workflow className="size-5 text-primary" />
                      <h2 className="font-semibold">Submit an approval request</h2>
                    </div>
                    <label className="block text-sm font-medium">
                      Workflow definition
                      <select
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={definitionId}
                        onChange={(event) => setDefinitionId(event.target.value)}
                        required
                      >
                        <option value="">Select a workflow</option>
                        {activeDefinitions.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="block text-sm font-medium">
                      Request title
                      <input
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={title}
                        onChange={(event) => setTitle(event.target.value)}
                        maxLength={180}
                        required
                        placeholder="e.g. Approve supplier payment batch"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Module
                      <select
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={moduleKey}
                        onChange={(event) => setModuleKey(event.target.value)}
                      >
                        {[
                          "finance",
                          "accounting",
                          "procurement",
                          "hr",
                          "billing",
                          "school",
                          "hospital",
                          "pharmacy",
                          "laboratory",
                          "sacco",
                          "property",
                          "hotel",
                          "restaurant",
                          "industry",
                        ].map((value) => (
                          <option key={value}>{value}</option>
                        ))}
                      </select>
                    </label>
                    <label className="block text-sm font-medium">
                      Branch ID{" "}
                      <span className="text-muted-foreground font-normal">
                        (required for branch-scoped memberships)
                      </span>
                      <input
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={branchId}
                        onChange={(event) => setBranchId(event.target.value)}
                        placeholder="Branch UUID; leave blank for organization-wide access"
                      />
                    </label>
                    <Button
                      type="submit"
                      disabled={
                        startWorkflow.isPending ||
                        !definitionId ||
                        !title.trim() ||
                        activeDefinitions.length === 0
                      }
                    >
                      {startWorkflow.isPending ? "Submitting…" : "Submit for approval"}
                    </Button>
                  </form>
                  <form
                    onSubmit={submitDefinition}
                    className="space-y-3 rounded-xl border bg-card p-5"
                  >
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="size-5 text-primary" />
                      <h2 className="font-semibold">Configure an approval chain</h2>
                    </div>
                    <label className="block text-sm font-medium">
                      Workflow name
                      <input
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={definitionName}
                        onChange={(event) => setDefinitionName(event.target.value)}
                        maxLength={120}
                        required
                        placeholder="e.g. Purchase approval"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Approval rule
                      <select
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={approvalMode}
                        onChange={(event) =>
                          setApprovalMode(event.target.value as "any" | "all" | "quorum")
                        }
                      >
                        <option value="any">Any one eligible approver</option>
                        <option value="all">All selected approvers</option>
                        <option value="quorum">Required quorum of selected approvers</option>
                      </select>
                    </label>
                    {approvalMode === "any" ? (
                      <label className="block text-sm font-medium">
                        Approver role
                        <input
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                          value={definitionRole}
                          onChange={(event) => setDefinitionRole(event.target.value)}
                          required
                          placeholder="manager"
                        />
                      </label>
                    ) : (
                      <fieldset className="space-y-2 rounded-lg border p-3">
                        <legend className="px-1 text-sm font-medium">
                          Select active approvers
                        </legend>
                        {workflowApprovers.isPending ? (
                          <p className="text-xs text-muted-foreground">
                            Loading organization members…
                          </p>
                        ) : workflowApprovers.isError ? (
                          <p role="alert" className="text-xs text-destructive">
                            {describeApiError(workflowApprovers.error)}
                          </p>
                        ) : (
                          (workflowApprovers.data ?? []).map((member) => (
                            <label key={member.user_id} className="flex items-center gap-2 text-sm">
                              <input
                                type="checkbox"
                                checked={approverIds.includes(member.user_id)}
                                onChange={(event) =>
                                  setApproverIds((current) =>
                                    event.target.checked
                                      ? [...new Set([...current, member.user_id])]
                                      : current.filter((id) => id !== member.user_id),
                                  )
                                }
                              />
                              <span>
                                {member.full_name || member.email}{" "}
                                <span className="text-xs text-muted-foreground">
                                  · {member.role}
                                </span>
                              </span>
                            </label>
                          ))
                        )}
                        {approvalMode === "quorum" && (
                          <label className="block text-sm">
                            Approvals required
                            <input
                              type="number"
                              min="2"
                              max={approverIds.length}
                              value={requiredApprovals}
                              onChange={(event) => setRequiredApprovals(event.target.value)}
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            />
                          </label>
                        )}
                        <p className="text-xs text-muted-foreground">
                          The API revalidates active membership and branch eligibility when the
                          workflow starts.
                        </p>
                      </fieldset>
                    )}
                    <label className="block text-sm font-medium">
                      Escalation role
                      <input
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={definitionEscalationRole}
                        onChange={(event) => setDefinitionEscalationRole(event.target.value)}
                        required
                        placeholder="org_admin"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Applicable modules
                      <input
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={definitionModules}
                        onChange={(event) => setDefinitionModules(event.target.value)}
                        placeholder="finance,procurement"
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      Approval SLA (hours)
                      <input
                        type="number"
                        min="1"
                        max="8760"
                        className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        value={slaHours}
                        onChange={(event) => setSlaHours(event.target.value)}
                        required
                      />
                    </label>
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={makerChecker}
                        onChange={(event) => setMakerChecker(event.target.checked)}
                      />{" "}
                      Enforce maker/checker separation
                    </label>
                    <p className="text-xs text-muted-foreground">
                      The API requires workflow-management permission and validates all assignees
                      against active organization membership.
                    </p>
                    <Button
                      type="submit"
                      variant="outline"
                      disabled={
                        createDefinition.isPending ||
                        !definitionName.trim() ||
                        (approvalMode === "any"
                          ? !definitionRole.trim()
                          : approverIds.length < 2) ||
                        (approvalMode === "quorum" &&
                          (!Number.isInteger(Number(requiredApprovals)) ||
                            Number(requiredApprovals) < 2 ||
                            Number(requiredApprovals) > approverIds.length))
                      }
                    >
                      {createDefinition.isPending ? "Saving…" : "Create workflow definition"}
                    </Button>
                  </form>
                </div>

                <div className="rounded-xl border bg-card p-5">
                  <div className="mb-4 flex items-center justify-between">
                    <div>
                      <h2 className="font-semibold">Workflow notifications</h2>
                      <p className="text-sm text-muted-foreground">
                        New assignments, decisions and automated overdue escalations
                      </p>
                    </div>
                    <span className="rounded-full bg-muted px-3 py-1 text-sm tabular-nums">
                      {unreadNotifications.length} unread
                    </span>
                  </div>
                  {notifications.isError ? (
                    <p className="text-sm text-muted-foreground">
                      {describeApiError(notifications.error)}
                    </p>
                  ) : notifications.isPending ? (
                    <p className="text-sm text-muted-foreground">Loading notifications…</p>
                  ) : (notifications.data ?? []).length === 0 ? (
                    <p className="text-sm text-muted-foreground">No workflow notifications.</p>
                  ) : (
                    <div className="space-y-2">
                      {notifications.data?.map((item) => {
                        const read = Boolean(item.is_read);
                        return (
                          <article
                            key={item.id}
                            className="flex flex-wrap items-start justify-between gap-3 rounded-lg border p-3"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-2">
                                <span className="text-xs uppercase tracking-wide text-muted-foreground">
                                  {(item.notification_type ?? "workflow").replaceAll("_", " ")}
                                </span>
                                {!read && <span className="size-2 rounded-full bg-primary" />}
                              </div>
                              <h3 className="mt-1 font-medium">{item.title}</h3>
                              <p className="mt-1 text-sm text-muted-foreground">{item.message}</p>
                            </div>
                            {!read && (
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={markNotificationRead.isPending}
                                onClick={() => markNotificationRead.mutate(item.id)}
                              >
                                Mark read
                              </Button>
                            )}
                          </article>
                        );
                      })}
                    </div>
                  )}
                </div>

                <section className="rounded-xl border bg-card p-5 space-y-4">
                  <div>
                    <h2 className="font-semibold">Notification preferences</h2>
                    <p className="text-sm text-muted-foreground">
                      Choose how workflow assignments and escalation alerts are sent for this
                      organisation.
                    </p>
                  </div>
                  {notificationPreferences.isError ? (
                    <p role="alert" className="text-sm text-destructive">
                      {describeApiError(notificationPreferences.error)}
                    </p>
                  ) : notificationPreferences.isPending || !notificationPrefs ? (
                    <p className="text-sm text-muted-foreground">
                      Loading notification preferences…
                    </p>
                  ) : (
                    <>
                      <div className="grid gap-3 sm:grid-cols-3">
                        <label className="flex items-center gap-2 rounded-lg border p-3 text-sm">
                          <input
                            type="checkbox"
                            checked={notificationPrefs.email}
                            onChange={(event) =>
                              setNotificationPrefs((current) =>
                                current ? { ...current, email: event.target.checked } : current,
                              )
                            }
                          />{" "}
                          Email
                        </label>
                        <label className="flex items-center gap-2 rounded-lg border p-3 text-sm">
                          <input
                            type="checkbox"
                            checked={notificationPrefs.sms}
                            disabled={
                              !notificationPreferences.data?.sms_available && !notificationPrefs.sms
                            }
                            onChange={(event) =>
                              setNotificationPrefs((current) =>
                                current ? { ...current, sms: event.target.checked } : current,
                              )
                            }
                          />{" "}
                          SMS{" "}
                          {notificationPreferences.data?.sms_available ? "" : "(not configured)"}
                        </label>
                        <label className="flex items-center gap-2 rounded-lg border p-3 text-sm">
                          <input
                            type="checkbox"
                            checked={notificationPrefs.whatsapp}
                            disabled={
                              !notificationPreferences.data?.whatsapp_available &&
                              !notificationPrefs.whatsapp
                            }
                            onChange={(event) =>
                              setNotificationPrefs((current) =>
                                current ? { ...current, whatsapp: event.target.checked } : current,
                              )
                            }
                          />{" "}
                          WhatsApp{" "}
                          {notificationPreferences.data?.whatsapp_available
                            ? ""
                            : "(not configured)"}
                        </label>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        SMS and WhatsApp require a verified E.164 phone number and an enabled
                        provider integration. The API checks this again when saving.
                      </p>
                      <Button
                        size="sm"
                        onClick={() => saveNotificationPreferences.mutate()}
                        disabled={saveNotificationPreferences.isPending}
                      >
                        {saveNotificationPreferences.isPending
                          ? "Saving…"
                          : "Save notification preferences"}
                      </Button>
                    </>
                  )}
                </section>
                {(workspaceAccess.data?.actions ?? []).includes("manage") && (
                  <section className="rounded-xl border bg-card p-5 space-y-3">
                    <div>
                      <h2 className="font-semibold">Notification delivery monitor</h2>
                      <p className="text-sm text-muted-foreground">
                        Recent SMS and WhatsApp delivery attempts. Message contents and secrets are
                        not shown.
                      </p>
                    </div>
                    {notificationDeliveries.isError ? (
                      <p role="alert" className="text-sm text-destructive">
                        {describeApiError(notificationDeliveries.error)}
                      </p>
                    ) : notificationDeliveries.isPending ? (
                      <p className="text-sm text-muted-foreground">Loading delivery history…</p>
                    ) : (notificationDeliveries.data ?? []).length === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        No external notification deliveries have been queued.
                      </p>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full min-w-[720px] text-left text-xs">
                          <thead>
                            <tr className="border-b text-muted-foreground">
                              <th className="p-2">Created</th>
                              <th className="p-2">Recipient</th>
                              <th className="p-2">Channel</th>
                              <th className="p-2">Status</th>
                              <th className="p-2">Attempts</th>
                              <th className="p-2">Provider reference</th>
                              <th className="p-2">Last error</th>
                            </tr>
                          </thead>
                          <tbody>
                            {notificationDeliveries.data?.map((item) => (
                              <tr key={item.id} className="border-b">
                                <td className="p-2 whitespace-nowrap">
                                  {new Date(item.created_at).toLocaleString()}
                                </td>
                                <td className="p-2">User #{item.recipient_user_id}</td>
                                <td className="p-2 uppercase">{item.channel}</td>
                                <td className="p-2">{item.provider_status || item.status}</td>
                                <td className="p-2 tabular-nums">{item.attempts}</td>
                                <td className="p-2 break-all">{item.provider_message_id || "—"}</td>
                                <td className="p-2">{item.last_error || "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void notificationDeliveries.refetch()}
                      disabled={notificationDeliveries.isFetching}
                    >
                      Refresh delivery history
                    </Button>
                  </section>
                )}
                <div className="rounded-xl border bg-card p-5">
                  <div className="mb-4 flex items-center justify-between">
                    <div>
                      <h2 className="font-semibold">My pending approvals</h2>
                      <p className="text-sm text-muted-foreground">
                        Tasks assigned to your user or organization role
                      </p>
                    </div>
                    <span className="rounded-full bg-muted px-3 py-1 text-sm tabular-nums">
                      {pendingTasks.length}
                    </span>
                  </div>
                  {tasks.isPending ? (
                    <p className="text-sm text-muted-foreground">Loading assigned tasks…</p>
                  ) : pendingTasks.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      No pending approvals assigned to you.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {pendingTasks.map((task) => (
                        <article key={task.id} className="rounded-lg border p-4">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <h3 className="font-medium">{task.title}</h3>
                              <p className="mt-1 text-xs text-muted-foreground">
                                {task.module_key || "General"} ·{" "}
                                {task.branch_id ? `Branch ${task.branch_id}` : "Organization-wide"}
                              </p>
                            </div>
                            <span className="text-xs text-muted-foreground">
                              Step {(task.current_step ?? 0) + 1} of {task.steps?.length ?? 1}
                            </span>
                          </div>
                          {task.due_at && (
                            <p className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
                              <Clock3 className="size-3.5" />
                              Due {new Date(task.due_at).toLocaleString()}
                            </p>
                          )}
                          <textarea
                            className="mt-3 min-h-20 w-full rounded-md border bg-background p-3 text-sm"
                            value={comment[task.id] ?? ""}
                            onChange={(event) =>
                              setComment((current) => ({
                                ...current,
                                [task.id]: event.target.value,
                              }))
                            }
                            placeholder="Decision note (optional)"
                          />
                          <div className="mt-3 flex flex-wrap gap-2">
                            <Button
                              size="sm"
                              disabled={decide.isPending}
                              onClick={() => decide.mutate({ id: task.id, decision: "approve" })}
                            >
                              <CheckCircle2 className="mr-2 size-4" />
                              Approve
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              disabled={decide.isPending}
                              onClick={() => decide.mutate({ id: task.id, decision: "reject" })}
                            >
                              <XCircle className="mr-2 size-4" />
                              Reject
                            </Button>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-xl border bg-card p-5">
                  <div className="mb-3 flex items-center gap-2">
                    <GitBranch className="size-5 text-primary" />
                    <h2 className="font-semibold">Overdue approvals</h2>
                  </div>
                  {escalations.isError ? (
                    <p className="text-sm text-muted-foreground">
                      The escalation queue is available to users with workflow-management
                      permission.
                    </p>
                  ) : escalations.isPending ? (
                    <p className="text-sm text-muted-foreground">Checking overdue approvals…</p>
                  ) : (escalations.data ?? []).length === 0 ? (
                    <p className="text-sm text-muted-foreground">No overdue approval tasks.</p>
                  ) : (
                    <ul className="space-y-2">
                      {escalations.data?.map((item) => (
                        <li key={item.id} className="rounded-lg border p-3">
                          <p className="font-medium">{item.title}</p>
                          <p className="text-xs text-muted-foreground">
                            Overdue since{" "}
                            {item.due_at ? new Date(item.due_at).toLocaleString() : "unknown"} ·{" "}
                            {item.assignee_role || "Assigned user"}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}
