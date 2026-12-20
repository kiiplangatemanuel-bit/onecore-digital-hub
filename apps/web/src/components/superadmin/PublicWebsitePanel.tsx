import { useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, apiUpload, apiDownloadAsset, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { PublicNavigationPanel } from "./PublicNavigationPanel";

type Content = {
  id: number;
  section: string;
  title: string;
  slug: string;
  summary: string;
  body: string;
  status: string;
  sort_order?: number;
  scheduled_at?: string | null;
  seo_title?: string;
  seo_description?: string;
  media_id?: string | null;
  image_url?: string | null;
  content_type?: "section" | "hero_slide" | "product";
  eyebrow?: string;
  accent_text?: string;
  primary_cta_label?: string;
  primary_cta_url?: string;
  secondary_cta_label?: string;
  secondary_cta_url?: string;
};
type Media = {
  media_id: string;
  filename: string;
  content_type: string;
  created_at: string;
  preview_url: string;
};
type Revision = {
  version: number;
  changed_at: string;
  changed_by: number;
  snapshot: Record<string, unknown>;
  restored_from?: number;
};
type Draft = {
  section: string;
  title: string;
  slug: string;
  summary: string;
  body: string;
  seo_title: string;
  seo_description: string;
  media_id: string;
  sort_order: string;
  content_type: "section" | "hero_slide" | "product";
  eyebrow: string;
  accent_text: string;
  primary_cta_label: string;
  primary_cta_url: string;
  secondary_cta_label: string;
  secondary_cta_url: string;
};
const emptyDraft: Draft = {
  section: "news",
  title: "",
  slug: "",
  summary: "",
  body: "",
  seo_title: "",
  seo_description: "",
  media_id: "",
  sort_order: "100",
  content_type: "section",
  eyebrow: "",
  accent_text: "",
  primary_cta_label: "",
  primary_cta_url: "",
  secondary_cta_label: "",
  secondary_cta_url: "",
};
const sections = [
  "homepage",
  "products",
  "solutions",
  "testimonials",
  "awards",
  "news",
  "faqs",
  "pages",
  "community",
  "events",
  "careers",
  "docs",
  "partners",
  "trust",
  "maintenance",
];

export function PublicWebsitePanel() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("all");
  const [busy, setBusy] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [historyId, setHistoryId] = useState<number | null>(null);
  const [form, setForm] = useState<Draft>(emptyDraft);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(false);
  const [schedule, setSchedule] = useState<Record<number, string>>({});
  const query = useQuery({
    queryKey: ["superadmin-public-site-content", status],
    queryFn: () =>
      apiRequest<Content[]>(
        "/admin/public-site/content" + (status === "all" ? "" : "?status=" + status),
      ),
    retry: false,
  });
  const mediaQuery = useQuery({
    queryKey: ["superadmin-public-site-media"],
    queryFn: () => apiRequest<Media[]>("/admin/public-site/media"),
    retry: false,
  });
  const historyQuery = useQuery({
    queryKey: ["superadmin-public-site-history", historyId],
    queryFn: () => apiRequest<Revision[]>("/admin/public-site/content/" + historyId + "/revisions"),
    enabled: historyId !== null,
    retry: false,
  });
  useEffect(() => {
    if (imageFile) {
      const url = URL.createObjectURL(imageFile);
      setImagePreview(url);
      return () => URL.revokeObjectURL(url);
    }
    if (!form.media_id) {
      setImagePreview(null);
      return;
    }
    let cancelled = false;
    let objectUrl: string | undefined;
    apiDownloadAsset("/admin/public-site/media/" + form.media_id + "/preview")
      .then((blob) => {
        if (!cancelled) {
          objectUrl = URL.createObjectURL(blob);
          setImagePreview(objectUrl);
        }
      })
      .catch(() => {
        if (!cancelled) setImagePreview(null);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [imageFile, form.media_id]);
  async function refresh() {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["superadmin-public-site-content"] }),
      qc.invalidateQueries({ queryKey: ["superadmin-public-site-media"] }),
      qc.invalidateQueries({ queryKey: ["public-site-content"] }),
    ]);
  }
  function resetEditor() {
    setEditingId(null);
    setForm(emptyDraft);
    setImageFile(null);
    setShowPreview(false);
  }
  function edit(item: Content) {
    setEditingId(item.id);
    setForm({
      section: item.section,
      title: item.title,
      slug: item.slug,
      summary: item.summary ?? "",
      body: item.body,
      seo_title: item.seo_title ?? "",
      seo_description: item.seo_description ?? "",
      media_id: item.media_id ?? "",
      sort_order: String(item.sort_order ?? 100),
      content_type: item.content_type ?? "section",
      eyebrow: item.eyebrow ?? "",
      accent_text: item.accent_text ?? "",
      primary_cta_label: item.primary_cta_label ?? "",
      primary_cta_url: item.primary_cta_url ?? "",
      secondary_cta_label: item.secondary_cta_label ?? "",
      secondary_cta_url: item.secondary_cta_url ?? "",
    });
    setImageFile(null);
    setShowPreview(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      let mediaId = form.media_id;
      if (imageFile) {
        const media = await apiUpload<{ media_id: string }>("/admin/public-site/media", imageFile);
        mediaId = media.media_id;
      }
      const payload = {
        ...form,
        media_id: mediaId || null,
        sort_order: Number(form.sort_order || 100),
      };
      if (editingId) {
        await apiRequest("/admin/public-site/content/" + editingId, {
          method: "PATCH",
          body: payload,
        });
        toast.success("Draft changes saved");
      } else {
        await apiRequest("/admin/public-site/content", { method: "POST", body: payload });
        toast.success("Draft saved");
      }
      resetEditor();
      await refresh();
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function action(
    id: number,
    kind: string,
    reason = "Reviewed and approved for publication",
  ) {
    setBusy(id);
    try {
      const suffix =
        kind === "review"
          ? "/review?decision=approve&reason=" + encodeURIComponent(reason)
          : kind === "reject"
            ? "/review?decision=reject&reason=" + encodeURIComponent(reason)
            : kind === "publish"
              ? "/publish?reason=" + encodeURIComponent(reason)
              : kind === "withdraw"
                ? "/withdraw?reason=" + encodeURIComponent(reason)
                : kind === "archive"
                  ? "/archive?reason=" + encodeURIComponent(reason)
                  : "/submit";
      await apiRequest("/admin/public-site/content/" + id + suffix, { method: "POST" });
      toast.success("Content workflow updated");
      await refresh();
    } catch (err) {
      toast.error(describeApiError(err));
    } finally {
      setBusy(null);
    }
  }
  async function scheduleItem(id: number) {
    const value = schedule[id];
    if (!value) return;
    try {
      await apiRequest(
        "/admin/public-site/content/" +
          id +
          "/schedule?scheduled_at=" +
          encodeURIComponent(new Date(value).toISOString()) +
          "&reason=" +
          encodeURIComponent("Scheduled by Superadmin"),
        { method: "POST" },
      );
      toast.success("Publication scheduled");
      await refresh();
    } catch (err) {
      toast.error(describeApiError(err));
    }
  }
  async function restoreRevision(id: number, version: number) {
    setBusy(id);
    try {
      await apiRequest(
        "/admin/public-site/content/" +
          id +
          "/restore/" +
          version +
          "?reason=" +
          encodeURIComponent("Restored from CMS revision history"),
        { method: "POST" },
      );
      toast.success("Revision restored as a private draft");
      setHistoryId(null);
      await refresh();
    } catch (err) {
      toast.error(describeApiError(err));
    } finally {
      setBusy(null);
    }
  }
  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold">Public website content</h2>
        <p className="text-sm text-muted-foreground">
          Manage homepage sections, products, solutions, testimonials, awards, articles and other
          public pages. Drafts and uploaded media remain private until publication. Homepage and
          maintenance changes require a second approver.
        </p>
      </div>
      <PublicNavigationPanel />
      <form onSubmit={save} className="space-y-4 rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">
            {editingId ? "Edit content draft" : "Create content draft"}
          </h3>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => setShowPreview((v) => !v)}
          >
            {showPreview ? "Back to editor" : "Preview"}
          </Button>
        </div>
        {!showPreview ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-xs font-medium">
                Section
                <select
                  value={form.section}
                  onChange={(e) => setForm({ ...form, section: e.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
                >
                  {sections.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-xs font-medium">
                Content type
                <select value={form.content_type}
                  onChange={(e) => {
                    const content_type = e.target.value as Draft["content_type"];
                    setForm({ ...form, content_type, section: content_type === "hero_slide" ? "homepage" : content_type === "product" ? "products" : form.section });
                  }}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm">
                  <option value="section">Homepage / page section</option>
                  <option value="hero_slide">Homepage carousel slide</option>
                  <option value="product">Managed product content</option>
                </select>
              </label>
              <label className="text-xs font-medium">
                Title
                <input
                  required
                  minLength={2}
                  maxLength={200}
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
                />
              </label>
              <label className="text-xs font-medium">
                URL slug
                <input
                  required
                  pattern="[a-z0-9]+(-[a-z0-9]+)*"
                  maxLength={180}
                  value={form.slug}
                  onChange={(e) => setForm({ ...form, slug: e.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
                />
              </label>
              <label className="text-xs font-medium">
                Display order (lower appears first)
                <input
                  type="number"
                  min="0"
                  max="10000"
                  value={form.sort_order}
                  onChange={(e) => setForm({ ...form, sort_order: e.target.value })}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
                />
              </label>
              <label className="text-xs font-medium">
                Audience
                <select
                  value="public"
                  disabled
                  className="mt-1 h-10 w-full rounded-md border bg-muted px-3 text-sm"
                >
                  <option value="public">Public website</option>
                </select>
              </label>
            </div>
            <label className="block text-xs font-medium">
              Summary
              <input
                value={form.summary}
                onChange={(e) => setForm({ ...form, summary: e.target.value })}
                maxLength={1000}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
              />
            </label>
            <label className="block text-xs font-medium">
              Content body
              <textarea
                required
                minLength={1}
                maxLength={100000}
                rows={8}
                value={form.body}
                onChange={(e) => setForm({ ...form, body: e.target.value })}
                className="mt-1 w-full rounded-md border bg-background p-3 text-sm"
              />
            </label>
            <div className="grid gap-3 rounded-lg border p-3 sm:grid-cols-2">
              <label className="text-xs font-medium">Eyebrow
                <input value={form.eyebrow} onChange={(e) => setForm({ ...form, eyebrow: e.target.value })}
                  maxLength={120} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
              </label>
              <label className="text-xs font-medium">Highlighted title text
                <input value={form.accent_text} onChange={(e) => setForm({ ...form, accent_text: e.target.value })}
                  maxLength={120} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
              </label>
              <label className="text-xs font-medium">Primary CTA label
                <input value={form.primary_cta_label} onChange={(e) => setForm({ ...form, primary_cta_label: e.target.value })}
                  maxLength={80} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
              </label>
              <label className="text-xs font-medium">Primary CTA destination
                <input value={form.primary_cta_url} onChange={(e) => setForm({ ...form, primary_cta_url: e.target.value })}
                  placeholder="/products or https://…" maxLength={500} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
              </label>
              <label className="text-xs font-medium">Secondary CTA label
                <input value={form.secondary_cta_label} onChange={(e) => setForm({ ...form, secondary_cta_label: e.target.value })}
                  maxLength={80} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
              </label>
              <label className="text-xs font-medium">Secondary CTA destination
                <input value={form.secondary_cta_url} onChange={(e) => setForm({ ...form, secondary_cta_url: e.target.value })}
                  placeholder="/support or https://…" maxLength={500} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
              </label>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-xs font-medium">
                SEO title
                <input
                  value={form.seo_title}
                  onChange={(e) => setForm({ ...form, seo_title: e.target.value })}
                  maxLength={200}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
                />
              </label>
              <label className="text-xs font-medium">
                SEO description
                <input
                  value={form.seo_description}
                  onChange={(e) => setForm({ ...form, seo_description: e.target.value })}
                  maxLength={320}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"
                />
              </label>
            </div>
            <div className="space-y-3 rounded-lg border p-3">
              <label className="block text-xs font-medium">
                Choose from media library
                <select
                  value={form.media_id}
                  onChange={(e) => {
                    setImageFile(null);
                    setForm({ ...form, media_id: e.target.value });
                  }}
                  className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm"
                >
                  <option value="">No image attached</option>
                  {(mediaQuery.data ?? []).map((media) => (
                    <option key={media.media_id} value={media.media_id}>
                      {media.filename} · {new Date(media.created_at).toLocaleDateString()}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-xs font-medium">
                Or upload new image
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp,image/gif"
                  onChange={(e) => {
                    setImageFile(e.target.files?.[0] ?? null);
                    if (e.target.files?.[0]) setForm({ ...form, media_id: "" });
                  }}
                  className="mt-2 block w-full text-sm"
                />
              </label>
              <p className="text-xs text-muted-foreground">
                JPEG, PNG, WebP or GIF, maximum 12 MB. Files are scanned and stored privately until
                linked to published content.
              </p>
              {mediaQuery.isError && (
                <p role="alert" className="text-xs text-destructive">
                  {describeApiError(mediaQuery.error)}
                </p>
              )}
              {imagePreview && (
                <img
                  src={imagePreview}
                  alt="Selected website media preview"
                  className="max-h-56 w-full rounded-lg border object-contain"
                />
              )}
              {form.media_id && !imageFile && (
                <p className="text-xs text-muted-foreground">Selected media: {form.media_id}</p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="submit">{editingId ? "Save draft changes" : "Save draft"}</Button>
              {editingId && (
                <Button type="button" variant="outline" onClick={resetEditor}>
                  Cancel editing
                </Button>
              )}
            </div>
          </>
        ) : (
          <article className="mx-auto max-w-3xl space-y-4 rounded-xl border bg-background p-6">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">
              {form.section}
            </p>
            <h2 className="text-2xl font-semibold">{form.title || "Untitled content"}</h2>
            {form.summary && <p className="text-base text-muted-foreground">{form.summary}</p>}
            {imagePreview && (
              <img src={imagePreview} alt="" className="max-h-80 w-full rounded-lg object-cover" />
            )}
            <p className="whitespace-pre-wrap text-sm leading-7">
              {form.body || "Your content preview will appear here."}
            </p>
            <div className="border-t pt-3">
              <p className="text-xs font-semibold">Search preview</p>
              <p className="mt-1 text-sm text-primary">
                {form.seo_title || form.title || "Page title"}
              </p>
              <p className="text-xs text-muted-foreground">
                onecore.co.ke/{form.slug || "your-page"}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                {form.seo_description || form.summary}
              </p>
            </div>
          </article>
        )}
      </form>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-semibold">Publishing queue</h3>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="h-9 rounded-md border bg-background px-3 text-sm"
        >
          <option value="all">All statuses</option>
          {["draft", "pending_review", "approved", "scheduled", "published", "archived"].map(
            (s) => (
              <option key={s} value={s}>
                {s.replace("_", " ")}
              </option>
            ),
          )}
        </select>
      </div>
      {query.isPending ? (
        <p className="text-sm text-muted-foreground">Loading publishing queue…</p>
      ) : query.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {describeApiError(query.error)}
        </p>
      ) : (
        (query.data ?? []).map((item) => (
          <article key={item.id} className="space-y-3 rounded-xl border bg-card p-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-semibold">{item.title}</p>
                <p className="text-xs text-muted-foreground">
                  {item.section} · {item.content_type ?? "section"} · order {item.sort_order ?? 100} · /{item.slug} · #{item.id}
                </p>
              </div>
              <span className="rounded-full border px-2 py-1 text-xs capitalize">
                {item.status.replace("_", " ")}
              </span>
            </div>
            {item.summary && <p className="text-sm text-muted-foreground">{item.summary}</p>}
            <p className="whitespace-pre-wrap text-sm">{item.body}</p>
            <div className="flex flex-wrap gap-2">
              {
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy === item.id}
                  onClick={() => setHistoryId(historyId === item.id ? null : item.id)}
                >
                  History
                </Button>
              }
              {item.status === "draft" && (
                <>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy === item.id}
                    onClick={() => edit(item)}
                  >
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy === item.id}
                    onClick={() => action(item.id, "submit")}
                  >
                    Submit for review
                  </Button>
                </>
              )}
              {item.status === "pending_review" && (
                <>
                  <Button
                    size="sm"
                    disabled={busy === item.id}
                    onClick={() => action(item.id, "review")}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive"
                    disabled={busy === item.id}
                    onClick={() =>
                      action(item.id, "reject", "Content does not meet publishing requirements")
                    }
                  >
                    Reject
                  </Button>
                </>
              )}
              {item.status === "approved" && (
                <>
                  <Button
                    size="sm"
                    disabled={busy === item.id}
                    onClick={() => action(item.id, "publish")}
                  >
                    Publish now
                  </Button>
                  <input
                    aria-label="Schedule publication"
                    type="datetime-local"
                    value={schedule[item.id] ?? ""}
                    onChange={(e) => setSchedule({ ...schedule, [item.id]: e.target.value })}
                    className="h-9 rounded-md border bg-background px-2 text-xs"
                  />
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!schedule[item.id]}
                    onClick={() => scheduleItem(item.id)}
                  >
                    Schedule
                  </Button>
                </>
              )}
              {["published", "scheduled", "approved", "pending_review"].includes(item.status) && (
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={busy === item.id}
                  onClick={() => action(item.id, "withdraw")}
                >
                  Withdraw
                </Button>
              )}
              {item.status !== "archived" && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy === item.id}
                  onClick={() =>
                    action(item.id, "archive", "Archived from the public website publishing queue")
                  }
                >
                  Archive
                </Button>
              )}
            </div>
            {historyId === item.id && (
              <div className="space-y-2 rounded-lg border bg-background p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold">Revision history</p>
                  <Button size="sm" variant="ghost" onClick={() => setHistoryId(null)}>
                    Close
                  </Button>
                </div>
                {historyQuery.isPending ? (
                  <p className="text-xs text-muted-foreground">Loading revisions…</p>
                ) : historyQuery.isError ? (
                  <p role="alert" className="text-xs text-destructive">
                    {describeApiError(historyQuery.error)}
                  </p>
                ) : (
                  (historyQuery.data ?? []).map((revision) => (
                    <div
                      key={revision.version}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2"
                    >
                      <div>
                        <p className="text-sm font-medium">
                          Version {revision.version} ·{" "}
                          {String(revision.snapshot.title ?? "Untitled")}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(revision.changed_at).toLocaleString()} · editor #
                          {revision.changed_by}
                          {revision.restored_from
                            ? " · restored from v" + revision.restored_from
                            : ""}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={
                          busy === item.id ||
                          item.status === "published" ||
                          item.status === "pending_review" ||
                          item.status === "approved" ||
                          item.status === "scheduled"
                        }
                        onClick={() => restoreRevision(item.id, revision.version)}
                      >
                        Restore
                      </Button>
                    </div>
                  ))
                )}
              </div>
            )}
          </article>
        ))
      )}
      {!query.isPending && !query.isError && !query.data?.length && (
        <p className="rounded-xl border p-5 text-sm text-muted-foreground">
          No content in this publishing queue yet.
        </p>
      )}
    </div>
  );
}
