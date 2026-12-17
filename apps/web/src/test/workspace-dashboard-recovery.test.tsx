import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceDashboardError } from "@/components/workspace/WorkspaceDashboardError";

describe("workspace dashboard error recovery", () => {
  it("shows a retry action and invokes it when selected", () => {
    const retry = vi.fn();
    render(
      <WorkspaceDashboardError
        message="Dashboard service is unavailable."
        retrying={false}
        onRetry={retry}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Dashboard service is unavailable.");
    fireEvent.click(screen.getByRole("button", { name: "Retry dashboard" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it("prevents duplicate retry while a dashboard request is in flight", () => {
    const retry = vi.fn();
    render(
      <WorkspaceDashboardError
        message="Dashboard service is unavailable."
        retrying
        onRetry={retry}
      />,
    );
    const button = screen.getByRole("button", { name: "Retrying…" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(retry).not.toHaveBeenCalled();
  });
});
