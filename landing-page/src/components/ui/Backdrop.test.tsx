import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AmbientGlow, SiteBackdrop, SpotlightCard } from "./Backdrop";

describe("SpotlightCard", () => {
  it("renders its children above the spotlight layer", () => {
    render(<SpotlightCard>Hello there</SpotlightCard>);
    expect(screen.getByText("Hello there")).toBeTruthy();
  });

  it("moves the spotlight to the pointer position", () => {
    const { container } = render(<SpotlightCard>Card body</SpotlightCard>);
    const card = container.firstElementChild as HTMLElement;

    fireEvent.mouseMove(card, { clientX: 120, clientY: 80 });

    expect(card.style.getPropertyValue("--spot-x")).toBe("120px");
    expect(card.style.getPropertyValue("--spot-y")).toBe("80px");
  });
});

describe("decorative backdrops", () => {
  it("renders the page grid and grain without exposing them to assistive tech", () => {
    const { container } = render(<SiteBackdrop />);
    const layers = container.querySelectorAll("[aria-hidden='true']");
    expect(layers).toHaveLength(2);
  });

  it("renders the ambient glow as a hidden decoration", () => {
    const { container } = render(<AmbientGlow className="h-10 w-10" />);
    const glow = container.firstElementChild as HTMLElement;
    expect(glow.getAttribute("aria-hidden")).toBe("true");
    expect(glow.className).toContain("h-10");
  });
});
