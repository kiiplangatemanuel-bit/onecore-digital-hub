import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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



  it("loads branch and reporting-manager references instead of asking users to type IDs", async () => {
    vi.stubEnv("VITE_ONECORE_API_URL", "https://api.onecore.test");
    setActiveOrganizationId("42");
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      const data = url.endsWith("/branches")
        ? [{ id: "branch-uuid-001", code: "HQ", name: "Head Office" }]
        : url.endsWith("/workflows/departments")
          ? [{ id: 31, code: "FIN", name: "Finance" }]
          : [{ id: 17, employee_number: "MGR-017", first_name: "Morgan", last_name: "Manager" }];
      return Promise.resolve(new Response(JSON.stringify(data), {
        status: 200, headers: { "Content-Type": "application/json" },
      }));
    });
    vi.stubGlobal("fetch", fetchMock);
    const onChange = vi.fn();
    render(<GuidedPayloadForm value={JSON.stringify({
      branch_id: null,
      department_record_id: null,
      manager_employee_id: null,
    })} onChange={onChange} />);

    const branch = screen.getByLabelText("Branch Id");
    const department = screen.getByLabelText("Department Record Id");
    const manager = screen.getByLabelText("Manager Employee Id");
    await waitFor(() => expect(screen.getByRole("option", { name: "HQ · Head Office" })).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("option", { name: "FIN · Finance" })).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("option", { name: "MGR-017 · Morgan · Manager" })).toBeInTheDocument());

    fireEvent.change(branch, { target: { value: "branch-uuid-001" } });
    expect(JSON.parse(onChange.mock.calls.at(-1)![0]).branch_id).toBe("branch-uuid-001");
    fireEvent.change(department, { target: { value: "31" } });
    expect(JSON.parse(onChange.mock.calls.at(-1)![0]).department_record_id).toBe(31);
    fireEvent.change(manager, { target: { value: "17" } });
    expect(JSON.parse(onChange.mock.calls.at(-1)![0]).manager_employee_id).toBe(17);
    fireEvent.change(manager, { target: { value: "" } });
    expect(JSON.parse(onChange.mock.calls.at(-1)![0]).manager_employee_id).toBeNull();
    setActiveOrganizationId(null);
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


describe("procurement requisition conversion action path", () => {
  it("resolves the backend requisition_id placeholder from the record ID field", () => {
    expect(resolveWorkflowActionPath(
      "/procurement/requisitions/{requisition_id}/convert-to-order",
      "314",
    )).toBe("/procurement/requisitions/314/convert-to-order");
  });
});


describe("procurement landed-cost action paths", () => {
  it("resolves the receipt ID placeholder", () => {
    expect(resolveWorkflowActionPath(
      "/procurement/goods-receipts/{receipt_id}/landed-costs",
      "52",
    )).toBe("/procurement/goods-receipts/52/landed-costs");
  });

  it("resolves the landed-cost ID placeholder", () => {
    expect(resolveWorkflowActionPath(
      "/procurement/landed-costs/{landed_cost_id}/capitalize",
      "93",
    )).toBe("/procurement/landed-costs/93/capitalize");
  });
});


describe("workflow action path resolution for domain-specific IDs", () => {
  it("resolves employee, leave, attendance and payroll identifiers", () => {
    expect(resolveWorkflowActionPath("/hr/employees/{employee_id}/leave", "21"))
      .toBe("/hr/employees/21/leave");
    expect(resolveWorkflowActionPath("/hr/leave-requests/{request_id}/decision", "22"))
      .toBe("/hr/leave-requests/22/decision");
    expect(resolveWorkflowActionPath("/hr/attendance/{attendance_id}/decision", "23"))
      .toBe("/hr/attendance/23/decision");
    expect(resolveWorkflowActionPath("/payroll/runs/{run_id}/approve", "24"))
      .toBe("/payroll/runs/24/approve");
  });

  it("resolves POS payment, refund, device and conflict identifiers", () => {
    expect(resolveWorkflowActionPath("/pos/payments/{payment_id}/terminal/status", "31"))
      .toBe("/pos/payments/31/terminal/status");
    expect(resolveWorkflowActionPath("/pos/refunds/{refund_id}/terminal/execute", "32"))
      .toBe("/pos/refunds/32/terminal/execute");
    expect(resolveWorkflowActionPath("/pos/devices/{device_id}/approve", "33"))
      .toBe("/pos/devices/33/approve");
    expect(resolveWorkflowActionPath("/pos/conflicts/{conflict_id}/resolve", "34"))
      .toBe("/pos/conflicts/34/resolve");
  });

  it("keeps parent and child identifiers distinct", () => {
    expect(resolveWorkflowActionPath("/hr/workforce/candidates/{candidate_id}/interviews/{interview_id}/outcome", "41,42"))
      .toBe("/hr/workforce/candidates/41/interviews/42/outcome");
    expect(resolveWorkflowActionPath("/procurement/supplier-statements/{id}/lines/{line_id}/match", "51,52"))
      .toBe("/procurement/supplier-statements/51/lines/52/match");
    expect(resolveWorkflowActionPath("/hr/workforce/candidates/{record_id}/interviews/{interview_id}/outcome", "61,62"))
      .toBe("/hr/workforce/candidates/61/interviews/62/outcome");
  });

  it("requires all path identifiers before issuing a request", () => {
    expect(() => resolveWorkflowActionPath("/hr/employees/{employee_id}/leave", "")).toThrow();
    expect(() => resolveWorkflowActionPath("/hr/workforce/candidates/{candidate_id}/interviews/{interview_id}/outcome", "41")).toThrow();
  });
});


describe("POS and HR workflow action routing", () => {
  it("resolves POS refund IDs without changing the method-specific action", () => {
    expect(resolveWorkflowActionPath("/pos/refunds/{id}/verify-settlement", "81"))
      .toBe("/pos/refunds/81/verify-settlement");
  });

  it("resolves HR employee, leave and attendance approval IDs", () => {
    expect(resolveWorkflowActionPath("/hr/employees/{id}/employment-status", "17"))
      .toBe("/hr/employees/17/employment-status");
    expect(resolveWorkflowActionPath("/hr/leave-requests/{id}/decision", "21"))
      .toBe("/hr/leave-requests/21/decision");
    expect(resolveWorkflowActionPath("/hr/attendance/{id}/decision", "34"))
      .toBe("/hr/attendance/34/decision");
  });
});
