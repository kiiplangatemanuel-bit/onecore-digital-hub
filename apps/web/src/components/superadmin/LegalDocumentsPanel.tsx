import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  FileClock,
  FilePlus2,
  Eye,
  Pencil,
  Globe,
  GlobeLock,
  History,
  Save,
  X,
  Download,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiDownloadAsset, apiRequest, describeApiError } from "@/lib/api";
import { CompanySignatureSettings } from "@/components/superadmin/CompanySignatureSettings";
import { toast } from "sonner";

type LegalDocument = {
  id: number;
  document_key: string;
  document_type: string;
  title: string;
  slug: string;
  summary: string;
  body: string;
  version: number;
  status: "draft" | "approved" | "published" | "superseded" | "unpublished" | string;
  effective_at?: string | null;
  created_at: string;
  updated_at: string;
  approved_by_user_id?: number | null;
  approved_at?: string | null;
  published_at?: string | null;
  published_version?: LegalDocument | null;
};

const TYPES = [
  { value: "terms", label: "Terms & Conditions", slug: "terms" },
  { value: "privacy", label: "Privacy Policy", slug: "privacy" },
  { value: "cookies", label: "Cookie Policy", slug: "cookies" },
  { value: "refund", label: "Refund & Cancellation Policy", slug: "refund-policy" },
  { value: "dpa", label: "Data Processing Agreement", slug: "data-processing-agreement" },
  { value: "contract", label: "Contract", slug: "contract" },
  { value: "agreement", label: "Agreement", slug: "agreement" },
  { value: "notice", label: "Official Notice", slug: "notice" },
  { value: "policy", label: "Company Policy", slug: "company-policy" },
  { value: "master_plan", label: "Company Master Plan", slug: "master-plan" },
] as const;

const emptyForm = {
  document_type: "terms",
  title: "",
  slug: "terms",
  summary: "",
  body: "",
  content_font: "Helvetica",
  content_font_size: "9.5",
  effective_at: "",
};

function statusClass(status: string) {
  if (status === "published") return "border-emerald-500/30 bg-emerald-500/10 text-emerald-700";
  if (status === "approved") return "border-sky-500/30 bg-sky-500/10 text-sky-700";
  if (status === "draft") return "border-amber-500/30 bg-amber-500/10 text-amber-700";
  return "border-border bg-muted text-muted-foreground";
}

export function LegalDocumentsPanel({ isRootSuperadmin }: { isRootSuperadmin: boolean }) {
  const client = useQueryClient();
  const [form, setForm] = useState(emptyForm);
  const [editing, setEditing] = useState<LegalDocument | null>(null);
  const [preview, setPreview] = useState(false);
  const [historyFor, setHistoryFor] = useState<LegalDocument | null>(null);
  const [reason, setReason] = useState("Published by authorised OneCore executive");
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const documents = useQuery({
    queryKey: ["superadmin-legal-documents"],
    queryFn: () => apiRequest<LegalDocument[]>("/admin/legal-documents"),
    retry: false,
  });
  const versions = useQuery({
    queryKey: ["superadmin-legal-document-versions", historyFor?.document_key],
    queryFn: () =>
      apiRequest<LegalDocument[]>(
        `/admin/legal-documents/${encodeURIComponent(historyFor!.document_key)}/versions`,
      ),
    enabled: !!historyFor,
    retry: false,
  });

  const ordered = useMemo(
    () => [...(documents.data ?? [])].sort((a, b) => a.title.localeCompare(b.title)),
    [documents.data],
  );
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["superadmin-legal-documents"] });
    if (historyFor)
      void client.invalidateQueries({
        queryKey: ["superadmin-legal-document-versions", historyFor.document_key],
      });
  };

  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        document_type: form.document_type,
        title: form.title.trim(),
        slug: form.slug.trim(),
        summary: form.summary.trim(),
        body: form.body,
        content_font: form.content_font,
        content_font_size: Number(form.content_font_size),
        effective_at: form.effective_at ? new Date(form.effective_at).toISOString() : null,
      };
      return editing
        ? apiRequest<LegalDocument>(
            `/admin/legal-documents/${encodeURIComponent(editing.document_key)}`,
            { method: "PATCH", body: payload },
          )
        : apiRequest<LegalDocument>("/admin/legal-documents", { method: "POST", body: payload });
    },
    onSuccess: (saved) => {
      toast.success(editing ? `Saved version ${saved.version}` : "Legal document draft created");
      setEditing(saved);
      setForm({
        document_type: saved.document_type,
        title: saved.title,
        slug: saved.slug,
        summary: saved.summary ?? "",
        body: saved.body,
        content_font: saved.content_font ?? "Helvetica",
        content_font_size: String(saved.content_font_size ?? 9.5),
        effective_at: saved.effective_at ? saved.effective_at.slice(0, 16) : "",
      });
      setPreview(false);
      refresh();
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  async function action(document: LegalDocument, name: "approve" | "publish" | "unpublish") {
    if (reason.trim().length < 3) {
      toast.error("Enter a reason of at least three characters.");
      return;
    }
    const endpoint = name === "unpublish" ? "unpublish" : name;
    setBusyAction(`${document.id}:${name}`);
    try {
      const result = await apiRequest<LegalDocument>(
        `/admin/legal-documents/${document.id}/${endpoint}`,
        {
          method: "POST",
          ...(name === "approve"
            ? { body: { reason: reason.trim() } }
            : { body: { reason: reason.trim() } }),
        },
      );
      toast.success(
        name === "approve"
          ? "Document version approved"
          : name === "publish"
            ? "Legal document published"
            : "Legal document unpublished",
      );
      refresh();
      if (editing?.id === result.id) setEditing(result);
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusyAction(null);
    }
  }

  async function downloadPdf(document: LegalDocument) {
    const blob = await apiDownloadAsset(`/admin/legal-documents/${document.id}/pdf`);
    const url = URL.createObjectURL(blob);
    const anchor = window.document.createElement("a");
    anchor.href = url;
    anchor.download = `onecore-${document.slug}-v${document.version}.pdf`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  function startNew() {
    setEditing(null);
    setForm(emptyForm);
    setPreview(false);
  }

  function startEdit(document: LegalDocument) {
    setEditing(document);
    setForm({
      document_type: document.document_type,
      title: document.title,
      slug: document.slug,
      summary: document.summary ?? "",
      body: document.body,
      content_font: document.content_font ?? "Helvetica",
      content_font_size: String(document.content_font_size ?? 9.5),
      effective_at: document.effective_at ? document.effective_at.slice(0, 16) : "",
    });
    setPreview(false);
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border bg-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <FileClock className="size-5 text-primary" />
              <h2 className="text-lg font-semibold">Legal & Compliance</h2>
            </div>
            <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
              Create, edit, preview and publish OneCore contracts, agreements, policies, notices and master plans. The CEO and Superadmin can publish official documents directly. Superadmin alone controls platform configuration and CEO signature settings.
            </p>
          </div>
          <Button onClick={startNew}>
            <FilePlus2 className="mr-2 size-4" />
            New document
          </Button>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Managed documents</p>
            <p className="mt-1 text-2xl font-semibold">{ordered.length}</p>
          </div>
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Published versions</p>
            <p className="mt-1 text-2xl font-semibold">
              {ordered.filter((item) => item.status === "published").length}
            </p>
          </div>
          <div className="rounded-lg border p-3">
            <p className="text-xs text-muted-foreground">Draft documents</p>
            <p className="mt-1 text-2xl font-semibold">
              {ordered.filter((item) => item.status === "draft").length}
            </p>
          </div>
        </div>
      </section>

      {isRootSuperadmin && <CompanySignatureSettings />}

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold">Document register</h3>
          <Button size="sm" variant="outline" onClick={() => void documents.refetch()}>
            Refresh
          </Button>
        </div>
        {documents.isPending ? (
          <p className="rounded-lg border p-4 text-sm text-muted-foreground">
            Loading legal documents…
          </p>
        ) : documents.isError ? (
          <div
            role="alert"
            className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive"
          >
            {describeApiError(documents.error)}
          </div>
        ) : ordered.length === 0 ? (
          <div className="rounded-lg border border-dashed p-6 text-center">
            <FilePlus2 className="mx-auto size-8 text-muted-foreground" />
            <p className="mt-2 font-medium">No legal documents yet</p>
            <p className="mt-1 text-sm text-muted-foreground">
              Create the first Terms & Conditions or Privacy Policy draft.
            </p>
            <Button className="mt-3" onClick={startNew}>
              Create first document
            </Button>
          </div>
        ) : (
          ordered.map((document) => (
            <article key={document.document_key} className="rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h4 className="font-semibold">{document.title}</h4>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-xs capitalize ${statusClass(document.status)}`}
                    >
                      {document.status}
                    </span>
                    <span className="rounded-full bg-muted px-2 py-0.5 text-xs">
                      v{document.version}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {document.summary || document.slug} · /{document.slug}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Updated {new Date(document.updated_at).toLocaleString()}{" "}
                    {document.approved_at
                      ? `· Approved ${new Date(document.approved_at).toLocaleString()}`
                      : ""}{" "}
                    {document.published_version && document.status !== "published"
                      ? `· Live version ${document.published_version.version}`
                      : ""}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => startEdit(document)}>
                    <Pencil className="mr-1 size-3.5" />
                    Edit
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => setHistoryFor(document)}>
                    <History className="mr-1 size-3.5" />
                    History
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      void downloadPdf(document).catch((error) =>
                        toast.error(describeApiError(error)),
                      )
                    }
                  >
                    <Download className="mr-1 size-3.5" />
                    PDF
                  </Button>
                  {(document.status === "draft" || document.status === "approved") && (
                    <Button size="sm" onClick={() => void action(document, "publish")} disabled={busyAction === `${document.id}:publish`}>
                      <Globe className="mr-1 size-3.5" /> Publish final
                    </Button>
                  )}
                  {document.status === "published" && (
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={() => void action(document, "unpublish")}
                      disabled={busyAction === `${document.id}:unpublish`}
                    >
                      <GlobeLock className="mr-1 size-3.5" />
                      Unpublish
                    </Button>
                  )}
                  {document.published_version && document.status !== "published" && (
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={() => void action(document.published_version!, "unpublish")}
                      disabled={busyAction === `${document.published_version.id}:unpublish`}
                    >
                      <GlobeLock className="mr-1 size-3.5" />
                      Unpublish live v{document.published_version.version}
                    </Button>
                  )}
                </div>
              </div>
            </article>
          ))
        )}
      </section>

      <section className="rounded-xl border bg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold">
              {editing
                ? `Edit ${editing.title} · version ${editing.version}`
                : "Create legal document"}
            </h3>
            <p className="text-xs text-muted-foreground">
              Saving keeps a private draft. The CEO or Superadmin may publish the final version directly; no second approver is required.
            </p>
          </div>
          {editing && (
            <Button variant="ghost" size="sm" onClick={startNew}>
              <X className="mr-1 size-4" />
              Close editor
            </Button>
          )}
        </div>
        <form
          className="mt-4 space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-sm font-medium">
              Document type
              <select
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={form.document_type}
                onChange={(event) => {
                  const type = TYPES.find((item) => item.value === event.target.value);
                  setForm((current) => ({
                    ...current,
                    document_type: event.target.value,
                    slug: type?.slug ?? current.slug,
                    title: current.title || type?.label || "",
                  }));
                }}
                disabled={!!editing}
              >
                <option value="terms">Terms & Conditions</option>
                <option value="privacy">Privacy Policy</option>
                <option value="cookies">Cookie Policy</option>
                <option value="refund">Refund & Cancellation Policy</option>
                <option value="dpa">Data Processing Agreement</option>
                <option value="contract">Contract</option>
                <option value="agreement">Agreement</option>
                <option value="notice">Official Notice</option>
                <option value="policy">Company Policy</option>
                <option value="master_plan">Company Master Plan</option>
              </select>
            </label>
            <label className="text-sm font-medium">
              Public URL slug
              <input
                required
                minLength={2}
                maxLength={100}
                pattern="[a-z0-9]+(-[a-z0-9]+)*"
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={form.slug}
                onChange={(event) =>
                  setForm((current) => ({ ...current, slug: event.target.value }))
                }
              />
            </label>
          </div>
          <label className="block text-sm font-medium">
            Document title
            <input
              required
              minLength={3}
              maxLength={200}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              value={form.title}
              onChange={(event) =>
                setForm((current) => ({ ...current, title: event.target.value }))
              }
            />
          </label>
          <label className="block text-sm font-medium">
            Short description
            <input
              maxLength={1000}
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              value={form.summary}
              onChange={(event) =>
                setForm((current) => ({ ...current, summary: event.target.value }))
              }
            />
          </label>
          <label className="block text-sm font-medium">
            Effective date (optional)
            <input
              type="datetime-local"
              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              value={form.effective_at}
              onChange={(event) =>
                setForm((current) => ({ ...current, effective_at: event.target.value }))
              }
            />
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium">
              Content font
              <select className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={form.content_font} onChange={(event) => setForm((current) => ({ ...current, content_font: event.target.value }))}>
                <option value="Helvetica">Helvetica</option>
                <option value="Times-Roman">Times New Roman style</option>
                <option value="Courier">Courier</option>
              </select>
            </label>
            <label className="text-sm font-medium">
              Content font size (8–16 pt)
              <input type="number" min="8" max="16" step="0.5" className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={form.content_font_size} onChange={(event) => setForm((current) => ({ ...current, content_font_size: event.target.value }))} />
            </label>
          </div>
          <label className="block text-sm font-medium">
            Document content (Markdown supported)
            <textarea
              required
              minLength={1}
              maxLength={200000}
              rows={18}
              className="mt-1 w-full rounded-md border bg-background p-3 leading-6" style={{ fontFamily: form.content_font === "Times-Roman" ? "Georgia, serif" : form.content_font === "Courier" ? "monospace" : "Arial, sans-serif", fontSize: `${Math.min(16, Math.max(8, Number(form.content_font_size) || 9.5))}pt` }}
              value={form.body}
              onChange={(event) => setForm((current) => ({ ...current, body: event.target.value }))}
              placeholder="# OneCore Terms & Conditions&#10;&#10;Enter the complete approved legal text here…"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button
              type="submit"
              disabled={save.isPending || !form.title.trim() || !form.body.trim()}
            >
              <Save className="mr-2 size-4" />
              {save.isPending ? "Saving…" : editing ? "Save changes" : "Save draft"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setPreview((value) => !value)}>
              <Eye className="mr-2 size-4" />
              {preview ? "Hide preview" : "Preview"}
            </Button>
          </div>
        </form>
        {preview && (
          <div className="mt-5 rounded-xl border bg-background p-5">
            <div className="mb-4 border-b pb-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">
                Public preview · not published
              </p>
              <h2 className="mt-1 text-2xl font-semibold">{form.title || "Untitled document"}</h2>
              <p className="mt-1 text-sm text-muted-foreground">{form.summary}</p>
            </div>
            <div className="whitespace-pre-wrap break-words leading-relaxed" style={{ fontFamily: form.content_font === "Times-Roman" ? "Georgia, serif" : form.content_font === "Courier" ? "monospace" : "Arial, sans-serif", fontSize: `${Math.min(16, Math.max(8, Number(form.content_font_size) || 9.5))}pt` }}>
              {form.body}
            </div>
          </div>
        )}
      </section>

      {historyFor && (
        <section className="rounded-xl border bg-card p-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h3 className="font-semibold">Version history · {historyFor.title}</h3>
              <p className="text-xs text-muted-foreground">
                Historical versions are retained when a new version is edited or published.
              </p>
            </div>
            <Button size="sm" variant="ghost" onClick={() => setHistoryFor(null)}>
              Close
            </Button>
          </div>
          {versions.isPending ? (
            <p className="mt-3 text-sm text-muted-foreground">Loading version history…</p>
          ) : versions.isError ? (
            <p role="alert" className="mt-3 text-sm text-destructive">
              {describeApiError(versions.error)}
            </p>
          ) : (
            <div className="mt-4 space-y-2">
              {(versions.data ?? []).map((version) => (
                <div
                  key={version.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
                >
                  <div>
                    <p className="font-medium">
                      Version {version.version} · {version.title}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Created {new Date(version.created_at).toLocaleString()} · Record #{version.id}
                    </p>
                  </div>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-xs capitalize ${statusClass(version.status)}`}
                  >
                    {version.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <p className="text-xs text-muted-foreground">
        All management operations are authenticated by the existing OneCore API and recorded in the
        platform audit log. The API, not this interface, enforces Superadmin permissions and
        publication state.
      </p>
    </div>
  );
}
