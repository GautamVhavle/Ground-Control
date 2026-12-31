import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Header } from "./Header";
import { Landing } from "./Landing";

class MockIntersectionObserver implements IntersectionObserver {
  readonly root = null;
  readonly rootMargin = "";
  readonly scrollMargin = "";
  readonly thresholds: readonly number[] = [];
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords(): IntersectionObserverEntry[] {
    return [];
  }
}

beforeEach(() => {
  vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState({}, "", "/");
});

describe("Landing structure and navigation", () => {
  it("renders one main and unique fragment targets", () => {
    window.history.replaceState({}, "", "/");
    render(<Landing />);

    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(document.querySelector("main")?.id).toBe("main-content");
    for (const id of ["dictate", "modes", "voice", "privacy", "faq", "get-started"]) {
      expect(document.querySelectorAll(`#${id}`)).toHaveLength(1);
    }

    const skip = screen.getByRole("link", { name: "Skip to content" });
    const main = document.querySelector("main") as HTMLElement;
    expect(skip.getAttribute("href")).toBe("#main-content");
    expect(skip.compareDocumentPosition(main) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("mobile Escape restores the trigger", () => {
    render(<Header />);
    const trigger = screen.getByRole("button", { name: "Open menu" });
    trigger.focus();
    fireEvent.click(trigger);
    expect(screen.getByRole("button", { name: "Close menu" }).getAttribute("aria-expanded")).toBe(
      "true",
    );

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.getByRole("button", { name: "Open menu" }).getAttribute("aria-expanded")).toBe(
      "false",
    );
    expect(document.activeElement).toBe(trigger);
  });

  it("resolves an initial #privacy after mount", async () => {
    window.history.replaceState({}, "", "/#privacy");
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;

    render(<Landing />);

    await waitFor(() => expect(scrollIntoView).toHaveBeenCalled());
    expect(document.querySelector("#privacy")?.getAttribute("tabindex")).toBe("-1");
  });

  it("ignores unknown fragments", async () => {
    window.history.replaceState({}, "", "/#not-a-section");
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;

    render(<Landing />);
    await act(async () => {
      await new Promise((resolve) => window.setTimeout(resolve, 20));
    });

    expect(scrollIntoView).not.toHaveBeenCalled();
  });
});

describe("Header", () => {
  it("uses real fragment links and closes the mobile menu on selection", async () => {
    render(<Header />);
    for (const href of ["#dictate", "#modes", "#voice", "#privacy", "#faq"]) {
      expect(document.querySelector(`a[href="${href}"]`)).toBeTruthy();
    }

    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    const mobile = document.querySelector("#mobile-nav");
    expect(mobile).toBeTruthy();

    fireEvent.click(mobile?.querySelector('a[href="#modes"]') as HTMLAnchorElement);
    await waitFor(() => expect(document.querySelector("#mobile-nav")).toBeNull());
  });
});
