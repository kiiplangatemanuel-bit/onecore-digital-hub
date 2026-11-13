import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { GuidedPayloadForm } from "@/routes/app.$module";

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

  it("renders nested cash-count controls as guided numeric inputs", () => {
    render(<Harness initial={JSON.stringify({ cash_count: { "100": 2, "500": 1 }, closing_cash: "700" })} />);
    expect(screen.getByLabelText("100")).toHaveValue(2);
    expect(screen.getByLabelText("500")).toHaveValue(1);
    expect(screen.getByLabelText("Closing Cash")).toHaveValue(700);
  });
});
