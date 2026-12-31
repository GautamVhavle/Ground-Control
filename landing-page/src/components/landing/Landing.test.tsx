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
  Reflect.deleteProperty(document, "fonts");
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
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);

    render(<Landing />);

    await waitFor(() => expect(scrollTo).toHaveBeenCalled());
    expect(document.querySelector("#privacy")?.getAttribute("tabindex")).toBe("-1");
    expect(document.activeElement?.id).toBe("privacy");
  });

  it("focuses the target when the fragment changes", () => {
    render(<Landing />);
    window.history.replaceState({}, "", "/#modes");
    act(() => {
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    expect(document.activeElement?.id).toBe("modes");
    expect(document.querySelector("#modes")?.getAttribute("tabindex")).toBe("-1");
  });

  it("preserves a user scroll when fonts finish loading after deep-link alignment", async () => {
    window.history.replaceState({}, "", "/#privacy");
    let finishFonts: () => void = () => undefined;
    Object.defineProperty(document, "fonts", {
      configurable: true,
      value: {
        ready: new Promise<void>((resolve) => {
          finishFonts = resolve;
        }),
      },
    });
    let currentScroll = 0;
    vi.spyOn(window, "scrollY", "get").mockImplementation(() => currentScroll);
    const scrollTo = vi
      .spyOn(window, "scrollTo")
      .mockImplementation((options?: ScrollToOptions | number) => {
        if (typeof options === "object") currentScroll = options.top ?? 0;
      });

    render(<Landing />);
    await waitFor(() => expect(scrollTo).toHaveBeenCalledTimes(1));

    currentScroll = 200;
    await act(async () => {
      finishFonts();
      await Promise.resolve();
    });
    await act(async () => {
      await new Promise((resolve) => window.setTimeout(resolve, 20));
    });

    expect(scrollTo).toHaveBeenCalledTimes(1);
  });

  it("ignores unknown fragments", async () => {
    window.history.replaceState({}, "", "/#not-a-section");
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);

    render(<Landing />);
    await act(async () => {
      await new Promise((resolve) => window.setTimeout(resolve, 20));
    });

    expect(scrollTo).not.toHaveBeenCalled();
  });
});

describe("Header", () => {
  it("marks the section being read without adding a browser history entry", () => {
    let notify: IntersectionObserverCallback | undefined;
    vi.stubGlobal(
      "IntersectionObserver",
      class extends MockIntersectionObserver {
        constructor(callback: IntersectionObserverCallback) {
          super();
          notify = callback;
        }
      },
    );
    render(
      <div className="gc-home">
        <Header />
        <main>
          <section id="voice" />
        </main>
      </div>,
    );
    const section = document.getElementById("voice")!;
    const voice = screen.getByRole("link", { name: "Voice" });
    const rect = vi.spyOn(section, "getBoundingClientRect");
    const update = () => act(() => notify?.([], new MockIntersectionObserver()));
    rect.mockReturnValue(new DOMRect(0, 88, 600, 300));
    update();
    expect(voice.getAttribute("aria-current")).toBe("location");
    rect.mockReturnValue(new DOMRect(0, -500, 600, 300));
    update();
    expect(voice.hasAttribute("aria-current")).toBe(false);
    expect(window.location.hash).toBe("");
  });

  it("makes the closing menu immediately inert and exposes the source on desktop", () => {
    render(<Header />);
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    const nav = document.getElementById("mobile-nav")!;
    expect(nav.hasAttribute("inert")).toBe(false);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(!nav.isConnected || nav.hasAttribute("inert")).toBe(true);
    expect(screen.getByRole("link", { name: "Source code on GitHub" }).getAttribute("href")).toBe(
      "https://github.com/GautamVhavle/Ground-Control",
    );
  });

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

  it("closes the mobile menu when the pointer goes outside the header", async () => {
    render(<Header />);
    const trigger = screen.getByRole("button", { name: "Open menu" });
    fireEvent.click(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");

    fireEvent.pointerDown(document.body);

    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    await waitFor(() => expect(document.querySelector("#mobile-nav")).toBeNull());
  });
});
