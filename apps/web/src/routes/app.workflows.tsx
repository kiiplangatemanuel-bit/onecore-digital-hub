import { useMemo, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock3, GitBranch, RefreshCw, ShieldCheck, Workflow, XCircle } from "lucide-react";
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
  steps?: Array<{ name: string; assignee_role?: string | null; assignee_user_ids?: number[]; sla_hours: number }>;
  assignee_role?: string | null;
  due_at?: string;
  maker_user_id?: number;
  history?: Array<{ step_name: string; decision: string; actor_user_id: number; comment?: string; at: string }>;
  notification_type?: string;
  message?: string;
  recipient_role?: string | null;
  read_by_user_ids?: number[];
  is_read?: boolean;
  branch_id?: string | null;
};

type DepartmentRow = { id: number; name: string; code: string; description?: string; manager_user_ids?: number[]; branch_id?: string | null };
type DepartmentMember = { user_id: number; full_name: string; email: string; role: string };
type DepartmentTask = { id: number; department_id: number; title: string; description?: string; assignee_user_id: number; status: string; priority: string; due_at?: string | null; submissions?: Array<{ submission: string; submitted_at: string; evidence_urls?: string[] }>; review_history?: Array<{ decision: string; comment?: string; reviewed_at: string }> };

export const Route = createFileRoute("/app/workflows")({
  head: () => pageHead({ title: "Approval workflows", description: "Manage approval tasks and workflow definitions in your OneCore workspace.", path: "/app/workflows", noindex: true }),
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
  const [departmentName, setDepartmentName] = useState("");
  const [departmentCode, setDepartmentCode] = useState("");
  const [departmentManagers, setDepartmentManagers] = useState("");
  const [taskDepartmentId, setTaskDepartmentId] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [taskAssigneeId, setTaskAssigneeId] = useState("");
  const [taskBranchId, setTaskBranchId] = useState("");
  const [taskPriority, setTaskPriority] = useState("normal");
  const [taskDueAt, setTaskDueAt] = useState("");
  const [submissions, setSubmissions] = useState<Record<number, string>>({});
  const [reviews, setReviews] = useState<Record<number, string>>({});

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
    queryFn: () => apiRequest<Array<{ department_id: number; department: string; total_tasks: number; approved_tasks: number; submitted_tasks: number; overdue_tasks: number; completion_rate: number }>>("/workflows/department-performance"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const departmentMembers = useQuery({
    queryKey: ["department-members", organizationId, taskDepartmentId],
    queryFn: () => apiRequest<DepartmentMember[]>(`/workflows/departments/${taskDepartmentId}/members`),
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
  };
  const createDefinition = useMutation({
    mutationFn: () => apiRequest<WorkflowRow>("/workflows/definitions", {
      method: "POST",
      body: {
        name: definitionName.trim(),
        maker_checker: makerChecker,
        module_keys: definitionModules.split(",").map(value => value.trim()).filter(Boolean),
        branch_id: branchId.trim() || null,
        steps: [{ name: "Approval", assignee_role: definitionRole.trim(), escalation_role: definitionEscalationRole.trim(), sla_hours: Number(slaHours) }],
      },
    }),
    onSuccess: () => { toast.success("Approval workflow created"); setDefinitionName(""); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });
  const startWorkflow = useMutation({
    mutationFn: () => apiRequest<WorkflowRow>("/workflows/instances", {
      method: "POST",
      body: { definition_id: Number(definitionId), module_key: moduleKey, title: title.trim(), description: "", branch_id: branchId.trim() || null },
    }),
    onSuccess: () => { toast.success("Approval request submitted"); setTitle(""); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });
  const markNotificationRead = useMutation({
    mutationFn: (id: number) => apiRequest<WorkflowRow>(`/workflows/notifications/${id}/read`, { method: "POST", body: {} }),
    onSuccess: () => refresh(),
    onError: error => toast.error(describeApiError(error)),
  });
  const decide = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "approve" | "reject" }) =>
      apiRequest<WorkflowRow>(`/workflows/instances/${id}/decision`, {
        method: "POST", body: { decision, comment: comment[id] ?? "" },
      }),
    onSuccess: (_result, variables) => { toast.success(variables.decision === "approve" ? "Approval recorded" : "Request rejected"); setComment(current => ({ ...current, [variables.id]: "" })); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });

  const createDepartment = useMutation({
    mutationFn: () => apiRequest<DepartmentRow>("/workflows/departments", { method: "POST", body: {
      name: departmentName.trim(), code: departmentCode.trim(),
      manager_user_ids: departmentManagers.split(",").map(value => Number(value.trim())).filter(value => Number.isInteger(value) && value > 0),
      branch_id: branchId.trim() || null,
    }}),
    onSuccess: () => { toast.success("Department created"); setDepartmentName(""); setDepartmentCode(""); setDepartmentManagers(""); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });
  const createDepartmentTask = useMutation({
    mutationFn: () => apiRequest<DepartmentTask>("/workflows/department-tasks", { method: "POST", body: {
      department_id: Number(taskDepartmentId), title: taskTitle.trim(), description: taskDescription.trim(),
      assignee_user_id: Number(taskAssigneeId), priority: taskPriority,
      due_at: taskDueAt ? new Date(taskDueAt).toISOString() : null, branch_id: taskBranchId.trim() || null,
    }}),
    onSuccess: () => { toast.success("Task assigned"); setTaskTitle(""); setTaskDescription(""); setTaskAssigneeId(""); setTaskDueAt(""); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });
  const submitDepartmentTask = useMutation({
    mutationFn: ({ id, submission }: { id: number; submission: string }) =>
      apiRequest<DepartmentTask>(`/workflows/department-tasks/${id}/submission`, { method: "POST", body: { submission, evidence_urls: [] } }),
    onSuccess: (_result, variables) => { toast.success("Work submitted for review"); setSubmissions(current => ({ ...current, [variables.id]: "" })); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });
  const reviewDepartmentTask = useMutation({
    mutationFn: ({ id, decision }: { id: number; decision: "approved" | "rejected" }) =>
      apiRequest<DepartmentTask>(`/workflows/department-tasks/${id}/review`, { method: "PATCH", body: { decision, comment: reviews[id] ?? "" } }),
    onSuccess: (_result, variables) => { toast.success(`Task ${variables.decision}`); setReviews(current => ({ ...current, [variables.id]: "" })); refresh(); },
    onError: error => toast.error(describeApiError(error)),
  });

  const activeDefinitions = useMemo(() => (definitions.data ?? []).filter(item => item.status === "active"), [definitions.data]);
  const pendingTasks = tasks.data ?? [];
  const unreadNotifications = (notifications.data ?? []).filter(item => !item.is_read);

  const submitDefinition = (event: FormEvent<HTMLFormElement>) => { event.preventDefault(); createDefinition.mutate(); };
  const submitRequest = (event: FormEvent<HTMLFormElement>) => { event.preventDefault(); startWorkflow.mutate(); };

  return <SiteLayout>
    <PageHero eyebrow="Workspace approvals" title="Workflow task queue" intro="Submit requests, review assigned approvals, enforce maker/checker separation and monitor overdue work across your organization." />
    <Section>
      <div className="grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <WorkspaceSidebar />
        <div>
      {!token ? <EmptyNotice title="Sign in required" body="Approval tasks are private to your organization." action={<Link to="/login" className="font-semibold text-primary underline">Sign in</Link>} /> :
      !organizationId ? <EmptyNotice title="Select an organization" body="Choose an active organization before opening its approval queue." action={<Link to="/app" className="font-semibold text-primary underline">Open workspace</Link>} /> :
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-sm text-muted-foreground">Organization-scoped approvals · branch access is enforced by the API</div>
          <Button variant="outline" onClick={refresh} disabled={definitions.isFetching || tasks.isFetching || escalations.isFetching}><RefreshCw className="mr-2 size-4"/>Refresh queue</Button>
        </div>
        {(definitions.isError || tasks.isError) && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">{describeApiError(definitions.error ?? tasks.error)}</div>}
        <div className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={submitRequest} className="space-y-3 rounded-xl border bg-card p-5">
            <div className="flex items-center gap-2"><Workflow className="size-5 text-primary"/><h2 className="font-semibold">Submit an approval request</h2></div>
            <label className="block text-sm font-medium">Workflow definition<select className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={definitionId} onChange={event => setDefinitionId(event.target.value)} required><option value="">Select a workflow</option>{activeDefinitions.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <label className="block text-sm font-medium">Request title<input className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={title} onChange={event => setTitle(event.target.value)} maxLength={180} required placeholder="e.g. Approve supplier payment batch"/></label>
            <label className="block text-sm font-medium">Module<select className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={moduleKey} onChange={event => setModuleKey(event.target.value)}>{["finance","accounting","procurement","hr","billing","school","hospital","pharmacy","laboratory","sacco","property","hotel","restaurant","industry"].map(value => <option key={value}>{value}</option>)}</select></label>
            <label className="block text-sm font-medium">Branch ID <span className="text-muted-foreground font-normal">(required for branch-scoped memberships)</span><input className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={branchId} onChange={event => setBranchId(event.target.value)} placeholder="Branch UUID; leave blank for organization-wide access"/></label>
            <Button type="submit" disabled={startWorkflow.isPending || !definitionId || !title.trim() || activeDefinitions.length === 0}>{startWorkflow.isPending ? "Submitting…" : "Submit for approval"}</Button>
          </form>
          <form onSubmit={submitDefinition} className="space-y-3 rounded-xl border bg-card p-5">
            <div className="flex items-center gap-2"><ShieldCheck className="size-5 text-primary"/><h2 className="font-semibold">Configure an approval chain</h2></div>
            <label className="block text-sm font-medium">Workflow name<input className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={definitionName} onChange={event => setDefinitionName(event.target.value)} maxLength={120} required placeholder="e.g. Purchase approval"/></label>
            <label className="block text-sm font-medium">Approver role<input className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={definitionRole} onChange={event => setDefinitionRole(event.target.value)} required placeholder="manager"/></label>
            <label className="block text-sm font-medium">Escalation role<input className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={definitionEscalationRole} onChange={event => setDefinitionEscalationRole(event.target.value)} required placeholder="org_admin"/></label>
            <label className="block text-sm font-medium">Applicable modules<input className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={definitionModules} onChange={event => setDefinitionModules(event.target.value)} placeholder="finance,procurement"/></label>
            <label className="block text-sm font-medium">Approval SLA (hours)<input type="number" min="1" max="8760" className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={slaHours} onChange={event => setSlaHours(event.target.value)} required/></label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={makerChecker} onChange={event => setMakerChecker(event.target.checked)}/> Enforce maker/checker separation</label>
            <p className="text-xs text-muted-foreground">The API requires workflow-management permission and validates all assignees against active organization membership.</p>
            <Button type="submit" variant="outline" disabled={createDefinition.isPending || !definitionName.trim() || !definitionRole.trim()}>{createDefinition.isPending ? "Saving…" : "Create workflow definition"}</Button>
          </form>
        </div>

        <div className="rounded-xl border bg-card p-5">
          <div className="mb-4 flex items-center justify-between"><div><h2 className="font-semibold">Workflow notifications</h2><p className="text-sm text-muted-foreground">New assignments, decisions and automated overdue escalations</p></div><span className="rounded-full bg-muted px-3 py-1 text-sm tabular-nums">{unreadNotifications.length} unread</span></div>
          {notifications.isError ? <p className="text-sm text-muted-foreground">{describeApiError(notifications.error)}</p> :
          notifications.isPending ? <p className="text-sm text-muted-foreground">Loading notifications…</p> :
          (notifications.data ?? []).length === 0 ? <p className="text-sm text-muted-foreground">No workflow notifications.</p> :
          <div className="space-y-2">{notifications.data?.map(item => {
            const read = Boolean(item.is_read);
            return <article key={item.id} className="flex flex-wrap items-start justify-between gap-3 rounded-lg border p-3">
              <div className="min-w-0 flex-1"><div className="flex items-center gap-2"><span className="text-xs uppercase tracking-wide text-muted-foreground">{(item.notification_type ?? "workflow").replaceAll("_", " ")}</span>{!read && <span className="size-2 rounded-full bg-primary"/>}</div><h3 className="mt-1 font-medium">{item.title}</h3><p className="mt-1 text-sm text-muted-foreground">{item.message}</p></div>
              {!read && <Button size="sm" variant="outline" disabled={markNotificationRead.isPending} onClick={() => markNotificationRead.mutate(item.id)}>Mark read</Button>}
            </article>;
          })}</div>}
        </div>

        <div className="rounded-xl border bg-card p-5">
          <div className="mb-4 flex items-center justify-between"><div><h2 className="font-semibold">My pending approvals</h2><p className="text-sm text-muted-foreground">Tasks assigned to your user or organization role</p></div><span className="rounded-full bg-muted px-3 py-1 text-sm tabular-nums">{pendingTasks.length}</span></div>
          {tasks.isPending ? <p className="text-sm text-muted-foreground">Loading assigned tasks…</p> : pendingTasks.length === 0 ? <p className="text-sm text-muted-foreground">No pending approvals assigned to you.</p> :
          <div className="space-y-3">{pendingTasks.map(task => <article key={task.id} className="rounded-lg border p-4">
            <div className="flex flex-wrap items-start justify-between gap-2"><div><h3 className="font-medium">{task.title}</h3><p className="mt-1 text-xs text-muted-foreground">{task.module_key || "General"} · {task.branch_id ? `Branch ${task.branch_id}` : "Organization-wide"}</p></div><span className="text-xs text-muted-foreground">Step {(task.current_step ?? 0) + 1} of {task.steps?.length ?? 1}</span></div>
            {task.due_at && <p className="mt-2 flex items-center gap-2 text-xs text-muted-foreground"><Clock3 className="size-3.5"/>Due {new Date(task.due_at).toLocaleString()}</p>}
            <textarea className="mt-3 min-h-20 w-full rounded-md border bg-background p-3 text-sm" value={comment[task.id] ?? ""} onChange={event => setComment(current => ({ ...current, [task.id]: event.target.value }))} placeholder="Decision note (optional)"/>
            <div className="mt-3 flex flex-wrap gap-2"><Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({id:task.id,decision:"approve"})}><CheckCircle2 className="mr-2 size-4"/>Approve</Button><Button size="sm" variant="destructive" disabled={decide.isPending} onClick={() => decide.mutate({id:task.id,decision:"reject"})}><XCircle className="mr-2 size-4"/>Reject</Button></div>
          </article>)}</div>}
        </div>

        <div className="rounded-xl border bg-card p-5">
          <div className="mb-3 flex items-center gap-2"><GitBranch className="size-5 text-primary"/><h2 className="font-semibold">Overdue approvals</h2></div>
          {escalations.isError ? <p className="text-sm text-muted-foreground">The escalation queue is available to users with workflow-management permission.</p> :
          escalations.isPending ? <p className="text-sm text-muted-foreground">Checking overdue approvals…</p> :
          (escalations.data ?? []).length === 0 ? <p className="text-sm text-muted-foreground">No overdue approval tasks.</p> :
          <ul className="space-y-2">{escalations.data?.map(item => <li key={item.id} className="rounded-lg border p-3"><p className="font-medium">{item.title}</p><p className="text-xs text-muted-foreground">Overdue since {item.due_at ? new Date(item.due_at).toLocaleString() : "unknown"} · {item.assignee_role || "Assigned user"}</p></li>)}</ul>}
        </div>
      </div>}
        </div>
      </div>
    </Section>
  </SiteLayout>;
}
