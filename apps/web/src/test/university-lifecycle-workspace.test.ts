import { describe, expect, it } from "vitest";
import { modules } from "@/routes/app.$module";

describe("P0 university student lifecycle workspace", () => {
  const resources = modules.school!.resources;
  const byId = (id: string) => resources.find((resource) => resource.id === id);

  it("exposes student service requests to the education workspace", () => {
    const item = byId("university-student-service-requests");
    expect(item?.endpoint).toBe("/education/service-requests");
    expect(item?.createPath).toBe("/education/students/me/service-requests");
  });

  it("exposes department clearance decisions with explicit approve, reject and waive actions", () => {
    const item = byId("university-department-clearances");
    expect(item?.endpoint).toBe("/education/clearances");
    expect(item?.actions?.map((action) => action.path)).toEqual([
      "/education/clearances/{id}/decision",
      "/education/clearances/{id}/decision",
      "/education/clearances/{id}/decision",
    ]);
  });

  it("exposes student application, registry review, independent award approval and transcript issue", () => {
    const item = byId("university-graduation-applications");
    expect(item?.createPath).toBe("/education/students/me/graduation-applications");
    expect(item?.actions?.map((action) => action.path)).toEqual([
      "/education/graduation-applications/{id}/decision",
      "/education/graduation-applications/{id}/award-approval",
      "/education/graduation-applications/{id}/transcripts",
    ]);
  });

  it("exposes transcript integrity verification to the student", () => {
    const item = byId("university-transcripts");
    expect(item?.endpoint).toBe("/education/students/me/transcripts");
    expect(item?.actions?.[0]?.path).toBe("/education/students/me/transcripts/{id}/verify");
  });
});
