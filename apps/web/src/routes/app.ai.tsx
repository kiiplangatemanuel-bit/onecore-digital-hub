import { useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  FileText,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
  Upload,
  Zap,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { describeApiError, getAccessToken, getActiveOrganizationId } from "@/lib/api";
import { aiApiRequest, aiUpload } from "@/lib/ai-api";
import { pageHead } from "@/lib/site";
import { isPlatformHostname } from "@/lib/tenant-branding";
import { OneCoreAiPlatformPanel } from "@/components/workspace/OneCoreAiPlatformPanel";

type CapabilityMap = Record<string, boolean>;
type AiStatus = {
  configured: boolean;
  primary_model: string | null;
  fallback_available: boolean;
  capabilities: CapabilityMap;
  languages: string[];
  notice?: string | null;
};
type AiSession = { id: number; title: string; language: string; updated_at?: string | null };
type AiMessage = {
  id?: number;
  role: "user" | "assistant";
  content: string;
  model?: string;
  usage?: { total_tokens?: number };
};
type AiUsage = { request_count: number; total_tokens: number };
type AiResult = { session_id: number; answer: string };

const tasks = [
  ["chat", "Ask AI Assistant"],
  ["summarize", "Summarize"],
  ["explain", "Explain"],
  ["analyze", "Analyze text / CSV"],
  ["draft", "Draft content"],
  ["code", "Coding help"],
] as const;
const languages = [
  ["en", "English"],
  ["sw", "Kiswahili"],
  ["fr", "French"],
  ["ar", "Arabic"],
  ["so", "Somali"],
  ["am", "Amharic"],
  ["ha", "Hausa"],
  ["yo", "Yoruba"],
  ["zu", "Zulu"],
  ["pt", "Portuguese"],
];
const capabilityLabels: Array<[string, string]> = [
  ["chat", "AI chat"],
  ["summarization", "Summarization"],
  ["text_analysis", "Text analysis"],
  ["csv_analysis", "CSV analysis"],
  ["multilingual_prompts", "Multilingual prompts"],
  ["conversation_history", "Conversation history"],
  ["usage_metering", "Usage metering"],
  ["document_upload", "Document upload"],
  ["pdf_analysis", "PDF analysis"],
  ["spreadsheet_upload", "Spreadsheet analysis"],
  ["voice", "Voice / speech"],
  ["image_generation", "Image generation"],
  ["image_understanding", "Image understanding"],
  ["agents_and_tool_execution", "Agents / tool execution"],
  ["human_approved_actions", "Human-approved actions"],
];

export const Route = createFileRoute("/app/ai")({
  head: () =>
    pageHead({
      title: "AI tools",
      description: "Shared AI assistance embedded across eligible organisation modules.",
      path: "/app/ai",
      noindex: true,
    }),
  component: AiWorkspace,
});

function AiWorkspace() {
  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const client = useQueryClient();
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [prompt, setPrompt] = useState("");
  const [language, setLanguage] = useState("en");
  const [task, setTask] = useState<(typeof tasks)[number][0]>("chat");
  const [file, setFile] = useState<File | null>(null);
  const status = useQuery({
    queryKey: ["ai-status", organizationId],
    queryFn: () => aiApiRequest<AiStatus>("/ai/status"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const sessions = useQuery({
    queryKey: ["ai-sessions", organizationId],
    queryFn: () => aiApiRequest<AiSession[]>("/ai/sessions"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const usage = useQuery({
    queryKey: ["ai-usage", organizationId],
    queryFn: () => aiApiRequest<AiUsage>("/ai/usage"),
    enabled: !!token && !!organizationId,
    retry: false,
  });
  const conversation = useQuery({
    queryKey: ["ai-session", organizationId, sessionId],
    queryFn: () => aiApiRequest<{ messages: AiMessage[] }>("/ai/sessions/" + sessionId),
    enabled: !!token && !!organizationId && sessionId !== null,
    retry: false,
  });
  const messages = useMemo(() => conversation.data?.messages ?? [], [conversation.data]);
  const refreshAll = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["ai-status"] }),
      client.invalidateQueries({ queryKey: ["ai-sessions"] }),
      client.invalidateQueries({ queryKey: ["ai-usage"] }),
      sessionId !== null
        ? client.invalidateQueries({ queryKey: ["ai-session", organizationId, sessionId] })
        : Promise.resolve(),
    ]);
  };
  const sendMessage = useMutation({
    mutationFn: () =>
      aiApiRequest<AiResult>("/ai/chat", {
        method: "POST",
        body: { prompt: prompt.trim(), session_id: sessionId, language, task },
      }),
    onSuccess: async (result) => {
      setPrompt("");
      setSessionId(result.session_id);
      await refreshAll();
      await client.invalidateQueries({
        queryKey: ["ai-session", organizationId, result.session_id],
      });
      toast.success("AI Assistant response received");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const analyzeFile = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Choose a file first.");
      const form = new FormData();
      form.append("file", file);
      const params = new URLSearchParams({ language });
      if (sessionId !== null) params.set("session_id", String(sessionId));
      return aiUpload<AiResult>("/ai/analyze-file?" + params.toString(), form);
    },
    onSuccess: async (result) => {
      setFile(null);
      setSessionId(result.session_id);
      await refreshAll();
      await client.invalidateQueries({
        queryKey: ["ai-session", organizationId, result.session_id],
      });
      toast.success("Document analysis completed");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const removeSession = useMutation({
    mutationFn: (id: number) =>
      aiApiRequest<{ deleted: boolean }>("/ai/sessions/" + id, { method: "DELETE" }),
    onSuccess: async (_, id) => {
      if (sessionId === id) setSessionId(null);
      await refreshAll();
      toast.success("Conversation deleted");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  if (!token)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Sign in required"
            body="AI Assistant is available to authenticated organization members."
            action={
              <Link to="/login" className="text-primary underline">
                Sign in
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  if (!organizationId)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Select an organization"
            body="Your workspace organisation is selected automatically from your verified domain. If you are not using a custom domain, return to the workspace and select an organisation before continuing."
            action={
              <Link to="/app" className="text-primary underline">
                Return to workspace
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );

  const configured = status.data?.configured === true;
  const busy = sendMessage.isPending || analyzeFile.isPending;
  const supportedLanguages = status.data?.languages?.length
    ? status.data.languages
    : languages.map(([code]) => code);

  return (
    <SiteLayout>
      <PageHero
        eyebrow="Shared platform capability"
        title="AI tools"
        intro="AI Assistant is integrated across eligible business modules and your organisation's operations. This workspace provides a shared assistant; it is not a separately subscribed product or module."
      >
        <Link
          to="/app"
          className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"
        >
          <ArrowLeft className="size-4" /> Back to workspace
        </Link>
      </PageHero>
      {!tenantHost ? (
        <Section>
          <OneCoreAiPlatformPanel />
        </Section>
      ) : null}
      <Section>
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Sparkles className="size-4 text-primary" /> Provider status and capabilities come
              from the configured AI service.
            </div>
            <Button
              variant="outline"
              onClick={() => {
                void refreshAll();
              }}
            >
              <RefreshCw className="mr-2 size-4" /> Refresh status
            </Button>
          </div>
          {status.isPending ? (
            <div className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
              Checking AI provider configuration…
            </div>
          ) : status.isError ? (
            <div
              role="alert"
              className="rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive"
            >
              {describeApiError(status.error)}
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Metric
                label="Provider"
                value={configured ? "Connected" : "Not configured"}
                detail={status.data.primary_model ?? "Administrator configuration required"}
              />
              <Metric
                label="Fallback"
                value={status.data.fallback_available ? "Available" : "Not available"}
                detail="Provider failover status"
              />
              <Metric
                label="Requests"
                value={usage.data?.request_count?.toLocaleString() ?? "—"}
                detail="Your recorded requests"
              />
              <Metric
                label="Tokens"
                value={usage.data?.total_tokens?.toLocaleString() ?? "—"}
                detail="Your recorded token usage"
              />
            </div>
          )}
          {!status.isError && !status.isPending && !configured && (
            <div className="rounded-xl border bg-muted/40 p-4 text-sm text-muted-foreground">
              {status.data.notice ??
                "AI is disabled until an administrator configures an approved provider. Provider credentials are never entered in this browser."}
            </div>
          )}

          <div className="grid gap-5 xl:grid-cols-[minmax(220px,0.75fr)_minmax(0,2fr)]">
            <aside className="rounded-xl border bg-card p-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-semibold">Conversations</h2>
                <Button size="sm" variant="outline" onClick={() => setSessionId(null)}>
                  <Plus className="mr-1 size-4" /> New
                </Button>
              </div>
              {sessions.isPending ? (
                <p className="mt-4 text-sm text-muted-foreground">Loading saved conversations…</p>
              ) : sessions.isError ? (
                <p role="alert" className="mt-4 text-sm text-destructive">
                  {describeApiError(sessions.error)}
                </p>
              ) : sessions.data.length === 0 ? (
                <p className="mt-4 text-sm text-muted-foreground">
                  Your saved conversations will appear here.
                </p>
              ) : (
                <ul className="mt-3 max-h-[460px] space-y-1 overflow-y-auto">
                  {sessions.data.map((item) => (
                    <li
                      key={item.id}
                      className={
                        "flex items-center gap-1 rounded-lg " +
                        (sessionId === item.id ? "bg-muted" : "")
                      }
                    >
                      <button
                        className="min-w-0 flex-1 rounded-md p-2 text-left hover:bg-muted/70"
                        onClick={() => setSessionId(item.id)}
                      >
                        <span className="block truncate text-sm font-medium">
                          {item.title || "New conversation"}
                        </span>
                        <span className="mt-1 block text-xs text-muted-foreground">
                          {item.language.toUpperCase()} ·{" "}
                          {item.updated_at ? new Date(item.updated_at).toLocaleDateString() : ""}
                        </span>
                      </button>
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={"Delete conversation " + item.title}
                        disabled={removeSession.isPending}
                        onClick={() => removeSession.mutate(item.id)}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </aside>

            <section className="flex min-h-[560px] flex-col overflow-hidden rounded-xl border bg-card">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b p-4">
                <div>
                  <h2 className="font-semibold">
                    {sessionId ? "Saved conversation" : "New conversation"}
                  </h2>
                  <p className="text-xs text-muted-foreground">
                    AI responses are advisory. Review important results before acting.
                  </p>
                </div>
                <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
                  <span
                    className={
                      "size-2 rounded-full " +
                      (configured ? "bg-emerald-500" : "bg-muted-foreground")
                    }
                  />{" "}
                  {configured ? "Provider connected" : "Provider unavailable"}
                </span>
              </div>
              <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
                {sessionId !== null && conversation.isPending ? (
                  <p className="text-sm text-muted-foreground">Loading conversation…</p>
                ) : conversation.isError ? (
                  <p role="alert" className="text-sm text-destructive">
                    {describeApiError(conversation.error)}
                  </p>
                ) : messages.length ? (
                  messages.map((message, index) => (
                    <article
                      key={message.id ?? index}
                      className={
                        "max-w-[92%] whitespace-pre-wrap break-words rounded-xl p-4 text-sm leading-relaxed " +
                        (message.role === "user" ? "ml-auto bg-primary/10" : "bg-muted/70")
                      }
                    >
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        {message.role === "user" ? "You" : "AI tools"}
                      </p>
                      {message.content}
                      {message.model && (
                        <p className="mt-2 text-xs text-muted-foreground">
                          {message.model} · {message.usage?.total_tokens ?? 0} tokens
                        </p>
                      )}
                    </article>
                  ))
                ) : (
                  <div className="mx-auto flex max-w-xl flex-col items-center py-12 text-center">
                    <div className="rounded-2xl bg-primary/10 p-4 text-primary">
                      <Zap className="size-7" />
                    </div>
                    <h3 className="mt-4 text-lg font-semibold">
                      What can I help you work through?
                    </h3>
                    <p className="mt-2 text-sm text-muted-foreground">
                      Ask questions, summarize text, analyze CSV content, draft material or get
                      coding help.
                    </p>
                    <div className="mt-5 grid w-full gap-2 sm:grid-cols-2">
                      {[
                        "Summarize the key points in this text…",
                        "Analyze this CSV and identify trends…",
                        "Explain an accounting concept…",
                        "Help design an approval workflow…",
                      ].map((example) => (
                        <button
                          key={example}
                          className="rounded-lg border p-3 text-left text-xs text-muted-foreground transition-colors hover:bg-muted"
                          onClick={() => setPrompt(example)}
                        >
                          {example}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {busy && <p className="text-sm text-muted-foreground">AI Assistant is thinking…</p>}
              </div>
              <form
                className="space-y-3 border-t p-4"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (configured && prompt.trim() && !busy) sendMessage.mutate();
                }}
              >
                <div className="flex flex-wrap gap-3">
                  <label className="grid gap-1 text-xs font-medium text-muted-foreground">
                    Task
                    <select
                      className="h-9 rounded-md border bg-background px-2 text-sm text-foreground"
                      value={task}
                      onChange={(event) => setTask(event.target.value as typeof task)}
                    >
                      {tasks.map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="grid gap-1 text-xs font-medium text-muted-foreground">
                    Language
                    <select
                      className="h-9 rounded-md border bg-background px-2 text-sm text-foreground"
                      value={language}
                      onChange={(event) => setLanguage(event.target.value)}
                    >
                      {languages
                        .filter(([code]) => supportedLanguages.includes(code))
                        .map(([code, label]) => (
                          <option key={code} value={code}>
                            {label}
                          </option>
                        ))}
                    </select>
                  </label>
                </div>
                <label className="sr-only" htmlFor="ai-prompt">
                  Message AI Assistant
                </label>
                <textarea
                  id="ai-prompt"
                  value={prompt}
                  onChange={(event) => setPrompt(event.target.value)}
                  maxLength={20000}
                  rows={4}
                  placeholder="Message your AI assistant… Avoid sharing passwords, credentials or sensitive personal data."
                  className="w-full resize-y rounded-lg border bg-background p-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span className="text-xs text-muted-foreground">
                    {prompt.length.toLocaleString()} / 20,000 characters · Stored in your
                    organization database
                  </span>
                  <Button type="submit" disabled={!configured || busy || !prompt.trim()}>
                    <Send className="mr-2 size-4" /> {busy ? "Working…" : "Send message"}
                  </Button>
                </div>
              </form>
            </section>
          </div>

          <section className="rounded-xl border bg-card p-5">
            <div className="flex items-center gap-2">
              <FileText className="size-5 text-primary" />
              <h2 className="font-semibold">Document analysis</h2>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              Upload a PDF, Excel workbook, CSV, text or Markdown file. The API validates and
              extracts bounded text before analysis (maximum 5 MB).
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <input
                aria-label="Choose document for AI analysis"
                type="file"
                accept=".pdf,.xlsx,.csv,.txt,.md,application/pdf,text/csv,text/plain"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
              <Button
                variant="outline"
                disabled={!configured || !file || busy || file.size > 5 * 1024 * 1024}
                onClick={() => analyzeFile.mutate()}
              >
                <Upload className="mr-2 size-4" /> Analyze file
              </Button>
              {file && (
                <span className="text-xs text-muted-foreground">
                  {file.name} · {(file.size / 1024).toFixed(0)} KB
                </span>
              )}
            </div>
            {file && file.size > 5 * 1024 * 1024 && (
              <p role="alert" className="mt-2 text-sm text-destructive">
                The selected file exceeds the 5 MB limit.
              </p>
            )}
          </section>

          <section className="rounded-xl border bg-card p-5">
            <h2 className="font-semibold">Capability availability</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              These capability indicators are returned by the backend, not assumed by the frontend.
            </p>
            <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {capabilityLabels.map(([key, label]) => (
                <div
                  key={key}
                  className="flex items-center justify-between gap-3 rounded-lg border p-3 text-sm"
                >
                  <span>{label}</span>
                  <span
                    className={
                      status.data?.capabilities?.[key]
                        ? "font-medium text-emerald-600"
                        : "text-muted-foreground"
                    }
                  >
                    {status.data?.capabilities?.[key] ? "Available" : "Not enabled"}
                  </span>
                </div>
              ))}
            </div>
          </section>
          <p className="text-xs text-muted-foreground">
            Privacy: conversations are restricted to your account and organisation by the platform
            service. AI does not execute business transactions or send external messages. Review
            important results before acting.
          </p>
        </div>
      </Section>
    </SiteLayout>
  );
}

function Metric({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-2 break-words text-xl font-semibold">{value}</p>
      <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}
