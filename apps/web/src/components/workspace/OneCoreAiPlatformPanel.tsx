import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { api, apiRequest, describeApiError } from "@/lib/api";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";

type Feature = { key: string; name: string; available: boolean; enabled: boolean };
type FeatureResponse = {
  integration: string;
  standalone_product: false;
  module_access: boolean;
  provider_configured: boolean;
  features: Feature[];
  settings: {
    default_language: string;
    monthly_budget_tokens: number | null;
    require_agent_approval: boolean;
  };
};

export function OneCoreAiPlatformPanel() {
  const client = useQueryClient();
  const [enabled, setEnabled] = useState<string[]>([]);
  const [language, setLanguage] = useState("en");
  const [budget, setBudget] = useState("");
  const [agentName, setAgentName] = useState("");
  const [agentInstructions, setAgentInstructions] = useState("");
  const [agentTask, setAgentTask] = useState("");
  const [agentId, setAgentId] = useState("");
  const [agentModules, setAgentModules] = useState<string[]>(["crm", "support", "workflows"]);
  const [agentContext, setAgentContext] = useState("{}");
  const [biModules, setBiModules] = useState<string[]>([]);
  const [biQuestion, setBiQuestion] = useState("");
  const [biData, setBiData] = useState(
    '[{"period":"Q1","revenue":120000},{"period":"Q2","revenue":145000}]',
  );
  const [documentType, setDocumentType] = useState("Business report");
  const [documentInstructions, setDocumentInstructions] = useState("");
  const [documentSource, setDocumentSource] = useState("");
  const [supportQuestion, setSupportQuestion] = useState("");
  const [supportContext, setSupportContext] = useState("");
  const [ticketSubject, setTicketSubject] = useState("");
  const [ticketMessage, setTicketMessage] = useState("");
  const [ticketDrafts, setTicketDrafts] = useState<Record<string, number>>({});
  const [output, setOutput] = useState("");
  const [knowledgeTitle, setKnowledgeTitle] = useState("");
  const [knowledgeContent, setKnowledgeContent] = useState("");
  const [knowledgeModule, setKnowledgeModule] = useState("general");
  const [knowledgeTags, setKnowledgeTags] = useState("");
  const features = useQuery({
    queryKey: ["ai-platform-features"],
    queryFn: () => apiRequest<FeatureResponse>("/ai-platform/features"),
    retry: false,
  });
  const me = useQuery({ queryKey: ["current-user"], queryFn: api.me, retry: false });
  const agentRuns = useQuery({
    queryKey: ["ai-platform-agent-runs"],
    queryFn: () =>
      apiRequest<
        Array<{
          id: number;
          agent_name: string;
          task: string;
          proposal: string;
          status: string;
          execution_status?: string;
          execution_error?: string;
          created_by: number;
          created_at: string;
        }>
      >("/ai-platform/agent-runs"),
    retry: false,
    refetchInterval: 5000,
  });
  const supportTickets = useQuery({
    queryKey: ["ai-platform-support-tickets"],
    queryFn: () =>
      apiRequest<
        Array<{ ticket_number: string; subject: string; status: string; priority: string }>
      >("/ai-platform/support/tickets"),
    enabled: !!features.data?.features.some((x) => x.key === "ai_customer_support" && x.enabled),
    retry: false,
  });
  const knowledgeEntries = useQuery({
    queryKey: ["ai-platform-knowledge"],
    queryFn: () =>
      apiRequest<
        Array<{ id: number; title: string; module_key: string; content: string; status: string }>
      >("/ai-platform/knowledge"),
    enabled: !!features.data?.features.some((x) => x.key === "ai_assistant" && x.enabled),
    retry: false,
  });
  const saveKnowledge = useMutation({
    mutationFn: () =>
      apiRequest("/ai-platform/knowledge", {
        method: "POST",
        body: {
          title: knowledgeTitle,
          content: knowledgeContent,
          module_key: knowledgeModule,
          tags: knowledgeTags
            .split(",")
            .map((x) => x.trim())
            .filter(Boolean),
        },
      }),
    onSuccess: async () => {
      setKnowledgeTitle("");
      setKnowledgeContent("");
      setKnowledgeTags("");
      toast.success("Knowledge published for this organisation's AI");
      await client.invalidateQueries({ queryKey: ["ai-platform-knowledge"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const archiveKnowledge = useMutation({
    mutationFn: (id: number) => apiRequest("/ai-platform/knowledge/" + id, { method: "DELETE" }),
    onSuccess: async () => {
      toast.success("Knowledge archived");
      await client.invalidateQueries({ queryKey: ["ai-platform-knowledge"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const agents = useQuery({
    queryKey: ["ai-platform-agents"],
    queryFn: () =>
      apiRequest<Array<{ id: number; name: string; module_scope: string[] }>>(
        "/ai-platform/agents",
      ),
    retry: false,
  });
  useEffect(() => {
    if (features.data) {
      setEnabled(features.data.features.filter((x) => x.enabled).map((x) => x.key));
      setLanguage(features.data.settings.default_language || "en");
      setBudget(
        features.data.settings.monthly_budget_tokens == null
          ? ""
          : String(features.data.settings.monthly_budget_tokens),
      );
    }
  }, [features.data]);
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ["ai-platform-features"] });
    await client.invalidateQueries({ queryKey: ["ai-platform-agents"] });
    await client.invalidateQueries({ queryKey: ["ai-platform-agent-runs"] });
  };
  const saveSettings = useMutation({
    mutationFn: () =>
      apiRequest("/ai-platform/organization-settings", {
        method: "PUT",
        body: {
          enabled_features: enabled,
          default_language: language,
          monthly_budget_tokens: budget.trim() ? Number(budget) : null,
          require_agent_approval: true,
        },
      }),
    onSuccess: async () => {
      toast.success("Shared AI integration settings saved");
      await refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const createAgent = useMutation({
    mutationFn: () =>
      apiRequest<{ id: number }>("/ai-platform/agents", {
        method: "POST",
        body: {
          name: agentName,
          description: "Organisation workflow assistant",
          module_scope: agentModules,
          instructions: agentInstructions,
        },
      }),
    onSuccess: async (result) => {
      setAgentId(String(result.id));
      setAgentName("");
      setAgentInstructions("");
      await refresh();
      toast.success("AI agent created");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const runAgent = useMutation({
    mutationFn: () =>
      apiRequest<{ id: number; proposal: string; status: string }>(
        "/ai-platform/agents/" + agentId + "/runs",
        {
          method: "POST",
          body: { task: agentTask, context: JSON.parse(agentContext) },
        },
      ),
    onSuccess: async (result) => {
      setOutput("Agent proposal (" + result.status + ")\n\n" + result.proposal);
      setAgentTask("");
      await client.invalidateQueries({ queryKey: ["ai-platform-agent-runs"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const analyze = useMutation({
    mutationFn: () =>
      apiRequest<{ analysis: string }>("/ai-platform/bi/analyze", {
        method: "POST",
        body: { question: biQuestion, data: JSON.parse(biData), module_keys: biModules },
      }),
    onSuccess: (result) => setOutput(result.analysis),
    onError: (error) => toast.error(describeApiError(error)),
  });
  const generateDocument = useMutation({
    mutationFn: () =>
      apiRequest<{ content: string }>("/ai-platform/documents/generate", {
        method: "POST",
        body: {
          document_type: documentType,
          instructions: documentInstructions,
          source_text: documentSource,
          language,
        },
      }),
    onSuccess: (result) => setOutput(result.content),
    onError: (error) => toast.error(describeApiError(error)),
  });
  const createSupportTicket = useMutation({
    mutationFn: () =>
      apiRequest<{ ticket_number: string }>("/ai-platform/support/tickets", {
        method: "POST",
        body: { subject: ticketSubject, message: ticketMessage },
      }),
    onSuccess: async (result) => {
      setTicketSubject("");
      setTicketMessage("");
      toast.success("Support ticket created: " + result.ticket_number);
      await client.invalidateQueries({ queryKey: ["ai-platform-support-tickets"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const draftTicketReply = useMutation({
    mutationFn: (ticketNumber: string) =>
      apiRequest<{ answer_id: number; draft: string; ticket_number: string }>(
        "/ai-platform/support/tickets/" + ticketNumber + "/draft-reply",
        { method: "POST" },
      ),
    onSuccess: async (result) => {
      setTicketDrafts((current) => ({ ...current, [result.ticket_number]: result.answer_id }));
      setOutput(result.draft);
      toast.success("AI reply drafted; organisation administrator review is required");
      await client.invalidateQueries({ queryKey: ["ai-platform-support-tickets"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const publishTicketReply = useMutation({
    mutationFn: ({ ticketNumber, answerId }: { ticketNumber: string; answerId: number }) =>
      apiRequest("/ai-platform/support/tickets/" + ticketNumber + "/publish-reply", {
        method: "POST",
        body: { answer_id: answerId },
      }),
    onSuccess: async (_, variables) => {
      toast.success("Reviewed AI reply published");
      setTicketDrafts((current) => {
        const next = { ...current };
        delete next[variables.ticketNumber];
        return next;
      });
      await client.invalidateQueries({ queryKey: ["ai-platform-support-tickets"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const resolveTicket = useMutation({
    mutationFn: (ticketNumber: string) =>
      apiRequest("/ai-platform/support/tickets/" + ticketNumber, {
        method: "PATCH",
        body: { status: "resolved" },
      }),
    onSuccess: async () => {
      toast.success("Support ticket resolved");
      await client.invalidateQueries({ queryKey: ["ai-platform-support-tickets"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const answerSupport = useMutation({
    mutationFn: () =>
      apiRequest<{ answer: string }>("/ai-platform/support/answer", {
        method: "POST",
        body: { question: supportQuestion, knowledge_context: supportContext },
      }),
    onSuccess: (result) => setOutput(result.answer),
    onError: (error) => toast.error(describeApiError(error)),
  });

  if (features.isPending)
    return (
      <div className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">
        Loading OneCore AI product entitlements…
      </div>
    );
  if (features.isError)
    return (
      <div
        role="alert"
        className="rounded-xl border border-destructive/30 bg-card p-4 text-sm text-destructive"
      >
        {describeApiError(features.error)}
      </div>
    );
  const subscribed = features.data.subscribed;
  const feature = (key: string) => features.data.features.some((x) => x.key === key && x.enabled);
  const busy =
    saveSettings.isPending ||
    createAgent.isPending ||
    runAgent.isPending ||
    analyze.isPending ||
    generateDocument.isPending ||
    answerSupport.isPending ||
    createSupportTicket.isPending ||
    draftTicketReply.isPending ||
    publishTicketReply.isPending ||
    resolveTicket.isPending ||
    saveKnowledge.isPending ||
    archiveKnowledge.isPending;

  return (
    <div className="space-y-5">
      <section className="rounded-xl border bg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">OneCore AI product controls</h2>
            <p className="text-sm text-muted-foreground">
              Subscription entitlements and organisation-level feature access.
            </p>
          </div>
          <span
            className={
              "rounded-full px-3 py-1 text-xs font-semibold " +
              (subscribed ? "bg-emerald-100 text-emerald-800" : "bg-muted text-muted-foreground")
            }
          >
            {subscribed ? "AI subscription active" : "AI subscription required"}
          </span>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {features.data.features.map((item) => (
            <label key={item.key} className="flex items-start gap-3 rounded-lg border p-3 text-sm">
              <input
                type="checkbox"
                className="mt-1"
                checked={enabled.includes(item.key)}
                disabled={!item.subscribed || !subscribed}
                onChange={(event) =>
                  setEnabled((current) =>
                    event.target.checked
                      ? [...current, item.key]
                      : current.filter((x) => x !== item.key),
                  )
                }
              />
              <span>
                <span className="block font-medium">{item.name}</span>
                <span className="text-xs text-muted-foreground">
                  {!item.subscribed ? "Not in subscription" : item.enabled ? "Enabled" : "Disabled"}
                </span>
              </span>
            </label>
          ))}
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <label className="text-sm font-medium">
            Default language
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            >
              <option value="en">English</option>
              <option value="sw">Kiswahili</option>
              <option value="fr">French</option>
              <option value="ar">Arabic</option>
              <option value="so">Somali</option>
              <option value="am">Amharic</option>
            </select>
          </label>
          <label className="text-sm font-medium">
            Monthly token budget
            <input
              type="number"
              min="0"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="No organisation limit"
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
            />
          </label>
          <div className="flex items-end">
            <Button disabled={!subscribed || busy} onClick={() => saveSettings.mutate()}>
              Save organisation controls
            </Button>
          </div>
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          Only organisation administrators can save these controls. Superadmin subscription
          entitlements remain authoritative.
        </p>
      </section>

      {feature("ai_assistant") && (
        <section className="rounded-xl border bg-card p-5">
          <h3 className="font-semibold">Organisation AI knowledge base</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Add approved procedures, product information, policies and FAQs. OneCore AI retrieves
            relevant entries for agent planning and customer support. This is grounded retrieval,
            not model retraining.
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <input
              value={knowledgeTitle}
              onChange={(e) => setKnowledgeTitle(e.target.value)}
              placeholder="Knowledge title"
              className="h-10 rounded-md border bg-background px-3"
            />
            <select
              value={knowledgeModule}
              onChange={(e) => setKnowledgeModule(e.target.value)}
              className="h-10 rounded-md border bg-background px-3"
            >
              {[
                "general",
                "crm",
                "support",
                "workflows",
                "inventory",
                "pos",
                "procurement",
                "billing",
                "reports",
              ].map((x) => (
                <option key={x} value={x}>
                  {x}
                </option>
              ))}
            </select>
          </div>
          <input
            value={knowledgeTags}
            onChange={(e) => setKnowledgeTags(e.target.value)}
            placeholder="Tags, comma separated"
            className="mt-2 h-10 w-full rounded-md border bg-background px-3"
          />
          <textarea
            value={knowledgeContent}
            onChange={(e) => setKnowledgeContent(e.target.value)}
            rows={4}
            placeholder="Paste verified organisation procedures and reference material (minimum 30 characters)"
            className="mt-2 w-full rounded-md border bg-background p-3"
          />
          <Button
            className="mt-2"
            disabled={
              busy || knowledgeTitle.trim().length < 3 || knowledgeContent.trim().length < 30
            }
            onClick={() => saveKnowledge.mutate()}
          >
            Publish approved knowledge
          </Button>
          <div className="mt-4 space-y-2">
            {knowledgeEntries.data?.map((entry) => (
              <div
                key={entry.id}
                className="flex items-center justify-between gap-3 rounded-lg border p-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{entry.title}</p>
                  <p className="text-xs text-muted-foreground">
                    {entry.module_key} · {entry.status}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => archiveKnowledge.mutate(entry.id)}
                >
                  Archive
                </Button>
              </div>
            ))}
          </div>
        </section>
      )}

      {feature("ai_agents") && (
        <section className="rounded-xl border bg-card p-5">
          <h3 className="font-semibold">AI Agents</h3>
          <p className="text-sm text-muted-foreground">
            Create scoped agents for OneCore modules. Agents can propose CRM activities, support
            ticket actions and existing approval workflows. Approved actions run through the
            dedicated worker with fresh permission checks and audit logging.
          </p>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <input
              value={agentName}
              onChange={(e) => setAgentName(e.target.value)}
              placeholder="Agent name"
              className="h-10 rounded-md border bg-background px-3"
            />
            <input
              value={agentInstructions}
              onChange={(e) => setAgentInstructions(e.target.value)}
              placeholder="Agent instructions (at least 10 characters)"
              className="h-10 rounded-md border bg-background px-3"
            />
            <div className="flex flex-wrap gap-3 text-sm md:col-span-2">
              {[
                ["crm", "CRM"],
                ["support", "Support tickets"],
                ["workflows", "Approval workflows"],
                ["inventory", "Inventory"],
                ["procurement", "Procurement"],
                ["pos", "POS"],
                ["billing", "Billing"],
                ["finance", "Finance"],
                ["hr", "HR"],
                ["documents", "Documents"],
                ["school", "School"],
                ["hospital", "Hospital"],
                ["pharmacy", "Pharmacy"],
                ["laboratory", "Laboratory"],
                ["sacco", "SACCO"],
                ["property", "Property"],
                ["hotel", "Hotel"],
                ["restaurant", "Restaurant"],
                ["industry", "Industry"],
                ["reports", "Reports"],
              ].map(([key, label]) => (
                <label key={key} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={agentModules.includes(key)}
                    onChange={(e) =>
                      setAgentModules((current) =>
                        e.target.checked ? [...current, key] : current.filter((x) => x !== key),
                      )
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>
          <Button
            className="mt-3"
            disabled={
              busy ||
              agentName.length < 2 ||
              agentInstructions.length < 10 ||
              agentModules.length === 0
            }
            onClick={() => createAgent.mutate()}
          >
            Create agent
          </Button>
          <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_2fr_auto]">
            <select
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="h-10 rounded-md border bg-background px-3"
            >
              <option value="">Select an agent</option>
              {agents.data?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} (#{a.id})
                </option>
              ))}
            </select>
            <input
              value={agentTask}
              onChange={(e) => setAgentTask(e.target.value)}
              placeholder="Task to plan"
              className="h-10 rounded-md border bg-background px-3"
            />
            <input
              value={agentContext}
              onChange={(e) => setAgentContext(e.target.value)}
              placeholder="JSON context (CRM contact/lead IDs, ticket details)"
              className="h-10 rounded-md border bg-background px-3"
            />
            <Button
              disabled={busy || !agentId || agentTask.length < 5}
              onClick={() => runAgent.mutate()}
            >
              Generate proposal
            </Button>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            A separate organisation administrator must approve proposals. The Render worker executes
            only allow-listed actions after rechecking organisation membership, subscription, module
            permissions and branch access. Execution results appear below.
          </p>
          <div className="mt-4 space-y-2">
            {agentRuns.data?.map((run) => (
              <div key={run.id} className="rounded-lg border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-sm">
                    {run.agent_name || "AI agent"} · #{run.id}
                  </p>
                  <span className="text-xs text-muted-foreground">
                    {run.status} · {run.execution_status || "not executed"}
                  </span>
                </div>
                <p className="mt-1 text-sm">{run.task}</p>
                {run.execution_error && (
                  <p className="mt-1 text-xs text-destructive">
                    Execution failed: {run.execution_error}
                  </p>
                )}
                <details className="mt-2">
                  <summary className="cursor-pointer text-xs font-medium text-primary">
                    View proposal
                  </summary>
                  <pre className="mt-2 whitespace-pre-wrap text-xs">{run.proposal}</pre>
                </details>
                {run.status === "pending_approval" &&
                  Number(run.created_by) !== Number(me.data?.id) && (
                    <div className="mt-3 flex gap-2">
                      <Button
                        size="sm"
                        disabled={busy}
                        onClick={async () => {
                          try {
                            await apiRequest("/ai-platform/agent-runs/" + run.id + "/approval", {
                              method: "POST",
                              body: {
                                decision: "approve",
                                comment: "Reviewed by organisation administrator",
                              },
                            });
                            toast.success("Agent proposal approved");
                            await refresh();
                          } catch (error) {
                            toast.error(describeApiError(error));
                          }
                        }}
                      >
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={async () => {
                          try {
                            await apiRequest("/ai-platform/agent-runs/" + run.id + "/approval", {
                              method: "POST",
                              body: {
                                decision: "reject",
                                comment: "Reviewed by organisation administrator",
                              },
                            });
                            toast.success("Agent proposal rejected");
                            await refresh();
                          } catch (error) {
                            toast.error(describeApiError(error));
                          }
                        }}
                      >
                        Reject
                      </Button>
                    </div>
                  )}
              </div>
            ))}
          </div>
        </section>
      )}

      {feature("ai_business_intelligence") && (
        <section className="rounded-xl border bg-card p-5">
          <h3 className="font-semibold">Business Intelligence</h3>
          <p className="text-sm text-muted-foreground">
            Analyse report data you are authorised to access.
          </p>
          <input
            value={biQuestion}
            onChange={(e) => setBiQuestion(e.target.value)}
            placeholder="What trends or risks should I identify?"
            className="mt-3 h-10 w-full rounded-md border bg-background px-3"
          />
          <div className="mt-3 flex flex-wrap gap-3 text-sm">
            {[
              ["crm", "CRM"],
              ["inventory", "Inventory"],
              ["pos", "POS"],
              ["procurement", "Procurement"],
              ["reports", "Reports"],
              ["billing", "Billing"],
            ].map(([key, label]) => (
              <label key={key} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={biModules.includes(key)}
                  onChange={(e) =>
                    setBiModules((current) =>
                      e.target.checked ? [...current, key] : current.filter((x) => x !== key),
                    )
                  }
                />
                {label}
              </label>
            ))}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            Connected module records are read only and checked against your role, branch and active
            module subscription.
          </p>
          <textarea
            value={biData}
            onChange={(e) => setBiData(e.target.value)}
            rows={4}
            className="mt-3 w-full rounded-md border bg-background p-3 font-mono text-xs"
            aria-label="Business data in JSON format"
          />
          <Button
            className="mt-3"
            disabled={busy || biQuestion.length < 5}
            onClick={() => analyze.mutate()}
          >
            Analyse data
          </Button>
        </section>
      )}

      {feature("ai_document_intelligence") && (
        <section className="rounded-xl border bg-card p-5">
          <h3 className="font-semibold">Document Intelligence</h3>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <input
              value={documentType}
              onChange={(e) => setDocumentType(e.target.value)}
              placeholder="Document type"
              className="h-10 rounded-md border bg-background px-3"
            />
            <input
              value={documentInstructions}
              onChange={(e) => setDocumentInstructions(e.target.value)}
              placeholder="Instructions for the draft"
              className="h-10 rounded-md border bg-background px-3"
            />
          </div>
          <textarea
            value={documentSource}
            onChange={(e) => setDocumentSource(e.target.value)}
            rows={3}
            placeholder="Optional source text"
            className="mt-3 w-full rounded-md border bg-background p-3"
          />
          <Button
            className="mt-3"
            disabled={busy || documentInstructions.length < 5}
            onClick={() => generateDocument.mutate()}
          >
            Generate draft document
          </Button>
        </section>
      )}

      {feature("ai_customer_support") && (
        <section className="rounded-xl border bg-card p-5">
          <h3 className="font-semibold">Customer Support AI</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Create organisation support tickets, draft AI replies, publish reviewed responses and
            resolve tickets.
          </p>
          <div className="mt-3 grid gap-2">
            <input
              value={ticketSubject}
              onChange={(e) => setTicketSubject(e.target.value)}
              placeholder="New ticket subject"
              className="h-10 w-full rounded-md border bg-background px-3"
            />
            <textarea
              value={ticketMessage}
              onChange={(e) => setTicketMessage(e.target.value)}
              rows={3}
              placeholder="Describe the support issue"
              className="w-full rounded-md border bg-background p-3"
            />
            <Button
              disabled={busy || ticketSubject.trim().length < 4 || ticketMessage.trim().length < 10}
              onClick={() => createSupportTicket.mutate()}
            >
              Create support ticket
            </Button>
          </div>
          <div className="mt-5 space-y-2">
            {supportTickets.data?.map((ticket) => (
              <div key={ticket.ticket_number} className="rounded-lg border p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-sm">{ticket.subject}</p>
                  <span className="text-xs text-muted-foreground">
                    {ticket.status} · {ticket.priority}
                  </span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{ticket.ticket_number}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => draftTicketReply.mutate(ticket.ticket_number)}
                  >
                    Draft AI reply
                  </Button>
                  {ticket.status !== "resolved" && ticket.status !== "closed" && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy}
                      onClick={() => resolveTicket.mutate(ticket.ticket_number)}
                    >
                      Resolve
                    </Button>
                  )}
                  {ticketDrafts[ticket.ticket_number] && (
                    <Button
                      size="sm"
                      disabled={busy}
                      onClick={() =>
                        publishTicketReply.mutate({
                          ticketNumber: ticket.ticket_number,
                          answerId: ticketDrafts[ticket.ticket_number],
                        })
                      }
                    >
                      Publish reviewed AI reply
                    </Button>
                  )}
                </div>
              </div>
            ))}
            {supportTickets.data?.length === 0 && (
              <p className="text-sm text-muted-foreground">No organisation support tickets yet.</p>
            )}
          </div>
          <details className="mt-4">
            <summary className="cursor-pointer text-sm font-medium">
              Ask AI using approved support knowledge
            </summary>
            <input
              value={supportQuestion}
              onChange={(e) => setSupportQuestion(e.target.value)}
              placeholder="Customer question"
              className="mt-3 h-10 w-full rounded-md border bg-background px-3"
            />
            <textarea
              value={supportContext}
              onChange={(e) => setSupportContext(e.target.value)}
              rows={3}
              placeholder="Approved support knowledge base content"
              className="mt-3 w-full rounded-md border bg-background p-3"
            />
            <Button
              className="mt-3"
              disabled={busy || supportQuestion.length < 3}
              onClick={() => answerSupport.mutate()}
            >
              Draft support answer
            </Button>
          </details>
        </section>
      )}

      <KnowledgeBasePanel audience="organization" />

      {output && (
        <section className="rounded-xl border bg-muted/40 p-5">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="font-semibold">AI result</h3>
            <Button variant="outline" size="sm" onClick={() => setOutput("")}>
              Clear
            </Button>
          </div>
          <pre className="whitespace-pre-wrap break-words text-sm">{output}</pre>
        </section>
      )}
    </div>
  );
}
