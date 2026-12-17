import { describe, expect, it } from "vitest";
import { HR_WORKFLOW_STATUSES } from "@/routes/app.hr-workforce";

describe("HR workflow status options", () => {
  it("exposes the full initial and operational lifecycle for every workflow", () => {
    expect(HR_WORKFLOW_STATUSES).toEqual({
      candidates: [
        "draft",
        "applied",
        "screening",
        "shortlisted",
        "interview",
        "offered",
        "hired",
        "rejected",
        "withdrawn",
      ],
      contracts: ["draft", "pending_signature", "active", "renewal_due", "expired", "terminated"],
      onboarding: [
        "not_started",
        "in_progress",
        "awaiting_documents",
        "ready_for_work",
        "completed",
        "cancelled",
      ],
      shifts: ["draft", "published", "assigned", "completed", "cancelled"],
      reviews: [
        "draft",
        "self_assessment",
        "manager_review",
        "calibration",
        "acknowledged",
        "closed",
      ],
      training: ["planned", "enrolled", "in_progress", "completed", "failed", "cancelled"],
      disciplinary: [
        "open",
        "investigation",
        "hearing_scheduled",
        "decision_pending",
        "warning_issued",
        "appealed",
        "closed",
      ],
      "statutory-filings": [
        "draft",
        "review",
        "approved",
        "ready_to_submit",
        "submitted",
        "accepted",
        "rejected",
        "payment_pending",
        "paid",
        "reconciled",
      ],
      "payment-instructions": [
        "draft",
        "approved",
        "queued",
        "sent",
        "confirmed",
        "failed",
        "reversed",
      ],
    });
  });
});
