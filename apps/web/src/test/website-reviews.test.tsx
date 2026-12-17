import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, reviewsApi, setAuthToken } from "@/lib/api";
import { TestimonialsSection } from "@/components/site/TestimonialsSection";
import { WebsiteReviewsSection } from "@/components/site/WebsiteReviewsSection";
import { ReviewModerationPanel } from "@/components/superadmin/ReviewModerationPanel";
import { canManagePlatformArea } from "@/components/superadmin/SuperadminWorkspace";

function renderWithQuery(node: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

describe("Website reviews and testimonials", () => {
  beforeEach(() => {
    vi.unstubAllEnvs();
    setAuthToken(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllEnvs();
    setAuthToken(null);
  });

  it("shows an honest not-connected notice for website reviews when API URL is unset", () => {
    renderWithQuery(<WebsiteReviewsSection />);
    expect(screen.getByText(/Verified website reviews\s+isn't connected yet/i)).toBeInTheDocument();
  });

  it("loads published reviews, paginates, submits verified review, and reports abuse", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");

    const listSpy = vi
      .spyOn(reviewsApi, "listPublic")
      .mockResolvedValueOnce({
        items: [
          {
            id: 11,
            reviewer_name: "School Bursar",
            organization_name: "Greenhill Academy",
            service_category: "school_management",
            service_label: "School management systems",
            rating: 5,
            feedback: "Automated fee statements and instant M-Pesa reconciliation.",
            reviewed_at: "2026-10-01T10:00:00Z",
            verified: true,
            verification_label: "Verified Customer",
          },
        ],
        total: 2,
        has_more: true,
      })
      .mockResolvedValueOnce({
        items: [
          {
            id: 12,
            reviewer_name: "Operations Lead",
            organization_name: "Savannah Logistics",
            service_category: "erp_implementations",
            service_label: "ERP implementations",
            rating: 4,
            feedback: "Multi-branch procurement controls deployed smoothly.",
            reviewed_at: "2026-10-02T10:00:00Z",
            verified: false,
            verification_label: "Unverified",
          },
        ],
        total: 2,
        has_more: false,
      });

    renderWithQuery(<WebsiteReviewsSection />);

    await waitFor(() => {
      expect(screen.getByText(/School Bursar · Greenhill Academy/)).toBeInTheDocument();
    });
    expect(screen.getByText("Verified Customer")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "View more reviews" }));
    await waitFor(() => {
      expect(screen.getByText(/Operations Lead · Savannah Logistics/)).toBeInTheDocument();
    });
    expect(listSpy).toHaveBeenCalledTimes(2);
    expect(screen.getByText("Unverified")).toBeInTheDocument();

    const reportSpy = vi.spyOn(reviewsApi, "report").mockResolvedValueOnce({
      reported: true,
      review_id: 11,
      report_id: 91,
    });
    const reportButtons = screen.getAllByRole("button", { name: "Report review" });
    fireEvent.click(reportButtons[0]);
    fireEvent.change(screen.getByPlaceholderText("Optional context for moderators"), {
      target: { value: "Needs date clarification" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit report" }));
    await waitFor(() => {
      expect(reportSpy).toHaveBeenCalledWith(11, "inaccurate_claim", "Needs date clarification");
      expect(screen.getByText("Report recorded for administrator review.")).toBeInTheDocument();
    });

    setAuthToken("valid-customer-token");
    vi.spyOn(api, "organizations").mockResolvedValueOnce([
      { id: 7, name: "Greenhill Academy", slug: "greenhill" },
    ]);
    const submitSpy = vi.spyOn(reviewsApi, "submit").mockResolvedValueOnce({
      id: 21,
      status: "pending_approval",
      verified: true,
      message: "Thank you. Your review has been queued for administrator moderation.",
    });

    fireEvent.click(screen.getByRole("button", { name: "Write a review" }));
    await waitFor(() => {
      expect(screen.getByLabelText("Organization")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Public reviewer name"), {
      target: { value: "Principal Office" },
    });
    fireEvent.change(screen.getByLabelText("Organization"), {
      target: { value: "7" },
    });
    fireEvent.change(screen.getByLabelText("Product or service reviewed"), {
      target: { value: "school_management" },
    });
    fireEvent.change(screen.getByLabelText("Written feedback"), {
      target: { value: "Reliable admissions, term billing and ledger visibility." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit for approval" }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith({
        organization_id: 7,
        organization_name: "Greenhill Academy",
        reviewer_display_name: "Principal Office",
        service_category: "school_management",
        rating: 5,
        feedback: "Reliable admissions, term billing and ledger visibility.",
      });
      expect(
        screen.getByText("Thank you. Your review has been queued for administrator moderation."),
      ).toBeInTheDocument();
    });
  });

  it("renders CMS-published testimonials when API returns live records", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify([
          {
            id: 5,
            section: "testimonials",
            title: "Kestrel University",
            slug: "kestrel-university",
            summary: JSON.stringify({
              organization_type: "University",
              author_name: "Dr. M. Kiprop",
              author_role: "Director of Finance",
              rating: 5,
            }),
            body: "Student clearance and GL reconciliation run seamlessly.",
            published_at: "2026-09-10T08:00:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderWithQuery(<TestimonialsSection />);
    await waitFor(() => {
      expect(screen.getByText(/Dr\. M\. Kiprop · Kestrel University/)).toBeInTheDocument();
    });
    expect(screen.getByText(/1 published client testimonial/)).toBeInTheDocument();
  });

  it("supports admin review moderation filtering, approval, editing, and 403 error handling", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    expect(canManagePlatformArea(["notices.read", "notices.publish"], "notices.publish")).toBe(
      true,
    );

    const adminListSpy = vi.spyOn(reviewsApi, "adminList").mockResolvedValue([
      {
        id: 99,
        reviewer_name: "Academic Registrar",
        organization_name: "Meridian University",
        service_category: "university_management",
        service_label: "University management systems",
        rating: 5,
        feedback: "Exam moderation and transcript approvals are audit-ready.",
        reviewed_at: "2026-10-05T09:00:00Z",
        verified: true,
        verification_label: "Verified Customer",
        verification_basis: "Verified active subscription",
        status: "pending_approval",
        organization_id: 42,
        report_count: 1,
        total_report_count: 1,
        last_report_reason: "inaccurate claim: Check campus count",
        approval_history: [],
        created_at: "2026-10-05T09:00:00Z",
        updated_at: "2026-10-05T09:00:00Z",
      },
    ]);
    const moderateSpy = vi
      .spyOn(reviewsApi, "adminModerate")
      .mockResolvedValue({ status: "approved" });

    renderWithQuery(<ReviewModerationPanel canManage />);

    await waitFor(() => {
      expect(screen.getByText(/Academic Registrar · Meridian University/)).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Latest open report: inaccurate claim: Check campus count/),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Moderation reason for review 99"), {
      target: { value: "Verified invoice and module entitlement" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Approve & publish/i }));

    await waitFor(() => {
      expect(moderateSpy).toHaveBeenCalledWith(
        99,
        "approve",
        "Verified invoice and module entitlement",
      );
    });

    adminListSpy.mockRejectedValueOnce(new ApiError("Insufficient platform permission", 403));
    fireEvent.change(screen.getByLabelText("Filter reviews by moderation status"), {
      target: { value: "reported" },
    });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Insufficient platform permission");
    });
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
