/**
 * Tests for PageSkeleton and PageErrorBoundary.
 */

import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { PageErrorBoundary } from "@/components/layout/PageErrorBoundary";
import { PageSkeleton } from "@/components/layout/PageSkeleton";

const control = { shouldThrow: true };

function Bomb(): React.JSX.Element {
  if (control.shouldThrow) throw new Error("secret internal detail");
  return <p>Page content</p>;
}

describe("PageSkeleton", () => {
  it("renders an accessible loading status", () => {
    render(<PageSkeleton />);
    const status = screen.getByRole("status", { name: /loading page/i });
    expect(status).toHaveAttribute("aria-busy", "true");
  });
});

describe("PageErrorBoundary", () => {
  beforeEach(() => {
    control.shouldThrow = true;
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders children when nothing throws", () => {
    control.shouldThrow = false;
    render(
      <PageErrorBoundary resetKey="a">
        <Bomb />
      </PageErrorBoundary>,
    );
    expect(screen.getByText("Page content")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a friendly message without technical details", () => {
    render(
      <PageErrorBoundary resetKey="a">
        <Bomb />
      </PageErrorBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/couldn.t be shown/i);
    expect(screen.queryByText(/secret internal detail/)).not.toBeInTheDocument();
  });

  it("calls onRetry and re-renders children when Try again is clicked", () => {
    const onRetry = vi.fn();
    render(
      <PageErrorBoundary resetKey="a" onRetry={onRetry}>
        <Bomb />
      </PageErrorBoundary>,
    );
    control.shouldThrow = false;
    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Page content")).toBeInTheDocument();
  });

  it("resets when resetKey changes", () => {
    const { rerender } = render(
      <PageErrorBoundary resetKey="a">
        <Bomb />
      </PageErrorBoundary>,
    );
    expect(screen.getByRole("alert")).toBeInTheDocument();

    control.shouldThrow = false;
    rerender(
      <PageErrorBoundary resetKey="b">
        <Bomb />
      </PageErrorBoundary>,
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText("Page content")).toBeInTheDocument();
  });
});
