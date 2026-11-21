import { useEffect, useMemo, useRef, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FileText, Mic, MicOff, Plus, RefreshCw, Send, Sparkles, Trash2, Upload, Volume2, VolumeX, Zap } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { describeApiError, getAccessToken, getActiveBranchId, getActiveOrganizationId } from "@/lib/api";
import { aiApiRequest, aiUpload, aiVoiceSpeak, aiVoiceTranscribe } from "@/lib/ai-api";
import { pageHead } from "@/lib/site";

type CapabilityMap = Record<string, boolean>;
type AiStatus = { configured: boolean; primary_model: string | null; fallback_available: boolean; capabilities: CapabilityMap; languages: string[]; notice?: string | null };
type AiSession = { id: number; title: string; language: string; updated_at?: string | null };
type AiMessage = { id?: number; role: "user" | "assistant"; content: string; model?: string; usage?: { total_tokens?: number } };
type AiUsage = { request_count: number; total_tokens: number };
type AiResult = { session_id: number; answer: string };

const tasks = [["chat", "Ask OneCore AI"], ["summarize", "Summarize"], ["explain", "Explain"], ["analyze", "Analyze text / CSV"], ["draft", "Draft content"], ["code", "Coding help"]] as const;
const languages = [["en", "English"], ["sw", "Kiswahili"], ["fr", "French"], ["ar", "Arabic"], ["so", "Somali"], ["am", "Amharic"], ["ha", "Hausa"], ["yo", "Yoruba"], ["zu", "Zulu"], ["pt", "Portuguese"]];
const capabilityLabels: Array<[string, string]> = [
  ["chat", "AI chat"], ["summarization", "Summarization"], ["text_analysis", "Text analysis"], ["csv_analysis", "CSV analysis"],
  ["multilingual_prompts", "Multilingual prompts"], ["conversation_history", "Conversation history"], ["usage_metering", "Usage metering"],
  ["document_upload", "Document upload"], ["pdf_analysis", "PDF analysis"], ["spreadsheet_upload", "Spreadsheet analysis"],
  ["voice", "Voice / speech"], ["image_generation", "Image generation"], ["image_understanding", "Image understanding"],
  ["agents_and_tool_execution", "Agents / tool execution"], ["human_approved_actions", "Human-approved actions"],
];

export const Route = createFileRoute("/app/ai")({
  head: () => pageHead({ title: "OneCore AI", description: "Organization-aware AI assistant for analysis, writing and document understanding.", path: "/app/ai", noindex: true }),
  component: AiWorkspace,
});

function AiWorkspace() {
  const token = getAccessToken();
  const organizationId = getActiveOrganizationId();
  const client = useQueryClient();
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [prompt, setPrompt] = useState("");
  const [language, setLanguage] = useState("en");
  const [task, setTask] = useState<(typeof tasks)[number][0]>("chat");
  const [file, setFile] = useState<File | null>(null);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [listening, setListening] = useState(false);
  const [voiceOutput, setVoiceOutput] = useState(() => {
    try { return window.localStorage.getItem("onecore-ai-auto-read") === "true"; }
    catch { return false; }
  });
  const [isSpeaking, setIsSpeaking] = useState(false);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const playbackRef = useRef<HTMLAudioElement | null>(null);
  const playbackRequestRef = useRef(0);
  const playbackUrlRef = useRef<string | null>(null);
  const speechRecognitionAvailable = typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
  const startVoiceInput = async () => {
    if (!speechRecognitionAvailable) { toast.error("This device or browser does not support microphone recording."); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      streamRef.current = stream;
      audioChunksRef.current = [];
      const preferred = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];
      const mimeType = preferred.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => { if (event.data.size) audioChunksRef.current.push(event.data); };
      recorder.onerror = () => { toast.error("Microphone recording failed."); setListening(false); };
      recorder.onstop = async () => {
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        setListening(false);
        if (!blob.size) { toast.error("No audio was captured. Please try again."); return; }
        try {
          const result = await aiVoiceTranscribe(blob, language);
          setPrompt((current) => [current.trim(), result.text.trim()].filter(Boolean).join(" "));
          toast.success("Voice transcription completed");
        } catch (error) { toast.error(describeApiError(error)); }
      };
      recorder.start(250);
      setListening(true);
    } catch (error) {
      const denied = error instanceof DOMException && (error.name === "NotAllowedError" || error.name === "PermissionDeniedError");
      toast.error(denied ? "Microphone permission was denied. Enable it in your browser settings." : "Could not access the microphone on this device.");
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };
  const stopVoiceInput = () => { if (recorderRef.current?.state === "recording") recorderRef.current.stop(); };
  const speakText = async (text: string) => {
    const requestId = ++playbackRequestRef.current;
    const previousAudio = playbackRef.current;
    if (previousAudio) {
      previousAudio.onended = null;
      previousAudio.onerror = null;
      previousAudio.pause();
      previousAudio.removeAttribute("src");
      previousAudio.load();
    }
    playbackRef.current = null;
    if (playbackUrlRef.current) URL.revokeObjectURL(playbackUrlRef.current);
    playbackUrlRef.current = null;

    const chunks: string[] = [];
    let remaining = text.trim();
    while (remaining.length > 3500) {
      let splitAt = remaining.lastIndexOf(" ", 3500);
      if (splitAt < 1500) splitAt = 3500;
      chunks.push(remaining.slice(0, splitAt));
      remaining = remaining.slice(splitAt).trimStart();
    }
    if (remaining) chunks.push(remaining);
    if (!chunks.length) { setIsSpeaking(false); return; }

    setIsSpeaking(false);
    const playChunk = async (index: number): Promise<void> => {
      const blob = await aiVoiceSpeak(chunks[index], language);
      if (requestId !== playbackRequestRef.current) return;
      if (!(blob instanceof Blob) || blob.size < 44) {
        throw new Error("OneCore AI returned an empty speech recording. Please try reading this response again.");
      }
      const url = URL.createObjectURL(blob);
      playbackUrlRef.current = url;
      const audio = new Audio();
      audio.preload = "auto";
      audio.src = url;
      playbackRef.current = audio;

      await new Promise<void>((resolve, reject) => {
        let settled = false;
        const finish = () => {
          if (settled) return;
          settled = true;
          resolve();
        };
        audio.onended = finish;
        audio.onerror = () => reject(new Error("Audio playback failed. Tap Read aloud to retry."));
        audio.load();
        void audio.play().then(() => {
          if (requestId === playbackRequestRef.current) setIsSpeaking(true);
        }).catch(reject);
      });

      URL.revokeObjectURL(url);
      if (requestId !== playbackRequestRef.current) return;
      if (playbackUrlRef.current === url) playbackUrlRef.current = null;
      if (index + 1 < chunks.length) {
        await playChunk(index + 1);
      } else {
        playbackRef.current = null;
        setIsSpeaking(false);
      }
    };

    try {
      await playChunk(0);
    } catch (error) {
      if (requestId === playbackRequestRef.current) {
        playbackRef.current = null;
        if (playbackUrlRef.current) URL.revokeObjectURL(playbackUrlRef.current);
        playbackUrlRef.current = null;
        setIsSpeaking(false);
        toast.error(describeApiError(error));
      }
    }
  };
  const stopVoicePlayback = () => { playbackRequestRef.current += 1; playbackRef.current?.pause(); playbackRef.current = null; if (playbackUrlRef.current) URL.revokeObjectURL(playbackUrlRef.current); playbackUrlRef.current = null; setIsSpeaking(false); };
  useEffect(() => { try { window.localStorage.setItem("onecore-ai-auto-read", String(voiceOutput)); } catch { /* Voice preference is optional when storage is unavailable. */ } }, [voiceOutput]);
  useEffect(() => () => { playbackRequestRef.current += 1; if (recorderRef.current?.state === "recording") recorderRef.current.stop(); streamRef.current?.getTracks().forEach((track) => track.stop()); playbackRef.current?.pause(); if (playbackUrlRef.current) URL.revokeObjectURL(playbackUrlRef.current); }, []);
  const status = useQuery({ queryKey: ["ai-status", organizationId], queryFn: () => aiApiRequest<AiStatus>("/ai/status"), enabled: !!token && !!organizationId, retry: false });
  const sessions = useQuery({ queryKey: ["ai-sessions", organizationId], queryFn: () => aiApiRequest<AiSession[]>("/ai/sessions"), enabled: !!token && !!organizationId, retry: false });
  const usage = useQuery({ queryKey: ["ai-usage", organizationId], queryFn: () => aiApiRequest<AiUsage>("/ai/usage"), enabled: !!token && !!organizationId, retry: false });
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
      sessionId !== null ? client.invalidateQueries({ queryKey: ["ai-session", organizationId, sessionId] }) : Promise.resolve(),
    ]);
  };
  const sendMessage = useMutation({
    mutationFn: () => aiApiRequest<AiResult>("/ai/chat", { method: "POST", body: { prompt: prompt.trim(), session_id: sessionId, language, task } }),
    onSuccess: async (result) => {
      setPrompt("");
      setSessionId(result.session_id);
      // Start synthesis immediately: refreshing usage/session lists must not delay speech.
      if (voiceOutput && voiceConfigured) void speakText(result.answer);
      toast.success("OneCore AI response received");
      void refreshAll();
      void client.invalidateQueries({ queryKey: ["ai-session", organizationId, result.session_id] });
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
      const branchId = getActiveBranchId();
      if (branchId) params.set("branch_id", branchId);
      return aiUpload<AiResult>("/ai/analyze-file?" + params.toString(), form);
    },
    onSuccess: async (result) => {
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setSessionId(result.session_id);
      await refreshAll();
      await client.invalidateQueries({ queryKey: ["ai-session", organizationId, result.session_id] });
      toast.success("Document analysis completed");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const removeSession = useMutation({
    mutationFn: (id: number) => aiApiRequest<{ deleted: boolean }>("/ai/sessions/" + id, { method: "DELETE" }),
    onSuccess: async (_, id) => {
      if (sessionId === id) setSessionId(null);
      await refreshAll();
      toast.success("Conversation deleted");
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  if (!token) return <SiteLayout><Section><EmptyNotice title="Sign in required" body="OneCore AI is available to authenticated organization members." action={<Link to="/login" className="text-primary underline">Sign in</Link>} /></Section></SiteLayout>;
  if (!organizationId) return <SiteLayout><Section><EmptyNotice title="Select an organization" body="To use OneCore AI for Nexus Digital, open the workspace organization switcher and select Nexus Digital. OneCore AI will then send the selected organization ID, and the API will verify your active membership before accessing tenant data." action={<Link to="/app" className="text-primary underline">Return to workspace and select Nexus Digital</Link>} /></Section></SiteLayout>;

  const configured = status.data?.configured === true;
  const busy = sendMessage.isPending || analyzeFile.isPending;
  const supportedLanguages = status.data?.languages?.length ? status.data.languages : languages.map(([code]) => code);
  const voiceConfigured = status.data?.capabilities?.voice === true;

  return <SiteLayout>
    <PageHero eyebrow="OneCore Intelligence" title="OneCore AI" intro="Your organization-aware assistant for analysis, writing, explanations, coding support and document analysis.">
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4" /> Back to workspace</Link>
    </PageHero>
    <Section>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm text-muted-foreground"><Sparkles className="size-4 text-primary" /> Provider status and capabilities come from the OneCore API.</div>
          <Button variant="outline" onClick={() => { void refreshAll(); }}><RefreshCw className="mr-2 size-4" /> Refresh status</Button>
        </div>
        {status.isPending ? <div className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Checking AI provider configuration…</div> :
          status.isError ? <div role="alert" className="rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive">{describeApiError(status.error)}</div> :
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Provider" value={configured ? "Connected" : "Not configured"} detail={status.data.primary_model ?? "Administrator configuration required"} />
            <Metric label="Fallback" value={status.data.fallback_available ? "Available" : "Not available"} detail="Provider failover status" />
            <Metric label="Requests" value={usage.data?.request_count?.toLocaleString() ?? "—"} detail="Your recorded requests" />
            <Metric label="Tokens" value={usage.data?.total_tokens?.toLocaleString() ?? "—"} detail="Your recorded token usage" />
          </div>}
        {!status.isError && !status.isPending && !configured && <div className="rounded-xl border bg-muted/40 p-4 text-sm text-muted-foreground">{status.data.notice ?? "AI is disabled until an administrator configures an approved provider. Provider credentials are never entered in this browser."}</div>}

        <div className="grid gap-5 xl:grid-cols-[minmax(220px,0.75fr)_minmax(0,2fr)]">
          <aside className="rounded-xl border bg-card p-4">
            <div className="flex items-center justify-between gap-2"><h2 className="font-semibold">Conversations</h2><Button size="sm" variant="outline" onClick={() => setSessionId(null)}><Plus className="mr-1 size-4" /> New</Button></div>
            {sessions.isPending ? <p className="mt-4 text-sm text-muted-foreground">Loading saved conversations…</p> :
              sessions.isError ? <p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(sessions.error)}</p> :
              sessions.data.length === 0 ? <p className="mt-4 text-sm text-muted-foreground">Your saved conversations will appear here.</p> :
              <ul className="mt-3 max-h-[460px] space-y-1 overflow-y-auto">
                {sessions.data.map((item) => <li key={item.id} className={"flex items-center gap-1 rounded-lg " + (sessionId === item.id ? "bg-muted" : "")}>
                  <button className="min-w-0 flex-1 rounded-md p-2 text-left hover:bg-muted/70" onClick={() => setSessionId(item.id)}>
                    <span className="block truncate text-sm font-medium">{item.title || "New conversation"}</span>
                    <span className="mt-1 block text-xs text-muted-foreground">{item.language.toUpperCase()} · {item.updated_at ? new Date(item.updated_at).toLocaleDateString() : ""}</span>
                  </button>
                  <Button size="icon" variant="ghost" aria-label={"Delete conversation " + item.title} disabled={removeSession.isPending} onClick={() => removeSession.mutate(item.id)}><Trash2 className="size-4" /></Button>
                </li>)}
              </ul>}
          </aside>

          <section className="flex min-h-[560px] flex-col overflow-hidden rounded-xl border bg-card">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b p-4">
              <div><h2 className="font-semibold">{sessionId ? "Saved conversation" : "New conversation"}</h2><p className="text-xs text-muted-foreground">AI responses are advisory. Review important results before acting.</p></div>
              <span className="inline-flex items-center gap-2 text-xs text-muted-foreground"><span className={"size-2 rounded-full " + (configured ? "bg-emerald-500" : "bg-muted-foreground")} /> {configured ? "Provider connected" : "Provider unavailable"}</span>
            </div>
            <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
              {sessionId !== null && conversation.isPending ? <p className="text-sm text-muted-foreground">Loading conversation…</p> :
                conversation.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(conversation.error)}</p> :
                messages.length ? messages.map((message, index) => <article key={message.id ?? index} className={"max-w-[92%] whitespace-pre-wrap break-words rounded-xl p-4 text-sm leading-relaxed " + (message.role === "user" ? "ml-auto bg-primary/10" : "bg-muted/70")}>
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{message.role === "user" ? "You" : "OneCore AI"}</p>
                  <div>{message.content}</div>
                  {message.role === "assistant" && voiceConfigured && <div className="mt-3 flex items-center gap-2 border-t border-border/60 pt-2"><Button type="button" size="sm" variant="ghost" onClick={() => isSpeaking ? stopVoicePlayback() : void speakText(message.content)}><Volume2 className="mr-2 size-4" /> {isSpeaking ? "Stop reading" : "Read response aloud"}</Button></div>}
                  {message.model && <p className="mt-2 text-xs text-muted-foreground">{message.model} · {message.usage?.total_tokens ?? 0} tokens</p>}
                </article>) :
                <div className="mx-auto flex max-w-xl flex-col items-center py-12 text-center">
                  <div className="rounded-2xl bg-primary/10 p-4 text-primary"><Zap className="size-7" /></div>
                  <h3 className="mt-4 text-lg font-semibold">What can I help you work through?</h3>
                  <p className="mt-2 text-sm text-muted-foreground">Ask questions, summarize text, analyze CSV content, draft material or get coding help.</p>
                  <div className="mt-5 grid w-full gap-2 sm:grid-cols-2">
                    {["Summarize the key points in this text…", "Analyze this CSV and identify trends…", "Explain an accounting concept…", "Help design an approval workflow…"].map((example) => <button key={example} className="rounded-lg border p-3 text-left text-xs text-muted-foreground transition-colors hover:bg-muted" onClick={() => setPrompt(example)}>{example}</button>)}
                  </div>
                </div>}
              {busy && <p className="text-sm text-muted-foreground">OneCore AI is thinking…</p>}
            </div>
            <form className="space-y-3 border-t p-4" onSubmit={(event) => { event.preventDefault(); if (configured && prompt.trim() && !busy) sendMessage.mutate(); }}>
              <div className="flex flex-wrap gap-3">
                <label className="grid gap-1 text-xs font-medium text-muted-foreground">Task<select className="h-9 rounded-md border bg-background px-2 text-sm text-foreground" value={task} onChange={(event) => setTask(event.target.value as typeof task)}>{tasks.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                <label className="grid gap-1 text-xs font-medium text-muted-foreground">Language<select className="h-9 rounded-md border bg-background px-2 text-sm text-foreground" value={language} onChange={(event) => setLanguage(event.target.value)}>{languages.filter(([code]) => supportedLanguages.includes(code)).map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button type="button" variant="outline" disabled={!speechRecognitionAvailable || !voiceConfigured || listening} onClick={startVoiceInput}><Mic className="mr-2 size-4" /> {listening ? "Listening…" : "Speak to OneCore"}</Button>
                {listening && <><span role="status" aria-live="polite" className="inline-flex items-center gap-2 text-xs font-medium text-destructive"><span className="size-2 animate-pulse rounded-full bg-destructive" /> Recording · tap Stop listening when finished</span><Button type="button" variant="outline" onClick={stopVoiceInput}><MicOff className="mr-2 size-4" /> Stop listening</Button></>}
                <Button type="button" variant="outline" disabled={!voiceConfigured} onClick={() => setVoiceOutput((value) => !value)}><Volume2 className="mr-2 size-4" /> {voiceOutput ? "Auto-read replies on" : "Auto-read replies off"}</Button>
                {isSpeaking && <Button type="button" variant="outline" onClick={stopVoicePlayback}><VolumeX className="mr-2 size-4" /> Stop reading</Button>}
                {!speechRecognitionAvailable && <span className="text-xs text-muted-foreground">This browser does not support microphone recording.</span>}
                {!voiceConfigured && <span className="text-xs text-muted-foreground">Server voice services are not enabled by the administrator.</span>}
              </div>
              <label className="sr-only" htmlFor="ai-prompt">Message OneCore AI</label>
              <textarea id="ai-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={20000} rows={4} placeholder="Message OneCore AI… Avoid sharing passwords, credentials or sensitive personal data." className="w-full resize-y rounded-lg border bg-background p-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" />
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-muted-foreground">{prompt.length.toLocaleString()} / 20,000 characters · Stored in your organization database</span>
                <Button type="submit" disabled={!configured || busy || !prompt.trim()}><Send className="mr-2 size-4" /> {busy ? "Working…" : "Send message"}</Button>
              </div>
            </form>
          </section>
        </div>

        <section className="rounded-xl border bg-card p-5" aria-labelledby="ai-document-heading">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2"><FileText className="size-5 text-primary" /><h2 id="ai-document-heading" className="font-semibold">Upload and analyze documents</h2></div>
              <p className="mt-1 max-w-2xl text-sm text-muted-foreground">Choose a document and OneCore AI will extract its readable content, analyze it and save the result in your current conversation.</p>
            </div>
            <span className="rounded-full border px-3 py-1 text-xs text-muted-foreground">Maximum 5 MB</span>
          </div>
          <input
            ref={fileInputRef}
            className="sr-only"
            id="ai-document-file"
            type="file"
            accept=".pdf,.xlsx,.csv,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv,text/plain,text/markdown"
            disabled={!configured || busy}
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          <label
            htmlFor="ai-document-file"
            onDragOver={(event) => { event.preventDefault(); if (configured && !busy) setIsDraggingFile(true); }}
            onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setIsDraggingFile(false); }}
            onDrop={(event) => {
              event.preventDefault();
              setIsDraggingFile(false);
              if (!configured || busy) return;
              const dropped = event.dataTransfer.files?.[0];
              if (dropped) setFile(dropped);
            }}
            className={"mt-5 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-5 py-8 text-center transition-colors " + (isDraggingFile ? "border-primary bg-primary/5" : "border-border hover:border-primary/60 hover:bg-muted/40") + ((!configured || busy) ? " cursor-not-allowed opacity-60" : "")}
          >
            <span className="rounded-xl bg-primary/10 p-3 text-primary"><Upload className="size-6" /></span>
            <span className="mt-3 text-sm font-semibold">{isDraggingFile ? "Drop your document here" : "Choose a document or drag it here"}</span>
            <span className="mt-1 text-xs text-muted-foreground">PDF, Excel (.xlsx), CSV, TXT or Markdown (.md)</span>
            <span className="mt-2 text-xs text-muted-foreground">Your document is processed securely by the authenticated OneCore API; it is not stored as a public file.</span>
          </label>
          {file && <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-muted/30 p-3">
            <div className="flex min-w-0 items-center gap-3">
              <FileText className="size-5 shrink-0 text-primary" />
              <div className="min-w-0"><p className="truncate text-sm font-medium">{file.name}</p><p className="text-xs text-muted-foreground">{(file.size / 1024).toFixed(1)} KB · {file.type || "File type detected by extension"}</p></div>
            </div>
            <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => { setFile(null); if (fileInputRef.current) fileInputRef.current.value = ""; }}>Remove</Button>
          </div>}
          {file && file.size > 5 * 1024 * 1024 && <p role="alert" className="mt-2 text-sm text-destructive">This file exceeds the 5 MB limit. Choose a smaller document.</p>}
          {analyzeFile.isError && <p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(analyzeFile.error)}</p>}
          {analyzeFile.isPending && <div className="mt-4 rounded-lg bg-muted/50 p-3" role="status" aria-live="polite"><p className="text-sm font-medium">Uploading and analyzing {file?.name ?? "your document"}…</p><p className="mt-1 text-xs text-muted-foreground">The API is validating and extracting the document before requesting the AI analysis. Please keep this page open.</p><div className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full w-2/3 animate-pulse rounded-full bg-primary" /></div></div>}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-muted-foreground">Supported limits: PDF up to 30 pages; spreadsheets up to 5 sheets and 1,000 rows per sheet; extracted text is bounded for safe analysis.</p>
            <Button type="button" disabled={!configured || !file || busy || file.size === 0 || file.size > 5 * 1024 * 1024} onClick={() => analyzeFile.mutate()}><Upload className="mr-2 size-4" /> {analyzeFile.isPending ? "Analyzing…" : "Upload and analyze"}</Button>
          </div>
          {!configured && <p className="mt-2 text-xs text-muted-foreground">Document analysis becomes available when the OneCore AI provider is connected.</p>}
        </section>

        <section className="rounded-xl border bg-card p-5">
          <h2 className="font-semibold">Capability availability</h2>
          <p className="mt-1 text-sm text-muted-foreground">These capability indicators are returned by the backend, not assumed by the frontend.</p>
          <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {capabilityLabels.map(([key, label]) => <div key={key} className="flex items-center justify-between gap-3 rounded-lg border p-3 text-sm">
              <span>{label}</span><span className={status.data?.capabilities?.[key] ? "font-medium text-emerald-600" : "text-muted-foreground"}>{status.data?.capabilities?.[key] ? "Available" : "Not enabled"}</span>
            </div>)}
          </div>
        </section>
        <p className="text-xs text-muted-foreground">Privacy: conversations are restricted to your account and organization by the OneCore API. AI does not execute business transactions or send external messages. Review important results before acting.</p>
      </div>
    </Section>
  </SiteLayout>;
}

function Metric({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="rounded-xl border bg-card p-4"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-2 break-words text-xl font-semibold">{value}</p><p className="mt-1 text-xs text-muted-foreground">{detail}</p></div>;
}
