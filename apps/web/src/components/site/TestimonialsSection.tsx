import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building2, ChevronLeft, ChevronRight, Quote, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiPendingNotice, EmptyNotice, Section } from "@/components/site/blocks";
import { describeApiError, getApiBaseUrl, isApiConfigured, publicApiRequest } from "@/lib/api";

type PublicContentItem = {
  id: number;
  section: string;
  title: string;
  slug: string;
  summary: string;
  body: string;
  image_url?: string | null;
  published_at?: string | null;
  updated_at?: string;
};

export type TestimonialEntry = {
  id: string;
  organizationName: string;
  organizationType: string;
  authorName?: string;
  authorRole?: string;
  rating?: number | null;
  reviewDate: string;
  quote: string;
  imageUrl?: string | null;
  isDemonstration: boolean;
};

const DEMONSTRATION_TESTIMONIALS: TestimonialEntry[] = [
  {
    id: "demo-school",
    organizationName: "Sample Secondary School",
    organizationType: "School · Demonstration preview",
    authorRole: "Principal / Bursar (Sample Role)",
    reviewDate: "Development preview",
    quote:
      "Demonstration layout card: genuine client feedback regarding admissions, fee tracking and parent billing will appear here once approved and published in Platform Administration.",
    isDemonstration: true,
  },
  {
    id: "demo-university",
    organizationName: "Sample University Finance Office",
    organizationType: "University · Demonstration preview",
    authorRole: "Director of Finance (Sample Role)",
    reviewDate: "Development preview",
    quote:
      "Demonstration layout card: genuine university feedback on student clearance, examinations and multi-campus accounting will appear here after moderation and publication.",
    isDemonstration: true,
  },
  {
    id: "demo-corporate",
    organizationName: "Sample Corporate Operations Team",
    organizationType: "Corporate Institution · Demonstration preview",
    authorRole: "Operations Director (Sample Role)",
    reviewDate: "Development preview",
    quote:
      "Demonstration layout card: genuine enterprise stories covering multi-branch ERP, payroll and statutory reporting will replace these sample cards in production.",
    isDemonstration: true,
  },
];

function parseCmsTestimonial(item: PublicContentItem): TestimonialEntry {
  let meta: Record<string, unknown> = {};
  if (item.summary && item.summary.trim().startsWith("{")) {
    try {
      const parsed = JSON.parse(item.summary) as unknown;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        meta = parsed as Record<string, unknown>;
      }
    } catch {
      /* treat summary as plain organization type text */
    }
  }

  const rawRating = typeof meta.rating === "number" ? meta.rating : null;
  const rating = rawRating !== null && rawRating >= 1 && rawRating <= 5 ? rawRating : null;
  const organizationType =
    typeof meta.organization_type === "string" && meta.organization_type.trim()
      ? meta.organization_type.trim()
      : !item.summary.trim().startsWith("{") && item.summary.trim()
        ? item.summary.trim()
        : "Client Organization";
  const authorName =
    typeof meta.author_name === "string" && meta.author_name.trim()
      ? meta.author_name.trim()
      : undefined;
  const authorRole =
    typeof meta.author_role === "string" && meta.author_role.trim()
      ? meta.author_role.trim()
      : undefined;
  const organizationName =
    typeof meta.organization_name === "string" && meta.organization_name.trim()
      ? meta.organization_name.trim()
      : item.title;
  const rawDate =
    (typeof meta.review_date === "string" && meta.review_date.trim()) ||
    item.published_at ||
    item.updated_at ||
    "";
  const formattedDate = rawDate
    ? Number.isNaN(Date.parse(rawDate))
      ? rawDate
      : new Date(rawDate).toLocaleDateString("en-KE", {
          year: "numeric",
          month: "short",
          day: "numeric",
        })
    : "Published";

  const imageUrl =
    item.image_url && item.image_url.startsWith("/api/v1/") && getApiBaseUrl()
      ? getApiBaseUrl() + item.image_url
      : item.image_url;

  return {
    id: `cms-${item.id}`,
    organizationName,
    organizationType,
    authorName,
    authorRole,
    rating,
    reviewDate: formattedDate,
    quote: item.body,
    imageUrl,
    isDemonstration: false,
  };
}

function TestimonialCard({ item }: { item: TestimonialEntry }) {
  return (
    <article
      className="flex h-full flex-col justify-between rounded-xl border bg-card p-6 shadow-elevated transition-shadow hover:shadow-md"
      aria-label={item.organizationName}
    >
      <div>
        <div className="flex items-start justify-between gap-3">
          <Quote className="size-5 shrink-0 text-primary" aria-hidden="true" />
          {item.rating !== null && item.rating !== undefined && (
            <div
              className="flex items-center gap-1 text-xs font-medium text-foreground tabular-nums"
              aria-label={`Rated ${item.rating} out of 5`}
            >
              {Array.from({ length: 5 }).map((_, index) => (
                <Star
                  key={index}
                  className={
                    index < item.rating!
                      ? "size-3.5 fill-amber-500 text-amber-500"
                      : "size-3.5 text-muted-foreground/30"
                  }
                  aria-hidden="true"
                />
              ))}
              <span className="ml-1">{item.rating.toFixed(1)}</span>
            </div>
          )}
        </div>

        <blockquote className="mt-4 text-sm leading-6 text-foreground">“{item.quote}”</blockquote>
      </div>

      <footer className="mt-6 border-t pt-4">
        <div className="flex items-center gap-3">
          {item.imageUrl ? (
            <img
              src={item.imageUrl}
              alt={`${item.organizationName} logo or authorized portrait`}
              referrerPolicy="no-referrer"
              loading="lazy"
              className="size-10 shrink-0 rounded-lg border object-cover"
            />
          ) : (
            <span
              className="inline-flex size-10 shrink-0 items-center justify-center rounded-lg border bg-muted text-muted-foreground"
              aria-hidden="true"
            >
              <Building2 className="size-4" />
            </span>
          )}
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-foreground">
              {item.authorName
                ? `${item.authorName} · ${item.organizationName}`
                : item.organizationName}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {[item.authorRole, item.organizationType, item.reviewDate]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
        </div>
        {item.isDemonstration && (
          <p className="mt-3 text-xs font-medium text-amber-700 dark:text-amber-400">
            Demonstration content — development preview only
          </p>
        )}
      </footer>
    </article>
  );
}

export function TestimonialsSection() {
  const configured = isApiConfigured();
  const isDevPreview = import.meta.env.DEV;
  const [viewMode, setViewMode] = useState<"grid" | "carousel">("grid");
  const [activeIndex, setActiveIndex] = useState(0);

  const query = useQuery({
    queryKey: ["public-site-content", "testimonials"],
    queryFn: () => publicApiRequest<PublicContentItem[]>("/public-site/testimonials"),
    enabled: configured,
    staleTime: 30_000,
    retry: false,
  });

  const liveTestimonials = useMemo(() => (query.data ?? []).map(parseCmsTestimonial), [query.data]);
  const usingDemoPreview = liveTestimonials.length === 0 && isDevPreview;
  const items =
    liveTestimonials.length > 0
      ? liveTestimonials
      : usingDemoPreview
        ? DEMONSTRATION_TESTIMONIALS
        : [];

  const safeIndex = items.length > 0 ? activeIndex % items.length : 0;

  return (
    <Section
      eyebrow="Client feedback"
      title="What Our Clients Say"
      intro="Feedback from schools, universities, businesses, corporate organizations and public and private institutions operating on OneCore."
      className="border-t"
    >
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">
          {liveTestimonials.length > 0
            ? `${liveTestimonials.length} published client ${liveTestimonials.length === 1 ? "testimonial" : "testimonials"}`
            : usingDemoPreview
              ? "Development preview active — clearly labelled sample cards shown until approved CMS testimonials are published."
              : "Only verified, organization-approved testimonials published through governance appear here."}
        </p>

        {items.length > 1 && (
          <div
            className="inline-flex items-center gap-1 rounded-lg border bg-muted/50 p-1"
            role="group"
            aria-label="Testimonial layout controls"
          >
            <button
              type="button"
              onClick={() => setViewMode("grid")}
              aria-pressed={viewMode === "grid"}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                viewMode === "grid"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Grid view
            </button>
            <button
              type="button"
              onClick={() => setViewMode("carousel")}
              aria-pressed={viewMode === "carousel"}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                viewMode === "carousel"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Carousel view
            </button>
          </div>
        )}
      </div>

      {query.isPending && configured ? (
        <p role="status" className="text-sm text-muted-foreground">
          Loading published testimonials…
        </p>
      ) : !configured && !usingDemoPreview ? (
        <ApiPendingNotice feature="Published client testimonials" />
      ) : query.isError && !usingDemoPreview ? (
        <EmptyNotice
          title="Could not load testimonials"
          body={describeApiError(query.error)}
          action={
            <Button variant="outline" onClick={() => void query.refetch()}>
              Retry
            </Button>
          }
        />
      ) : items.length === 0 ? (
        <EmptyNotice
          title="No approved testimonials published yet"
          body="Customer stories and institution endorsements are published here only after explicit organization permission and administrator approval."
        />
      ) : viewMode === "grid" ? (
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <TestimonialCard key={item.id} item={item} />
          ))}
        </div>
      ) : (
        <div className="space-y-4" aria-roledescription="carousel" aria-label="Client testimonials">
          <div aria-live="polite" className="mx-auto max-w-3xl">
            <TestimonialCard item={items[safeIndex]} />
          </div>
          <div className="flex items-center justify-center gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label="Previous testimonial"
              onClick={() => setActiveIndex((idx) => (idx - 1 + items.length) % items.length)}
            >
              <ChevronLeft className="size-4" />
              Previous
            </Button>
            <div className="flex items-center gap-1.5">
              {items.map((item, index) => (
                <button
                  key={item.id}
                  type="button"
                  aria-label={`Show testimonial ${index + 1} of ${items.length}`}
                  aria-current={index === safeIndex ? "true" : undefined}
                  onClick={() => setActiveIndex(index)}
                  className={`h-2.5 rounded-full transition-all ${
                    index === safeIndex
                      ? "w-6 bg-primary"
                      : "w-2.5 bg-muted-foreground/30 hover:bg-muted-foreground/50"
                  }`}
                />
              ))}
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label="Next testimonial"
              onClick={() => setActiveIndex((idx) => (idx + 1) % items.length)}
            >
              Next
              <ChevronRight className="size-4" />
            </Button>
          </div>
        </div>
      )}
    </Section>
  );
}
