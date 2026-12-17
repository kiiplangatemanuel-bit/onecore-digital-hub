import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { PublicCatalogueState } from "./PublicCatalogueState";

describe("PublicCatalogueState", () => {
  it("shows responsive skeleton placeholders while the catalogue is loading", () => {
    render(
      <PublicCatalogueState
        configured
        loading
        error={null}
        products={undefined}
        onRetry={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Loading products")).toHaveAttribute("aria-busy", "true");
  });

  it("shows a useful error and retries the failed catalogue request", () => {
    const onRetry = vi.fn();
    render(
      <PublicCatalogueState
        configured
        loading={false}
        error={new ApiError("Service unavailable", 503)}
        products={undefined}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByText("We couldn't load the product catalogue")).toBeInTheDocument();
    expect(screen.getByText("Service unavailable")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("does not invent products when the published catalogue is empty", () => {
    render(
      <PublicCatalogueState
        configured
        loading={false}
        error={null}
        products={[]}
        onRetry={vi.fn()}
      />,
    );
    expect(screen.getByText("No products are published yet")).toBeInTheDocument();
  });

  it("explains when the public API is not configured", () => {
    render(
      <PublicCatalogueState
        configured={false}
        loading={false}
        error={null}
        products={undefined}
        onRetry={vi.fn()}
      />,
    );
    expect(screen.getByText("Catalogue is not connected")).toBeInTheDocument();
  });
});
