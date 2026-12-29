/** Tests for the shared page frame and heading. */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";

describe("PageShell", () => {
  it("uses the standard width and spacing by default", () => {
    const { container } = render(<PageShell><p>Content</p></PageShell>);
    const shell = container.querySelector("[data-page-shell]");
    expect(shell).toHaveClass("max-w-[900px]", "gap-5", "py-4");
  });

  it("supports the wider History frame and fill mode", () => {
    const { container } = render(
      <PageShell width="history" spacing="compact" fill><p>History</p></PageShell>,
    );
    const shell = container.querySelector("[data-page-shell]");
    expect(shell).toHaveClass("max-w-[980px]", "gap-4", "h-[calc(100vh-56px)]");
  });
});

describe("PageHeader", () => {
  it("renders a single accessible page heading and actions", () => {
    render(
      <PageHeader
        title="Translation"
        description="Translate transcriptions."
        actions={<button type="button">Action</button>}
      />,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Translation" })).toBeInTheDocument();
    expect(screen.getByText("Translate transcriptions.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Action" })).toBeInTheDocument();
  });
});
