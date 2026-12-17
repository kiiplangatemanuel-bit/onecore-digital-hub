import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { History, RotateCcw, ShieldCheck, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiPendingNotice } from "@/components/site/blocks";
import {
  WEBSITE_REVIEW_CATEGORIES,
  describeApiError,
  isApiConfigured,
  reviewsApi,
  type AdminWebsiteReview,
  type WebsiteReviewCategoryKey,
} from "@/lib/api";
import { toast } from "sonner";

const PAGE_SIZE = 50;

export function ReviewModerationPanel({ canManage }: { canManage: boolean }) {
  const configured = isApiConfigured();
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("pending_approval");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [orgFilter, setOrgFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [editing, setEditing] = useState<AdminWebsiteReview | null>(null);
  const [editReason, setEditReason] = useState("");
  const [historyOpenId, setHistoryOpenId] = useState<number | null>(null);
  const [confirmRemoveId, setConfirmRemoveId] = useState<number | null>(null);
  const [actionReason, setActionReason] = useState<Record<number, string>>({});

  const parsedOrgId = /^\d+$/.test(orgFilter.trim()) ? Number(orgFilter.trim()) : undefined;

  const query = useQuery({
    queryKey: ["superadmin-website-reviews", statusFilter, categoryFilter, parsedOrgId, offset],
    queryFn: () =>
      reviewsApi.adminList({
        status: statusFilter,
        category: categoryFilter,
        organization_id: parsedOrgId,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: configured,
    retry: false,
  });

  async function refresh() {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["superadmin-website-reviews"] }),
      qc.invalidateQueries({ queryKey: ["public-website-reviews"] }),
    ]);
  }

  async function moderate(
    reviewId: number,
    action: "approve" | "reject" | "archive" | "remove" | "restore" | "dismiss_reports",
    fallbackReason: string,
  ) {
    setBusyId(reviewId);
    try {
      const reason = (actionReason[reviewId] ?? "").trim() || fallbackReason;
      await reviewsApi.adminModerate(reviewId, action, reason);
      toast.success(`Review ${action.replace("_", " ")} completed`);
      setConfirmRemoveId(null);
      await refresh();
    } catch (err) {
      toast.error(describeApiError(err));
    } finally {
      setBusyId(null);
    }
  }

  async function saveEdit(event: FormEvent) {
    event.preventDefault();
    if (!editing) return;
    setBusyId(editing.id);
    try {
      await reviewsApi.adminEdit(editing.id, {
        reviewer_name: editing.reviewer_name,
        organization_name: editing.organization_name,
        service_category: editing.service_category,
        rating: editing.rating,
        feedback: editing.feedback,
        reason: editReason.trim() || "Edited by platform moderator",
      });
      toast.success("Review updated and recorded in moderation history");
      setEditing(null);
      setEditReason("");
      await refresh();
    } catch (err) {
      toast.error(describeApiError(err));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="space-y-4 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Customer &amp; website review moderation</h2>
          <p className="text-sm text-muted-foreground">
            Verify reviewer association, approve submissions before public display, handle abuse
            reports, and preserve approval timestamps and audit history.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Input
            aria-label="Filter reviews by organization ID"
            placeholder="Org ID"
            inputMode="numeric"
            value={orgFilter}
            onChange={(e) => {
              setOrgFilter(e.target.value);
              setOffset(0);
            }}
            className="h-9 w-24 text-sm"
          />
          <select
            aria-label="Filter reviews by product or service category"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="all">All categories</option>
            {WEBSITE_REVIEW_CATEGORIES.map((category) => (
              <option key={category.key} value={category.key}>
                {category.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter reviews by moderation status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            className="h-9 rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="pending_approval">Pending approval</option>
            <option value="reported">Reported reviews</option>
            <option value="approved">Approved &amp; published</option>
            <option value="rejected">Rejected</option>
            <option value="archived">Archived</option>
            <option value="removed">Removed</option>
            <option value="all">All reviews</option>
          </select>
        </div>
      </div>

      {!configured ? (
        <ApiPendingNotice feature="Review moderation" />
      ) : query.isPending ? (
        <p role="status" className="text-sm text-muted-foreground">
          Loading moderation queue…
        </p>
      ) : query.isError ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-destructive/40 bg-destructive/5 p-4">
          <p role="alert" className="text-sm text-destructive">
            {describeApiError(query.error)}
          </p>
          <Button type="button" size="sm" variant="outline" onClick={() => void query.refetch()}>
            Retry
          </Button>
        </div>
      ) : !query.data?.length ? (
        <p className="rounded-lg border border-dashed p-6 text-sm text-muted-foreground">
          No website reviews matched the selected status and category filters.
        </p>
      ) : (
        <div className="space-y-4">
          {editing && (
            <form
              onSubmit={(e) => void saveEdit(e)}
              className="space-y-3 rounded-lg border bg-muted/30 p-4"
            >
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold">Edit review #{editing.id}</h3>
                <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(null)}>
                  Cancel
                </Button>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="mod-reviewer-name">Public attribution name</Label>
                  <Input
                    id="mod-reviewer-name"
                    value={editing.reviewer_name}
                    onChange={(e) => setEditing({ ...editing, reviewer_name: e.target.value })}
                    required
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="mod-org-name">Organization name</Label>
                  <Input
                    id="mod-org-name"
                    value={editing.organization_name}
                    onChange={(e) => setEditing({ ...editing, organization_name: e.target.value })}
                    required
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="mod-service">Service category</Label>
                  <select
                    id="mod-service"
                    value={editing.service_category}
                    onChange={(e) =>
                      setEditing({
                        ...editing,
                        service_category: e.target.value as WebsiteReviewCategoryKey,
                      })
                    }
                    className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    {WEBSITE_REVIEW_CATEGORIES.map((category) => (
                      <option key={category.key} value={category.key}>
                        {category.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="mod-rating">Rating (1–5)</Label>
                  <Input
                    id="mod-rating"
                    type="number"
                    min={1}
                    max={5}
                    value={editing.rating}
                    onChange={(e) => setEditing({ ...editing, rating: Number(e.target.value) })}
                    required
                  />
                </div>
              </div>
              <div className="space-y-1">
                <Label htmlFor="mod-feedback">Review feedback</Label>
                <Textarea
                  id="mod-feedback"
                  rows={3}
                  value={editing.feedback}
                  onChange={(e) => setEditing({ ...editing, feedback: e.target.value })}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="mod-edit-reason">Moderation edit reason</Label>
                <Input
                  id="mod-edit-reason"
                  placeholder="Reason recorded in approval history (e.g., PII redaction)"
                  value={editReason}
                  onChange={(e) => setEditReason(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" size="sm" disabled={!canManage || busyId === editing.id}>
                Save moderated review
              </Button>
            </form>
          )}

          {query.data.map((review) => (
            <article key={review.id} className="space-y-3 rounded-lg border p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-medium text-primary">
                    {review.service_label} · {review.status.replaceAll("_", " ")}
                  </p>
                  <h3 className="mt-1 text-sm font-semibold">
                    {review.reviewer_name} · {review.organization_name}
                  </h3>
                  <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
                    Rating: {review.rating}/5 · Submitted{" "}
                    {new Date(review.reviewed_at).toLocaleString()} ·{" "}
                    {review.verified ? "Verified customer" : "Unverified"}
                    {review.report_count > 0 ? ` · ${review.report_count} open report(s)` : ""}
                  </p>
                  {review.verification_basis && (
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      Verification basis: {review.verification_basis}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      setHistoryOpenId((cur) => (cur === review.id ? null : review.id))
                    }
                  >
                    <History className="size-3.5" />
                    History ({review.approval_history.length})
                  </Button>
                  {canManage && review.status !== "removed" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setEditing(review)}
                    >
                      Edit
                    </Button>
                  )}
                </div>
              </div>

              <p className="text-sm leading-6 text-foreground">{review.feedback}</p>

              {review.last_report_reason && (
                <div className="space-y-1 rounded-md border border-amber-500/30 bg-amber-500/5 p-2.5 text-xs text-amber-800 dark:text-amber-300">
                  <p className="font-medium">Latest open report: {review.last_report_reason}</p>
                  {review.reports && review.reports.length > 1 && (
                    <ul className="list-disc space-y-0.5 pl-4">
                      {review.reports.slice(1).map((rep) => (
                        <li key={rep.id}>
                          {rep.reason.replaceAll("_", " ")}
                          {rep.details ? `: ${rep.details}` : ""}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              {canManage && review.status !== "removed" && (
                <div className="flex flex-wrap items-center gap-2 border-t pt-3">
                  <Input
                    aria-label={`Moderation reason for review ${review.id}`}
                    placeholder="Reason for moderation decision"
                    value={actionReason[review.id] ?? ""}
                    onChange={(e) =>
                      setActionReason((prev) => ({ ...prev, [review.id]: e.target.value }))
                    }
                    className="h-8 max-w-xs text-xs"
                  />
                  {review.status !== "approved" && (
                    <Button
                      type="button"
                      size="sm"
                      disabled={busyId === review.id}
                      onClick={() =>
                        void moderate(review.id, "approve", "Verified and approved for publication")
                      }
                    >
                      <ShieldCheck className="size-3.5" />
                      Approve &amp; publish
                    </Button>
                  )}
                  {(review.status === "rejected" || review.status === "archived") && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busyId === review.id}
                      onClick={() =>
                        void moderate(review.id, "restore", "Restored to pending review queue")
                      }
                    >
                      <RotateCcw className="size-3.5" />
                      Restore
                    </Button>
                  )}
                  {review.status !== "rejected" && review.status !== "archived" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busyId === review.id}
                      onClick={() => void moderate(review.id, "reject", "Rejected by moderator")}
                    >
                      Reject
                    </Button>
                  )}
                  {review.status !== "archived" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busyId === review.id}
                      onClick={() => void moderate(review.id, "archive", "Archived by moderator")}
                    >
                      Archive
                    </Button>
                  )}
                  {review.report_count > 0 && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busyId === review.id}
                      onClick={() =>
                        void moderate(review.id, "dismiss_reports", "Reviewed and cleared report")
                      }
                    >
                      Clear reports
                    </Button>
                  )}
                  {confirmRemoveId === review.id ? (
                    <div className="inline-flex items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="destructive"
                        disabled={busyId === review.id}
                        onClick={() =>
                          void moderate(review.id, "remove", "Removed by administrator")
                        }
                      >
                        Confirm remove
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => setConfirmRemoveId(null)}
                      >
                        Cancel
                      </Button>
                    </div>
                  ) : (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="text-destructive"
                      disabled={busyId === review.id}
                      onClick={() => setConfirmRemoveId(review.id)}
                    >
                      <Trash2 className="size-3.5" />
                      Remove
                    </Button>
                  )}
                </div>
              )}

              {historyOpenId === review.id && (
                <div className="rounded-md border bg-muted/30 p-3">
                  <p className="text-xs font-semibold">Approval &amp; moderation history</p>
                  {review.approval_history.length === 0 ? (
                    <p className="mt-1 text-xs text-muted-foreground">
                      No moderation events recorded yet.
                    </p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {review.approval_history.map((entry, idx) => (
                        <li key={idx} className="text-muted-foreground">
                          <span className="font-medium text-foreground">{entry.decision}</span> ·{" "}
                          {entry.actor_role} ·{" "}
                          {entry.previous_status && entry.new_status
                            ? `${entry.previous_status} → ${entry.new_status} · `
                            : ""}
                          {new Date(entry.decided_at).toLocaleString()}
                          {entry.reason ? ` — ${entry.reason}` : ""}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </article>
          ))}
          {(offset > 0 || query.data.length === PAGE_SIZE) && (
            <div className="flex items-center justify-between border-t pt-3">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={offset === 0}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              >
                Previous
              </Button>
              <span className="text-xs text-muted-foreground tabular-nums">
                Offset {offset} · Showing {query.data.length}
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={query.data.length < PAGE_SIZE}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              >
                Next
              </Button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
