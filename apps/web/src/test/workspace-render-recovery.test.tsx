import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceRouteError } from "@/routes/app";

describe("organization workspace render recovery", () => {
  it("shows a standalone recovery screen and retries without clearing the session", () => {
    const reset = vi.fn();
    render(<WorkspaceRouteError error={new Error("internal detail")} reset={reset} />);

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Your organization workspace could not be displayed",
    );
    expect(screen.getByRole("alert")).not.toHaveTextContent("internal detail");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(reset).toHaveBeenCalledOnce();
  });
});
