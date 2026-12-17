import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import { toast } from "sonner";

type Article = {
  id: number;
  audience: string;
  organization_id: number | null;
  title: string;
  summary: string;
  content: string;
  category: string;
  tags: string[];
  status: string;
  relevance?: number;
};
type SearchResult = { query: string; mode: string; reason?: string; results: Article[] };
type Props = { audience: "platform" | "organization" };

export function KnowledgeBasePanel({ audience }: Props) {
  const platform = audience === "platform";
  const [query, setQuery] = useState("");
  const [aiAssist, setAiAssist] = useState(true);
  const [results, setResults] = useState<Article[]>([]);
  const [selected, setSelected] = useState<Article | null>(null);
  const [articles, setArticles] = useState<Article[]>([]);
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [content, setContent] = useState("");
  const [category, setCategory] = useState("general");
  const [tags, setTags] = useState("");
  const [status, setStatus] = useState("draft");
  const [visibility, setVisibility] = useState("platform_internal");
  const [busy, setBusy] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [mode, setMode] = useState("");
  const [reason, setReason] = useState("");

  const base = platform ? "/knowledge-base/platform" : "/knowledge-base/organization";
  const refresh = async () => {
    try {
      setArticles(await apiRequest<Article[]>(base + "/articles"));
    } catch (error) {
      toast.error(describeApiError(error));
    }
  };
  const search = async () => {
    if (!query.trim()) return;
    setBusy(true);
    try {
      const endpoint = platform
        ? aiAssist
          ? "/knowledge-base/platform/search/ai"
          : "/knowledge-base/platform/search"
        : aiAssist
          ? "/knowledge-base/search/ai"
          : "/knowledge-base/search";
      const result = aiAssist
        ? await apiRequest<SearchResult>(endpoint, {
            method: "POST",
            body: { query, ai_assist: true, limit: 20 },
          })
        : await apiRequest<SearchResult>(
            endpoint + "?q=" + encodeURIComponent(query) + "&limit=20",
          );
      setResults(result.results || []);
      setMode(result.mode || "keyword");
      setReason(result.reason || "");
      setSelected(null);
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  };
  const openArticle = async (id: number) => {
    try {
      const item = await apiRequest<Article>(
        platform ? base + "/articles/" + id : "/knowledge-base/articles/" + id,
      );
      setSelected(item);
    } catch (error) {
      toast.error(describeApiError(error));
    }
  };
  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      const body = {
        title,
        summary,
        content,
        category,
        tags: tags
          .split(",")
          .map((x) => x.trim())
          .filter(Boolean),
        status,
      };
      const target = platform
        ? base +
          "/articles" +
          (editingId ? "/" + editingId : "") +
          (visibility === "platform_public"
            ? "?audience=platform_public"
            : "?audience=platform_internal")
        : base + "/articles" + (editingId ? "/" + editingId : "");
      await apiRequest(target, { method: editingId ? "PATCH" : "POST", body });
      toast.success(editingId ? "Knowledge article updated" : "Knowledge article saved");
      setEditingId(null);
      setTitle("");
      setSummary("");
      setContent("");
      setTags("");
      setStatus("draft");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  };
  const editArticle = (item: Article) => {
    setEditingId(item.id);
    setTitle(item.title);
    setSummary(item.summary || "");
    setContent(item.content || "");
    setCategory(item.category || "general");
    setTags((item.tags || []).join(", "));
    setStatus(item.status);
    setVisibility(item.audience === "platform_public" ? "platform_public" : "platform_internal");
    setSelected(null);
    window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
  };
  const archive = async (id: number) => {
    if (!window.confirm("Archive this knowledge article? It will no longer appear in search."))
      return;
    setBusy(true);
    try {
      await apiRequest(base + "/articles/" + id, { method: "DELETE" });
      toast.success("Article archived");
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  };
  const visibleResults = useMemo(() => results, [results]);
  useEffect(() => {
    void refresh();
  }, [audience]);

  return (
    <div className="space-y-5">
      <section className="rounded-xl border bg-card p-5">
        <div>
          <h2 className="text-lg font-semibold">
            {platform ? "OneCore platform knowledge base" : "Organisation knowledge base"}
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {platform
              ? "Govern internal administration guidance and approved public help articles. Internal articles are Root Superadmin-only."
              : "Search approved OneCore guides and your organisation's private procedures. Other organisations' private articles are never included."}
          </p>
        </div>
        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void search();
            }}
            placeholder="Search by word, phrase or question…"
            className="h-11 min-w-0 flex-1 rounded-md border bg-background px-3"
          />
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={aiAssist}
              onChange={(e) => setAiAssist(e.target.checked)}
            />{" "}
            AI rank results
          </label>
          <Button disabled={busy || !query.trim()} onClick={() => void search()}>
            {busy ? "Searching…" : "Search"}
          </Button>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          AI may reorder only articles already authorized for your account. You select the result to
          open it; AI cannot publish or modify articles.
        </p>
        {mode && (
          <p className="mt-3 text-xs text-muted-foreground">
            Search mode: {mode}. {reason}
          </p>
        )}
        <div className="mt-3 grid gap-2">
          {visibleResults.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => void openArticle(item.id)}
              className="rounded-lg border p-3 text-left hover:bg-muted/40"
            >
              <span className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-sm">{item.title}</strong>
                <span className="text-xs text-muted-foreground">
                  {item.category} ·{" "}
                  {item.audience === "platform_public"
                    ? "OneCore public"
                    : item.audience === "platform_internal"
                      ? "Internal"
                      : "Organisation"}
                </span>
              </span>
              <span className="mt-1 block text-sm text-muted-foreground">{item.summary}</span>
              <span className="mt-1 block text-xs text-muted-foreground">
                {(item.tags || []).join(" · ")}
              </span>
            </button>
          ))}
          {mode && visibleResults.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No matching published articles were found.
            </p>
          )}
        </div>
        {selected && (
          <article className="mt-4 rounded-xl border bg-muted/20 p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold">{selected.title}</h3>
                <p className="text-xs text-muted-foreground">
                  {selected.category} · {selected.status}
                </p>
              </div>
              <Button size="sm" variant="outline" onClick={() => setSelected(null)}>
                Close
              </Button>
            </div>
            {selected.summary && <p className="mt-3 text-sm font-medium">{selected.summary}</p>}
            <div className="mt-3 whitespace-pre-wrap text-sm leading-6">{selected.content}</div>
          </article>
        )}
      </section>
      <section className="rounded-xl border bg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-semibold">Article management</h3>
            <p className="text-xs text-muted-foreground">
              Drafts remain private to administrators until published.
            </p>
          </div>
          <Button size="sm" variant="outline" onClick={() => void refresh()}>
            Load articles
          </Button>
        </div>
        <form className="mt-4 space-y-2" onSubmit={save}>
          <div className="grid gap-2 sm:grid-cols-2">
            <input
              required
              minLength={3}
              maxLength={180}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Article title"
              className="h-10 rounded-md border bg-background px-3"
            />
            <input
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category"
              className="h-10 rounded-md border bg-background px-3"
            />
          </div>
          <input
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Short summary"
            className="h-10 w-full rounded-md border bg-background px-3"
          />
          <input
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder="Tags, comma separated"
            className="h-10 w-full rounded-md border bg-background px-3"
          />
          <textarea
            required
            minLength={30}
            maxLength={50000}
            rows={5}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Write verified guidance, procedures, FAQs or instructions…"
            className="w-full rounded-md border bg-background p-3"
          />
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="h-10 rounded-md border bg-background px-3"
            >
              <option value="draft">Save as draft</option>
              <option value="published">Publish</option>
            </select>
            {platform && (
              <select
                value={visibility}
                onChange={(e) => setVisibility(e.target.value)}
                className="h-10 rounded-md border bg-background px-3"
              >
                <option value="platform_internal">Superadmin internal</option>
                <option value="platform_public">Public to authenticated users</option>
              </select>
            )}
            <Button
              type="submit"
              disabled={busy || title.trim().length < 3 || content.trim().length < 30}
            >
              {editingId ? "Update article" : "Save article"}
            </Button>
            {editingId && (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setEditingId(null);
                  setTitle("");
                  setSummary("");
                  setContent("");
                  setTags("");
                }}
              >
                Cancel edit
              </Button>
            )}
          </div>
        </form>
        <div className="mt-4 space-y-2">
          {articles.map((item) => (
            <div
              key={item.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3"
            >
              <div>
                <p className="text-sm font-medium">{item.title}</p>
                <p className="text-xs text-muted-foreground">
                  {item.status} · {item.category} · {item.audience}
                </p>
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => editArticle(item)}
                >
                  Edit
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void archive(item.id)}
                >
                  Archive
                </Button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
