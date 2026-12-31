import { StrictMode } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { HeroExample } from "./HeroExample";
import { ModesPipelineSection } from "./ModesPipelineSection";

const hero = vi.hoisted(() => ({
  create: vi.fn(),
  fake: {
    play: vi.fn(),
    pause: vi.fn(),
    restart: vi.fn(),
    dispose: vi.fn(),
  },
  finish: null as null | (() => void),
}));

vi.mock("./heroTimeline", () => ({
  createHeroTimeline: hero.create,
}));

let ioCallback: IntersectionObserverCallback | null = null;
const ioInstances: MockIntersectionObserver[] = [];

class MockIntersectionObserver implements IntersectionObserver {
  readonly root = null;
  readonly rootMargin = "";
  readonly scrollMargin = "";
  readonly thresholds: readonly number[] = [];
  disconnect = vi.fn();
  observe = vi.fn();
  unobserve = vi.fn();
  takeRecords = vi.fn(() => []);
  constructor(callback: IntersectionObserverCallback) {
    ioCallback = callback;
    ioInstances.push(this);
  }
}

type MediaListener = (event: MediaQueryListEvent) => void;
let reduceMatches = false;
const reduceListeners = new Set<MediaListener>();

function installMatchMedia() {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => {
      const reduced = query.includes("prefers-reduced-motion");
      const collection = {
        media: query,
        get matches() {
          return reduced ? reduceMatches : false;
        },
        onchange: null,
        addEventListener: (_type: string, listener: MediaListener) => {
          if (reduced) reduceListeners.add(listener);
        },
        removeEventListener: (_type: string, listener: MediaListener) => {
          if (reduced) reduceListeners.delete(listener);
        },
        addListener: () => {},
        removeListener: () => {},
        dispatchEvent: () => false,
      };
      return collection as MediaQueryList;
    }),
  );
}

function setReduced(value: boolean) {
  reduceMatches = value;
  act(() => {
    for (const listener of reduceListeners) {
      listener({ matches: value } as MediaQueryListEvent);
    }
  });
}

function setDocumentVisibility(state: "visible" | "hidden") {
  Object.defineProperty(document, "visibilityState", { configurable: true, value: state });
  Object.defineProperty(document, "hidden", { configurable: true, value: state === "hidden" });
  act(() => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

function observeView(isIntersecting: boolean, ratio = isIntersecting ? 1 : 0) {
  const target = document.querySelector("[data-hero-example]") as Element;
  act(() => {
    ioCallback?.(
      [
        {
          target,
          isIntersecting,
          intersectionRatio: ratio,
        } as IntersectionObserverEntry,
      ],
      {} as IntersectionObserver,
    );
  });
}

async function renderHeroAndEnter() {
  const result = render(<HeroExample />);
  observeView(true);
  await waitFor(() => expect(hero.create).toHaveBeenCalled());
  return result;
}

beforeEach(() => {
  reduceMatches = false;
  reduceListeners.clear();
  ioCallback = null;
  ioInstances.length = 0;
  hero.create.mockReset();
  for (const fn of Object.values(hero.fake)) fn.mockReset();
  hero.finish = null;
  hero.create.mockImplementation((_root: HTMLElement, finish: () => void) => {
    hero.finish = finish;
    return hero.fake;
  });

  vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
  installMatchMedia();
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  Object.defineProperty(document, "hidden", { configurable: true, value: false });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Hero playback", () => {
  it("waits for 60% visibility and pauses below that threshold", async () => {
    render(<HeroExample />);
    observeView(true, 0.15);
    await act(() => vi.dynamicImportSettled());
    expect(hero.create).not.toHaveBeenCalled();
    observeView(true, 0.6);
    await waitFor(() => expect(hero.fake.play).toHaveBeenCalledTimes(1));
    observeView(true, 0.59);
    expect(hero.fake.pause).toHaveBeenCalledTimes(1);
  });

  it("reduced motion presents the final comparison without loading GSAP", async () => {
    reduceMatches = true;
    installMatchMedia();
    const { container } = render(<HeroExample />);
    observeView(true);
    await act(async () => {
      await new Promise((resolve) => window.setTimeout(resolve, 20));
    });

    expect(hero.create).not.toHaveBeenCalled();
    expect(container.textContent).toContain("Can we meet Friday at four?");
    expect(container.querySelector("button")).toBeNull();
  });

  it("a failed import leaves the example readable", async () => {
    hero.create.mockImplementationOnce(() => {
      throw new Error("chunk failed");
    });
    const { container } = await renderHeroAndEnter();
    await act(async () => {
      await new Promise((resolve) => window.setTimeout(resolve, 20));
    });
    expect(container.textContent).toContain("Can we meet Friday at four?");
    expect(screen.queryByRole("button", { name: /example/ })).toBeNull();
  });

  it("ignores a late import after the visitor scrolls away", async () => {
    render(<HeroExample />);
    observeView(true);
    observeView(false);
    await act(() => vi.dynamicImportSettled());
    expect(hero.create).not.toHaveBeenCalled();
    observeView(true);
    await waitFor(() => expect(hero.create).toHaveBeenCalledTimes(1));
  });

  it("pause survives a visibility change", async () => {
    const { container } = await renderHeroAndEnter();
    expect(hero.fake.play).toHaveBeenCalledTimes(1);
    expect(container.textContent).toContain("Pause example");

    setDocumentVisibility("hidden");
    expect(hero.fake.pause).toHaveBeenCalledTimes(1);
    setDocumentVisibility("visible");
    expect(hero.fake.play).toHaveBeenCalledTimes(2);

    observeView(false);
    expect(hero.fake.pause).toHaveBeenCalledTimes(2);
    observeView(true);
    expect(hero.fake.play).toHaveBeenCalledTimes(3);

    fireEvent.click(screen.getByRole("button", { name: "Pause example" }));
    expect(hero.fake.pause).toHaveBeenCalledTimes(3);
    expect(screen.getByRole("button", { name: "Resume example" })).toBeTruthy();

    setDocumentVisibility("hidden");
    setDocumentVisibility("visible");
    expect(hero.fake.play).toHaveBeenCalledTimes(3);
    expect(hero.fake.pause).toHaveBeenCalledTimes(3);

    fireEvent.click(screen.getByRole("button", { name: "Resume example" }));
    expect(hero.fake.play).toHaveBeenCalledTimes(4);
  });

  it("changing to reduced motion disposes the timeline and re-enabling offers replay", async () => {
    await renderHeroAndEnter();
    expect(hero.fake.play).toHaveBeenCalledTimes(1);

    setReduced(true);
    expect(hero.fake.dispose).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /example/ })).toBeNull();

    setReduced(false);
    expect(screen.getByRole("button", { name: "Replay example" })).toBeTruthy();
    expect(hero.fake.play).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Replay example" }));
    await waitFor(() => expect(hero.create).toHaveBeenCalledTimes(2));
    expect(hero.fake.play).toHaveBeenCalledTimes(2);
  });

  it("an initially reduced preference offers replay instead of auto-playing when motion returns", async () => {
    reduceMatches = true;
    render(<HeroExample />);
    observeView(true);
    await act(async () => {
      await new Promise((resolve) => window.setTimeout(resolve, 20));
    });
    expect(hero.create).not.toHaveBeenCalled();
    expect(hero.fake.play).not.toHaveBeenCalled();

    setReduced(false);
    expect(screen.getByRole("button", { name: "Replay example" })).toBeTruthy();
    expect(hero.create).not.toHaveBeenCalled();
    expect(hero.fake.play).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Replay example" }));
    await waitFor(() => expect(hero.create).toHaveBeenCalledTimes(1));
    expect(hero.fake.play).toHaveBeenCalledTimes(1);
  });

  it("replay creates no overlapping timeline", async () => {
    await renderHeroAndEnter();
    expect(hero.create).toHaveBeenCalledTimes(1);
    expect(hero.fake.restart).not.toHaveBeenCalled();

    act(() => hero.finish?.());
    const replay = screen.getByRole("button", { name: "Replay example" });
    fireEvent.click(replay);

    expect(hero.create).toHaveBeenCalledTimes(1);
    expect(hero.fake.restart).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Pause example" })).toBeTruthy();
  });

  it("unmount cleans up in StrictMode", async () => {
    const { unmount } = render(
      <StrictMode>
        <HeroExample />
      </StrictMode>,
    );
    observeView(true);
    await waitFor(() => expect(hero.create).toHaveBeenCalled());
    unmount();

    expect(hero.fake.dispose).toHaveBeenCalled();
    expect(ioInstances.every((observer) => observer.disconnect.mock.calls.length > 0)).toBe(true);
  });
});

describe("Rapid state changes", () => {
  it("the last mode wins on rapid input", () => {
    render(<ModesPipelineSection />);
    fireEvent.change(screen.getByRole("combobox", { name: "Output language" }), {
      target: { value: "es" },
    });
    fireEvent.click(screen.getByRole("radio", { name: "Polish" }));
    fireEvent.click(screen.getByRole("radio", { name: "Professional" }));
    fireEvent.change(screen.getByRole("combobox", { name: "Output language" }), {
      target: { value: "de" },
    });

    expect((screen.getByRole("radio", { name: "Professional" }) as HTMLInputElement).checked).toBe(
      true,
    );
    expect(document.querySelector("[data-mode-result]")?.textContent).toBe(
      "Wäre ein Treffen am Freitag um vier für Sie möglich?",
    );
  });
});
