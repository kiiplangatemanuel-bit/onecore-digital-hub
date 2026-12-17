import { useState, type FormEvent } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Flag, MessageSquarePlus, ShieldAlert, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiPendingNotice, EmptyNotice } from "@/components/site/blocks";
import {
  WEBSITE_REVIEW_CATEGORIES,
  api,
  describeApiError,
  isApiConfigured,
  reviewsApi,
  useAuthSession,
  type PublicWebsiteReview,
  type WebsiteReviewCategoryKey,
} from "@/lib/api";

const PAGE_SIZE = 4;

function ReviewStars({ rating }: { rating: number }) {
  const clamped = Math.max(0, Math.min(5, Math.round(rating)));
  return (
    <div
      className="inline-flex items-center gap-1 text-xs font-medium text-foreground tabular-nums"
      aria-label={`Rated ${rating} out of 5`}
    >
      {Array.from({ length: 5 }).map((_, index) => (
        <Star
          key={index}
          className={
            index < clamped
              ? "size-3.5 fill-amber-500 text-amber-500"
              : "size-3.5 text-muted-foreground/30"
          }
          aria-hidden="true"
        />
      ))}
      <span className="ml-1">{rating.toFixed(1)}</span>
    </div>
  );
}

export function WebsiteReviewsSection() {
  const configured = isApiConfigured();
  const { isAuthenticated } = useAuthSession();
  const qc = useQueryClient();

  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [visibleLimit, setVisibleLimit] = useState<number>(PAGE_SIZE);
  const [extraReviews, setExtraReviews] = useState<PublicWebsiteReview[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState<string | null>(null);

  const [showSubmitForm, setShowSubmitForm] = useState(false);
  const [reviewerName, setReviewerName] = useState("");
  const [organizationId, setOrganizationId] = useState<string>("");
  const [organizationName, setOrganizationName] = useState("");
  const [serviceCategory, setServiceCategory] =
    useState<WebsiteReviewCategoryKey>("erp_implementations");
  const [rating, setRating] = useState<number>(5);
  const [feedback, setFeedback] = useState("");
  const [submitBusy, setSubmitBusy] = useState(false);
  const [submitNotice, setSubmitNotice] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const [reportingId, setReportingId] = useState<number | null>(null);
  const [reportReason, setReportReason] = useState("inaccurate_claim");
  const [reportDetails, setReportDetails] = useState("");
  const [reportStatus, setReportStatus] = useState<string | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);
  const [reportBusy, setReportBusy] = useState(false);

  const reviewsQuery = useQuery({
    queryKey: ["public-website-reviews", categoryFilter],
    queryFn: () => reviewsApi.listPublic({ category: categoryFilter, limit: PAGE_SIZE, offset: 0 }),
    enabled: configured,
    retry: false,
  });

  const orgsQuery = useQuery({
    queryKey: ["review-form-organizations"],
    queryFn: () => api.organizations(),
    enabled: configured && isAuthenticated && showSubmitForm,
    retry: false,
  });

  const baseItems = reviewsQuery.data?.items ?? [];
  const allItems = extraReviews.length > 0 ? [...baseItems, ...extraReviews] : baseItems;
  const totalCount = reviewsQuery.data?.total ?? allItems.length;
  const hasMore = (reviewsQuery.data?.has_more ?? false) && allItems.length < totalCount;

  async function handleFilterChange(nextCategory: string) {
    setCategoryFilter(nextCategory);
    setVisibleLimit(PAGE_SIZE);
    setExtraReviews([]);
    setLoadMoreError(null);
  }

  async function handleLoadMore() {
    setLoadingMore(true);
    setLoadMoreError(null);
    try {
      const nextOffset = allItems.length;
      const page = await reviewsApi.listPublic({
        category: categoryFilter,
        limit: PAGE_SIZE,
        offset: nextOffset,
      });
      setExtraReviews((prev) => [...prev, ...page.items]);
      setVisibleLimit((prev) => prev + page.items.length);
    } catch (err) {
      setLoadMoreError(describeApiError(err));
    } finally {
      setLoadingMore(false);
    }
  }

  async function handleSubmitReview(event: FormEvent) {
    event.preventDefault();
    setSubmitNotice(null);
    setSubmitError(null);
    setSubmitBusy(true);
    try {
      const selectedOrg = orgsQuery.data?.find((org) => String(org.id) === organizationId);
      const resolvedOrgName = selectedOrg?.name ?? organizationName.trim();
      const result = await reviewsApi.submit({
        organization_id: selectedOrg?.id,
        organization_name: resolvedOrgName,
        reviewer_display_name: reviewerName.trim(),
        service_category: serviceCategory,
        rating,
        feedback: feedback.trim(),
      });
      setSubmitNotice(
        result.message ??
          "Thank you. Your review has been queued for administrator moderation before publication.",
      );
      setFeedback("");
      await qc.invalidateQueries({ queryKey: ["public-website-reviews"] });
    } catch (err) {
      setSubmitError(describeApiError(err));
    } finally {
      setSubmitBusy(false);
    }
  }

  async function handleReportReview(event: FormEvent, reviewId: number) {
    event.preventDefault();
    setReportBusy(true);
    setReportStatus(null);
    setReportError(null);
    try {
      await reviewsApi.report(reviewId, reportReason, reportDetails.trim());
      setReportStatus("Report recorded for administrator review.");
      setReportingId(null);
      setReportDetails("");
    } catch (err) {
      setReportError(describeApiError(err));
    } finally {
      setReportBusy(false);
    }
  }

  return (
    <section
      aria-labelledby="website-reviews-heading"
      className="border-y bg-muted/35 py-12 md:py-16 lg:py-20"
    >
      <div className="container-page space-y-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <p className="eyebrow text-primary">Service &amp; Implementation Reviews</p>
            <h2
              id="website-reviews-heading"
              className="mt-3 text-3xl font-semibold tracking-tight md:text-4xl"
            >
              Trusted by Organizations. Proven by Results.
            </h2>
            <p className="mt-3 text-sm leading-6 text-muted-foreground md:text-base">
              Verified product and delivery reviews across schools, universities, businesses,
              corporate organizations and public institutions. Reviews are published only after
              customer verification and administrator approval.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant={showSubmitForm ? "outline" : "default"}
              onClick={() => setShowSubmitForm((prev) => !prev)}
            >
              <MessageSquarePlus className="size-4" />
              {showSubmitForm ? "Close review form" : "Write a review"}
            </Button>
          </div>
        </div>

        {/* Service category filter bar */}
        <div
          className="flex flex-wrap items-center gap-2"
          role="group"
          aria-label="Filter reviews by product or service"
        >
          <button
            type="button"
            onClick={() => void handleFilterChange("all")}
            aria-pressed={categoryFilter === "all"}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
              categoryFilter === "all"
                ? "border-primary bg-primary text-primary-foreground"
                : "bg-card text-muted-foreground hover:text-foreground"
            }`}
          >
            All services
          </button>
          {WEBSITE_REVIEW_CATEGORIES.map((category) => (
            <button
              key={category.key}
              type="button"
              onClick={() => void handleFilterChange(category.key)}
              aria-pressed={categoryFilter === category.key}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                categoryFilter === category.key
                  ? "border-primary bg-primary text-primary-foreground"
                  : "bg-card text-muted-foreground hover:text-foreground"
              }`}
            >
              {category.label}
            </button>
          ))}
        </div>

        {/* Review Submission Panel */}
        {showSubmitForm && (
          <div className="rounded-xl border bg-card p-6 shadow-elevated">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b pb-4">
              <div>
                <h3 className="text-lg font-semibold">Submit a verified service review</h3>
                <p className="mt-1 text-sm text-muted-foreground">
                  Personal contact details are never published publicly. All submissions undergo
                  moderation before publication.
                </p>
              </div>
            </div>

            {!configured ? (
              <div className="mt-5">
                <ApiPendingNotice feature="Verified service review submission" />
              </div>
            ) : !isAuthenticated ? (
              <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm text-muted-foreground">
                  Sign in with your OneCore customer account to verify your organization membership
                  before submitting a review.
                </p>
                <Button asChild className="shrink-0">
                  <Link to="/login">Customer sign in</Link>
                </Button>
              </div>
            ) : (
              <form onSubmit={(e) => void handleSubmitReview(e)} className="mt-5 space-y-4">
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="review-display-name">Public reviewer name</Label>
                    <Input
                      id="review-display-name"
                      placeholder="Your name or title (e.g., Finance Bursar)"
                      value={reviewerName}
                      onChange={(e) => setReviewerName(e.target.value)}
                      required
                      maxLength={120}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="review-organization">Organization</Label>
                    {orgsQuery.isPending ? (
                      <p role="status" className="text-xs text-muted-foreground">
                        Loading your verified organizations…
                      </p>
                    ) : orgsQuery.data && orgsQuery.data.length > 0 ? (
                      <select
                        id="review-organization"
                        value={organizationId}
                        onChange={(e) => setOrganizationId(e.target.value)}
                        required
                        className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      >
                        <option value="">Select your verified organization</option>
                        {orgsQuery.data.map((org) => (
                          <option key={org.id} value={String(org.id)}>
                            {org.name}
                          </option>
                        ))}
                      </select>
                    ) : orgsQuery.isSuccess ? (
                      <p role="status" className="text-xs text-muted-foreground">
                        An active organization membership is required before submitting a service
                        review.
                      </p>
                    ) : (
                      <Input
                        id="review-organization"
                        placeholder="Organization name"
                        value={organizationName}
                        onChange={(e) => setOrganizationName(e.target.value)}
                        required
                        maxLength={160}
                      />
                    )}
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="review-service">Product or service reviewed</Label>
                    <select
                      id="review-service"
                      value={serviceCategory}
                      onChange={(e) =>
                        setServiceCategory(e.target.value as WebsiteReviewCategoryKey)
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
                  <div className="space-y-1.5">
                    <Label htmlFor="review-rating">Rating</Label>
                    <select
                      id="review-rating"
                      value={String(rating)}
                      onChange={(e) => setRating(Number(e.target.value))}
                      className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm tabular-nums"
                    >
                      <option value="5">5 — Exceptional</option>
                      <option value="4">4 — Strong</option>
                      <option value="3">3 — Satisfactory</option>
                      <option value="2">2 — Needs improvement</option>
                      <option value="1">1 — Poor</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="review-feedback">Written feedback</Label>
                  <Textarea
                    id="review-feedback"
                    rows={4}
                    placeholder="Share factual feedback on implementation, reliability or support outcomes (avoid sharing private personal data)."
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    required
                    minLength={15}
                    maxLength={2000}
                  />
                </div>

                {submitError && (
                  <p role="alert" className="text-sm text-destructive">
                    {submitError}
                  </p>
                )}
                {submitNotice && (
                  <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
                    {submitNotice}
                  </p>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs text-muted-foreground">
                    Duplicate submissions for the same organization and service are restricted.
                  </p>
                  <Button type="submit" disabled={!configured || submitBusy}>
                    {submitBusy ? "Submitting…" : "Submit for approval"}
                  </Button>
                </div>
              </form>
            )}
          </div>
        )}

        {/* Reviews Listing */}
        {!configured ? (
          <ApiPendingNotice feature="Verified website reviews" />
        ) : reviewsQuery.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading verified reviews…
          </p>
        ) : reviewsQuery.isError ? (
          <EmptyNotice
            title="Could not load website reviews"
            body={describeApiError(reviewsQuery.error)}
            action={
              <Button variant="outline" onClick={() => void reviewsQuery.refetch()}>
                Retry
              </Button>
            }
          />
        ) : allItems.length === 0 ? (
          <EmptyNotice
            title="No approved reviews in this category yet"
            body="Verified customer reviews appear here once submitted by an authorized organization member and approved by a platform administrator."
          />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground tabular-nums">
              <span>
                Showing {Math.min(visibleLimit, allItems.length)} of {totalCount} published{" "}
                {totalCount === 1 ? "review" : "reviews"}
              </span>
              {reportStatus && (
                <span role="status" className="text-foreground">
                  {reportStatus}
                </span>
              )}
              {reportError && (
                <span role="alert" className="text-destructive">
                  {reportError}
                </span>
              )}
            </div>

            <div className="grid gap-5 md:grid-cols-2">
              {allItems.slice(0, visibleLimit).map((review) => (
                <article
                  key={review.id}
                  className="flex flex-col justify-between rounded-xl border bg-card p-6 shadow-elevated"
                >
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-medium text-primary">
                        {review.service_label}
                      </span>
                      <ReviewStars rating={review.rating} />
                    </div>

                    <p className="mt-4 text-sm leading-6 text-foreground">{review.feedback}</p>
                  </div>

                  <div className="mt-6 space-y-3 border-t pt-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-foreground">
                          {review.reviewer_name} · {review.organization_name}
                        </p>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          {new Date(review.reviewed_at).toLocaleDateString("en-KE", {
                            year: "numeric",
                            month: "short",
                            day: "numeric",
                          })}
                        </p>
                      </div>

                      <span
                        className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                          review.verified
                            ? "text-emerald-700 dark:text-emerald-400"
                            : "text-muted-foreground"
                        }`}
                      >
                        {review.verified ? (
                          <CheckCircle2 className="size-3.5" aria-hidden="true" />
                        ) : (
                          <ShieldAlert className="size-3.5" aria-hidden="true" />
                        )}
                        {review.verified
                          ? review.verification_label || "Verified Customer"
                          : "Unverified"}
                      </span>
                    </div>

                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={() => {
                          setReportError(null);
                          setReportingId((cur) => (cur === review.id ? null : review.id));
                        }}
                        className="inline-flex items-center gap-1 text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
                      >
                        <Flag className="size-3" aria-hidden="true" />
                        Report review
                      </button>
                    </div>

                    {reportingId === review.id && (
                      <form
                        onSubmit={(e) => void handleReportReview(e, review.id)}
                        className="space-y-2 rounded-lg border bg-muted/40 p-3"
                      >
                        <Label htmlFor={`report-reason-${review.id}`} className="text-xs">
                          Report reason
                        </Label>
                        <select
                          id={`report-reason-${review.id}`}
                          value={reportReason}
                          onChange={(e) => setReportReason(e.target.value)}
                          className="h-9 w-full rounded-md border border-input bg-background px-2 text-xs"
                        >
                          <option value="inaccurate_claim">Inaccurate or misleading claim</option>
                          <option value="personal_info">
                            Contains private personal information
                          </option>
                          <option value="abusive_content">Abusive or inappropriate language</option>
                          <option value="spam_duplicate">Spam or duplicate submission</option>
                          <option value="other">Other concern</option>
                        </select>
                        <Input
                          value={reportDetails}
                          onChange={(e) => setReportDetails(e.target.value)}
                          placeholder="Optional context for moderators"
                          className="h-9 text-xs"
                          maxLength={300}
                        />
                        <div className="flex justify-end gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            onClick={() => setReportingId(null)}
                          >
                            Cancel
                          </Button>
                          <Button type="submit" size="sm" disabled={reportBusy}>
                            {reportBusy ? "Sending…" : "Submit report"}
                          </Button>
                        </div>
                      </form>
                    )}
                  </div>
                </article>
              ))}
            </div>

            {loadMoreError && (
              <p role="alert" className="text-center text-xs text-destructive">
                {loadMoreError}
              </p>
            )}

            {hasMore && (
              <div className="flex justify-center pt-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void handleLoadMore()}
                  disabled={loadingMore}
                >
                  {loadingMore ? "Loading…" : "View more reviews"}
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
