import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";

describe("canonical workspace sidebar", () => {
  it("exposes only the workspace overview entry", () => {
    render(<WorkspaceSidebar />);
    expect(screen.getByRole("link", { name: "Workspace overview" })).toHaveAttribute("href", "/app");
    expect(screen.queryByText(/Your modules/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Finance & Accounting" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Inventory" })).not.toBeInTheDocument();
  });
});
