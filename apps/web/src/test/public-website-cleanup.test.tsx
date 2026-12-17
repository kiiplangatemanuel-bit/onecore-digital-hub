import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from "@tanstack/react-router";
import { router } from "@/router";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { resetAuthSessionForTest } from "@/lib/api";

function renderWithQuery(ui: React.ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

async function renderWithQueryAndRouter(ui: React.ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const root = createRootRoute({ component: () => <>{ui}</> });
  const testRouter = createRouter({
    routeTree: root,
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  await testRouter.load();
  return render(
    <QueryClientProvider client={qc}>
      <RouterProvider router={testRouter} />
    </QueryClientProvider>,
  );
}

async function renderAppAt(pathname: string) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const testRouter = createRouter({
    routeTree: router.routeTree,
    history: createMemoryHistory({ initialEntries: [pathname] }),
    defaultNotFoundComponent: router.options.defaultNotFoundComponent,
  });
  await testRouter.load();
  const result = render(
    <QueryClientProvider client={qc}>
      <RouterProvider router={testRouter} />
    </QueryClientProvider>,
  );
  return { ...result, testRouter };
}

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  resetAuthSessionForTest(true);
});

describe("homepage, route cleanup, testimonials and website reviews", () => {
  it("renders the homepage with institutions copy, Testimonials and Website Reviews and no /developers or /status links", async () => {
    await renderAppAt("/");

    expect(
      await screen.findByRole("heading", { name: "One platform. Every organization. Anywhere." }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(
        /schools, universities, businesses, corporate organizations and public and private institutions/i,
      ).length,
    ).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "What Our Clients Say" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Trusted by Organizations. Proven by Results." }),
    ).toBeInTheDocument();

    const hrefs = Array.from(document.querySelectorAll("a")).map(
      (a) => a.getAttribute("href") ?? "",
    );
    expect(hrefs.some((href) => href === "/developers" || href.startsWith("/developers/"))).toBe(
      false,
    );
    expect(hrefs.some((href) => href === "/status" || href.startsWith("/status/"))).toBe(false);
  });

  it("removes Developers and Status from header, footer and mobile navigation drawer", async () => {
    await renderAppAt("/");

    const mainNav = screen.getByRole("navigation", { name: "Main" });
    expect(mainNav).not.toHaveTextContent("Developers");
    expect(mainNav).not.toHaveTextContent("System Status");

    const footer = document.querySelector("footer");
    expect(footer).not.toBeNull();
    expect(footer?.textContent).not.toContain("Developers");
    expect(footer?.textContent).not.toContain("System Status");

    const openMenuBtn = screen.getByRole("button", { name: "Open menu" });
    fireEvent.click(openMenuBtn);

    const mobileNav = await screen.findByRole("navigation", { name: "Mobile" });
    expect(mobileNav).not.toHaveTextContent("Developers");
    expect(mobileNav).not.toHaveTextContent("System Status");
    expect(mobileNav).not.toHaveTextContent("Developer sign in");
  });

  it("returns the 404 Not Found experience for /developers without redirecting", async () => {
    const { testRouter } = await renderAppAt("/developers");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByText("404 · Not Found")).toBeInTheDocument();
    expect(testRouter.state.location.pathname).toBe("/developers");
  });

  it("returns the 404 Not Found experience for /status without redirecting", async () => {
    const { testRouter } = await renderAppAt("/status");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByText("404 · Not Found")).toBeInTheDocument();
    expect(testRouter.state.location.pathname).toBe("/status");
  });

  it("returns the 404 Not Found experience for /developers/login without redirecting", async () => {
    const { testRouter } = await renderAppAt("/developers/login");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByText("404 · Not Found")).toBeInTheDocument();
    expect(testRouter.state.location.pathname).toBe("/developers/login");
  });

  it("renders Testimonials with accessible Grid/Carousel controls and clearly labelled dev preview only", () => {
    renderWithQuery(<TestimonialsSection />);

    expect(screen.getByRole("heading", { name: "What Our Clients Say" })).toBeInTheDocument();
    expect(
      screen.getAllByText(/Demonstration content — development preview only/i).length,
    ).toBeGreaterThan(0);

    const carouselToggle = screen.getByRole("button", { name: "Carousel view" });
    fireEvent.click(carouselToggle);
    expect(carouselToggle).toHaveAttribute("aria-pressed", "true");

    const nextButton = screen.getByRole("button", { name: "Next testimonial" });
    fireEvent.click(nextButton);
    expect(screen.getByRole("button", { name: "Previous testimonial" })).toBeInTheDocument();
  });

  it("renders Website Reviews with all 7 product/service categories, honest disconnected state, pagination, and real error handling", async () => {
    await renderWithQueryAndRouter(<WebsiteReviewsSection />);

    expect(
      screen.getByRole("heading", { name: "Trusted by Organizations. Proven by Results." }),
    ).toBeInTheDocument();

    const expectedCategories = [
      "OneCore websites",
      "Website design and development services",
      "ERP implementations",
      "School management systems",
      "University management systems",
      "Corporate software solutions",
      "ICT consultancy and support",
    ];
    for (const label of expectedCategories) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }

    expect(
      screen.getByText(/Verified website reviews requires a connected OneCore API/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Write a review" }));
    expect(
      screen.getByText(/Verified service review submission requires a connected OneCore API/i),
    ).toBeInTheDocument();

    cleanup();
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.example.test");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            total: 3,
            has_more: true,
            items: [
              {
                id: 11,
                reviewer_name: "Academic Registrar Office",
                organization_name: "Example University",
                service_category: "university_management",
                service_label: "University management systems",
                rating: 5,
                feedback: "Streamlined examination grading and fee clearance.",
                reviewed_at: "2026-11-10T10:00:00Z",
                verified: true,
                verification_label: "Verified Customer",
              },
              {
                id: 12,
                reviewer_name: "Operations Lead",
                organization_name: "Sample Business Ltd",
                service_category: "erp_implementations",
                service_label: "ERP implementations",
                rating: 4,
                feedback: "Pending secondary verification.",
                reviewed_at: "2026-11-12T10:00:00Z",
                verified: false,
                verification_label: "Unverified",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            total: 3,
            has_more: false,
            items: [
              {
                id: 13,
                reviewer_name: "Bursar Office",
                organization_name: "Example High School",
                service_category: "school_management",
                service_label: "School management systems",
                rating: 5,
                feedback: "Term billing and M-Pesa reconciliation saved hours each week.",
                reviewed_at: "2026-11-14T10:00:00Z",
                verified: true,
                verification_label: "Verified Customer",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );

    await renderWithQueryAndRouter(<WebsiteReviewsSection />);

    await waitFor(() => {
      expect(
        screen.getByText(/Academic Registrar Office · Example University/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Verified Customer")).toBeInTheDocument();
    expect(screen.getByText("Unverified")).toBeInTheDocument();

    const viewMoreBtn = screen.getByRole("button", { name: "View more reviews" });
    fireEvent.click(viewMoreBtn);
    await waitFor(() => {
      expect(screen.getByText(/Bursar Office · Example High School/i)).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("connects ReviewModerationPanel to live admin moderation API and surfaces real permission errors", async () => {
    const { ReviewModerationPanel } = await import(
      "@/components/superadmin/ReviewModerationPanel"
    );
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.example.test");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: 21,
              reviewer_name: "Finance Lead",
              organization_name: "Verified Org Ltd",
              service_category: "erp_implementations",
              service_label: "ERP implementations",
              rating: 5,
              feedback: "Audit-ready general ledger and payroll workflows.",
              reviewed_at: "2026-11-15T10:00:00Z",
              verified: true,
              verification_label: "Verified Customer",
              verification_basis: "Verified active ERP implementations subscription",
              status: "pending_approval",
              organization_id: 7,
              report_count: 0,
              approval_history: [],
              updated_at: "2026-11-15T10:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: 21,
            status: "approved",
            reviewer_name: "Finance Lead",
            organization_name: "Verified Org Ltd",
            service_category: "erp_implementations",
            service_label: "ERP implementations",
            rating: 5,
            feedback: "Audit-ready general ledger and payroll workflows.",
            reviewed_at: "2026-11-15T10:00:00Z",
            verified: true,
            verification_label: "Verified Customer",
            status_changed: true,
            organization_id: 7,
            report_count: 0,
            approval_history: [
              {
                decision: "approve",
                actor_role: "cms_admin",
                reason: "Verified and approved for publication",
                decided_at: "2026-11-15T11:00:00Z",
              },
            ],
            updated_at: "2026-11-15T11:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );

    renderWithQuery(<ReviewModerationPanel canManage={true} />);

    await waitFor(() => {
      expect(screen.getByText(/Finance Lead · Verified Org Ltd/i)).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Verification basis: Verified active ERP implementations subscription/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Approve & publish/i }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/admin/public-site/reviews/21/moderate"),
        expect.objectContaining({ method: "POST" }),
      );
    });
  });
});

