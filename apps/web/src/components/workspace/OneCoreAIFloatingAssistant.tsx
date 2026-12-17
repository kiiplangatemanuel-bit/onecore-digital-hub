import { useEffect, useState } from "react";
import { Link, useLocation } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, MessageCircle, Minimize2, Send, Sparkles, X } from "lucide-react";
import {
  apiRequest,
  publicApiRequest,
  describeApiError,
  getAccessToken,
  getActiveBranchId,
  getActiveOrganizationId,
  api,
} from "@/lib/api";
import { isPlatformHostname } from "@/lib/tenant-branding";

type AiStatus = { configured: boolean; notice?: string | null; primary_model?: string | null };
type AdminOverview = { provider_configured: boolean };
type ChatResult = { session_id?: number; answer: string };
type ChatMessage = { role: "user" | "assistant"; content: string };

export function resolveOneCoreAiSurface(
  pathname: string,
  authenticated: boolean,
  platformRole?: string,
): "hidden" | "public" | "organization" | "platform-admin" {
  const authRoute = pathname
    .split("/")
    .some((segment) =>
      ["login", "register", "verify-email", "forgot-password", "reset-password", "mfa"].includes(
        segment,
      ),
    );
  if (authRoute) return "hidden";

  const adminRoute =
    pathname.startsWith("/superadmin") ||
    pathname.startsWith("/admin") ||
    pathname.startsWith("/administrator");
  if (adminRoute) {
    return authenticated && platformRole === "root_superadmin" ? "platform-admin" : "hidden";
  }

  const inWorkspace = pathname === "/app" || pathname.startsWith("/app/");
  if (inWorkspace) return authenticated ? "organization" : "hidden";
  return "public";
}

export function OneCoreAIFloatingAssistant() {
  const pathname = useLocation({ select: (location) => location.pathname });
  const [authenticated, setAuthenticated] = useState(false);
  const [open, setOpen] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const organizationId = getActiveOrganizationId();
  const adminRoute =
    pathname.startsWith("/superadmin") ||
    pathname.startsWith("/admin") ||
    pathname.startsWith("/administrator");
  const authRoute = pathname
    .split("/")
    .some((segment) =>
      ["login", "register", "verify-email", "forgot-password", "reset-password", "mfa"].includes(
        segment,
      ),
    );
  const adminIdentity = useQuery({
    queryKey: ["onecore-ai-admin-identity"],
    queryFn: api.me,
    enabled: adminRoute && !authRoute && Boolean(getAccessToken()),
    retry: false,
    staleTime: 30_000,
  });

  useEffect(() => {
    setAuthenticated(Boolean(getAccessToken()));
  }, [pathname]);

  const hostname = typeof window === "undefined" ? "" : window.location.hostname.toLowerCase();
  const tenantHost = !!hostname && !isPlatformHostname(hostname);
  const surface = tenantHost
    ? "hidden"
    : resolveOneCoreAiSurface(pathname, authenticated, adminIdentity.data?.platform_role);
  const adminMode = surface === "platform-admin";
  const publicMode = surface === "public";
  const visible = surface !== "hidden";

  const status = useQuery({
    queryKey: [
      "onecore-ai-floating-status",
      adminMode ? "platform-admin" : publicMode ? "public" : organizationId,
    ],
    queryFn: async () => {
      if (publicMode) return publicApiRequest<AiStatus>("/ai/public/status");
      if (adminMode) {
        const overview = await apiRequest<AdminOverview>("/ai-platform/admin/overview");
        return { configured: overview.provider_configured };
      }
      return apiRequest<AiStatus>("/ai/status");
    },
    enabled: visible,
    retry: false,
    staleTime: 60_000,
  });

  const send = useMutation({
    mutationFn: () =>
      adminMode
        ? apiRequest<ChatResult>("/ai-platform/admin/assistant", {
            method: "POST",
            body: { question: prompt.trim() },
          })
        : publicMode
          ? publicApiRequest<ChatResult>("/ai/public/chat", {
              method: "POST",
              body: { prompt: prompt.trim(), language: "en" },
            })
          : apiRequest<ChatResult>("/ai/chat", {
              method: "POST",
              body: {
                prompt: prompt.trim(),
                session_id: sessionId,
                language: "en",
                task: "chat",
                branch_id: getActiveBranchId(),
              },
            }),
    onSuccess: (result) => {
      setMessages((current) => [
        ...current,
        { role: "user", content: prompt.trim() },
        { role: "assistant", content: result.answer },
      ]);
      if (typeof result.session_id === "number") setSessionId(result.session_id);
      setPrompt("");
      setError(null);
    },
    onError: (reason) => setError(describeApiError(reason)),
  });

  if (!visible) return null;

  const configured = status.data?.configured === true;
  const busy = send.isPending;
  const examples = adminMode
    ? [
        "Summarise platform health",
        "What AI jobs need attention?",
        "Explain current platform anomalies",
      ]
    : publicMode
      ? [
          "What does OneCore offer?",
          "How do I create an organisation account?",
          "How can I contact support?",
        ]
      : ["Summarise my task list", "Explain an approval workflow", "Help me understand a report"];

  return (
    <div className="fixed bottom-4 right-4 z-[80] flex flex-col items-end gap-3 sm:bottom-6 sm:right-6">
      {open && (
        <section
          aria-label="OneCore AI assistant"
          className="flex h-[min(620px,calc(100dvh-110px))] w-[min(390px,calc(100vw-24px))] flex-col overflow-hidden rounded-2xl border border-border bg-background shadow-2xl"
        >
          <header className="flex items-center justify-between gap-3 bg-primary px-4 py-3 text-primary-foreground">
            <div className="flex min-w-0 items-center gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary-foreground/15">
                <Sparkles className="size-5" />
              </span>
              <div className="min-w-0">
                <p className="font-semibold">OneCore AI</p>
                <p className="truncate text-xs text-primary-foreground/75">
                  {adminMode
                    ? "Platform administration assistant"
                    : publicMode
                      ? "Public website assistant"
                      : "Your organisation assistant"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label="Minimize OneCore AI"
                onClick={() => setOpen(false)}
                className="rounded-lg p-2 transition hover:bg-primary-foreground/15"
              >
                <Minimize2 className="size-4" />
              </button>
              <button
                type="button"
                aria-label="Close OneCore AI"
                onClick={() => setOpen(false)}
                className="rounded-lg p-2 transition hover:bg-primary-foreground/15"
              >
                <X className="size-4" />
              </button>
            </div>
          </header>

          <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
            {status.isPending && (
              <p className="text-sm text-muted-foreground">Connecting to OneCore AI…</p>
            )}
            {status.isError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive"
              >
                {describeApiError(status.error)}
              </p>
            )}
            {!status.isPending && !status.isError && !configured && (
              <div className="rounded-xl border bg-muted/40 p-4">
                <p className="font-medium">AI is temporarily unavailable</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  {status.data?.notice ?? "Please contact OneCore support or try again later."}
                </p>
              </div>
            )}
            {messages.length === 0 && configured && (
              <div className="rounded-xl bg-muted/50 p-4">
                <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
                  <Bot className="size-4 text-primary" /> Hello, I’m OneCore AI
                </div>
                <p className="text-sm text-muted-foreground">
                  {adminMode
                    ? "I can explain authorised aggregate platform metrics and operational anomalies. I cannot change platform configuration or access private tenant content."
                    : publicMode
                      ? "I can help visitors learn about OneCore services, account setup and support. I cannot access private customer or organisation records."
                      : "Ask about your OneCore workspace, get help understanding workflows, draft content or analyse information."}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {examples.map((example) => (
                    <button
                      key={example}
                      type="button"
                      onClick={() => setPrompt(example)}
                      className="rounded-full border bg-background px-3 py-1.5 text-left text-xs hover:bg-accent"
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((message, index) => (
              <article
                key={index}
                className={
                  "max-w-[92%] whitespace-pre-wrap break-words rounded-2xl px-3 py-2.5 text-sm leading-relaxed " +
                  (message.role === "user"
                    ? "ml-auto bg-primary text-primary-foreground"
                    : "bg-muted")
                }
              >
                <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide opacity-70">
                  {message.role === "user" ? "You" : "OneCore AI"}
                </p>
                {message.content}
              </article>
            ))}
            {busy && <p className="text-xs text-muted-foreground">OneCore AI is thinking…</p>}
            {error && (
              <p role="alert" className="rounded-lg bg-destructive/5 p-2 text-xs text-destructive">
                {error}
              </p>
            )}
          </div>

          <form
            className="border-t p-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (configured && prompt.trim() && !busy) send.mutate();
            }}
          >
            <label htmlFor="onecore-ai-floating-prompt" className="sr-only">
              Message OneCore AI
            </label>
            <textarea
              id="onecore-ai-floating-prompt"
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  if (configured && prompt.trim() && !busy) send.mutate();
                }
              }}
              rows={2}
              maxLength={adminMode ? 2000 : publicMode ? 4000 : 20000}
              placeholder="Ask OneCore AI…"
              className="max-h-32 min-h-14 w-full resize-y rounded-xl border bg-background px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <div className="mt-2 flex items-center justify-between gap-2">
              {adminMode ? (
                <Link
                  to="/admin"
                  className="text-xs font-medium text-primary underline underline-offset-2"
                >
                  Platform administration
                </Link>
              ) : publicMode ? (
                <Link
                  to="/support"
                  className="text-xs font-medium text-primary underline underline-offset-2"
                >
                  Contact support
                </Link>
              ) : (
                <Link
                  to="/app/ai"
                  className="text-xs font-medium text-primary underline underline-offset-2"
                >
                  Open full AI workspace
                </Link>
              )}
              <button
                type="submit"
                disabled={!configured || busy || !prompt.trim()}
                className="inline-flex items-center gap-2 rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Send className="size-3.5" /> {busy ? "Sending…" : "Send"}
              </button>
            </div>
            <p className="mt-2 text-[10px] leading-relaxed text-muted-foreground">
              {publicMode
                ? "Public assistant: no access to accounts, private tickets or organisation data. Never share passwords, OTPs or payment details."
                : "AI is advisory. Do not share passwords, credentials, payment-card details or sensitive personal information. Business changes still require authorised OneCore workflows."}
            </p>
          </form>
        </section>
      )}

      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? "Close OneCore AI assistant" : "Open OneCore AI assistant"}
        aria-expanded={open}
        className="group flex items-center gap-2 rounded-full bg-primary px-4 py-3 text-primary-foreground shadow-xl ring-1 ring-primary/20 transition hover:-translate-y-0.5 hover:shadow-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      >
        <span className="relative flex size-6 items-center justify-center">
          {open ? <X className="size-5" /> : <MessageCircle className="size-5" />}
          {!open && (
            <span className="absolute -right-1 -top-1 size-2.5 rounded-full border-2 border-primary bg-emerald-400" />
          )}
        </span>
        <span className="text-sm font-semibold">Ask OneCore AI</span>
      </button>
    </div>
  );
}
