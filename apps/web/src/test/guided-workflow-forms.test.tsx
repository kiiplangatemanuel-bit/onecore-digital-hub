import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, setActiveOrganizationId } from "@/lib/api";
import { GuidedPayloadForm, resolveWorkflowActionPath } from "@/routes/app.$module";

function Harness({ initial }: { initial: string }) {
  const [value, setValue] = useState(initial);
  return <GuidedPayloadForm value={value} onChange={setValue} />;
}

describe("guided multi-line workflow forms", () => {
  it("edits numeric line fields and adds and removes line items", () => {
    render(<Harness initial={JSON.stringify({ lines: [{ product_id: 7, quantity: 2, unit_cost: "125.00" }] })} />);
    expect(screen.getByLabelText("Product Id")).toHaveValue(7);
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "5" } });
    expect(screen.getByLabelText("Quantity")).toHaveValue(5);

    fireEvent.click(screen.getByRole("button", { name: "Add Line" }));
    expect(screen.getAllByLabelText("Quantity")).toHaveLength(2);
    fireEvent.click(screen.getAllByRole("button", { name: "Remove" })[1]);
    expect(screen.getAllByLabelText("Quantity")).toHaveLength(1);
  });



  it("keeps UUID branch identifiers as text while treating employee manager IDs as optional numbers", () => {
    const onChange = vi.fn();
    render(<GuidedPayloadForm value={JSON.stringify({
      branch_id: "branch-uuid-001",
      manager_employee_id: null,
    })} onChange={onChange} />);

    const branch = screen.getByLabelText("Branch Id");
    const manager = screen.getByLabelText("Manager Employee Id");
    expect(branch).toHaveAttribute("type", "text");
    expect(branch).toHaveValue("branch-uuid-001");
    expect(manager).toHaveAttribute("type", "number");

    fireEvent.change(manager, { target: { value: "17" } });
    expect(JSON.parse(onChange.mock.calls.at(-1)![0])).toEqual({
      branch_id: "branch-uuid-001",
      manager_employee_id: 17,
    });

    fireEvent.change(manager, { target: { value: "" } });
    expect(JSON.parse(onChange.mock.calls.at(-1)![0])).toEqual({
      branch_id: "branch-uuid-001",
      manager_employee_id: null,
    });
  });

  it("renders nested cash-count controls as guided numeric inputs", () => {
    render(<Harness initial={JSON.stringify({ cash_count: { "100": 2, "500": 1 }, closing_cash: "700" })} />);
    expect(screen.getByLabelText("100")).toHaveValue(2);
    expect(screen.getByLabelText("500")).toHaveValue(1);
    expect(screen.getByLabelText("Closing Cash")).toHaveValue(700);
  });
});


describe("OneCore API path routing", () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); });

  it("does not double-prefix explicitly versioned finance API routes", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    setActiveOrganizationId("42");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), {
      status: 200, headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/api/v1/accounting/fx/rates");

    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/accounting/fx/rates",
      expect.objectContaining({ headers: expect.objectContaining({ "X-Organization-ID": "42" }) }),
    );
    setActiveOrganizationId(null);
  });

  it("continues to prefix relative module routes exactly once", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    const fetchMock = vi.fn().mockResolvedValue(new Response("[]", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/payroll/runs");

    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.onecore.test/api/v1/payroll/runs",
      expect.anything(),
    );
  });
});

describe("multi-record workflow action paths", () => {
  it("resolves candidate and interview IDs without confusing the two placeholders", () => {
    expect(resolveWorkflowActionPath(
      "/hr/workforce/candidates/{id}/interviews/{interview_id}/outcome",
      "42,interview-abc",
    )).toBe("/hr/workforce/candidates/42/interviews/interview-abc/outcome");
  });

  it("rejects missing IDs before sending a workflow request", () => {
    expect(() => resolveWorkflowActionPath(
      "/hr/workforce/candidates/{id}/interviews/{interview_id}/outcome",
      "42",
    )).toThrow("Enter candidate ID and interview ID separated by a comma");
  });
});
