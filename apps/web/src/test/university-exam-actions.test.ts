import { describe, expect, it } from "vitest";
import { resolveWorkflowActionPath } from "../routes/app.$module";

describe("university examination workspace actions", () => {
  it("resolves an examination ID for candidate registration and results publication", () => {
    expect(resolveWorkflowActionPath("/education/examinations/{id}/registrations", "42")).toBe(
      "/education/examinations/42/registrations",
    );
    expect(resolveWorkflowActionPath("/education/examinations/{id}/publish", "42")).toBe(
      "/education/examinations/42/publish",
    );
  });

  it("resolves both assessment and mark IDs for independent moderation", () => {
    expect(
      resolveWorkflowActionPath(
        "/education/examinations/assessments/{id}/moderation/{mark_id}",
        "17, 93",
      ),
    ).toBe("/education/examinations/assessments/17/moderation/93");
    expect(() =>
      resolveWorkflowActionPath(
        "/education/examinations/assessments/{id}/moderation/{mark_id}",
        "17",
      ),
    ).toThrow("Enter assessment ID and mark ID separated by a comma");
  });
});
