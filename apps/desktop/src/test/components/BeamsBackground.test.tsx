/**
 * Unit tests for the BeamsBackground canvas component.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import { BeamsBackground } from "@/components/BeamsBackground";

const BEAM_COUNT = 18;
const motionState = vi.hoisted(() => ({ reduced: false }));

vi.mock("framer-motion", () => ({
  useReducedMotion: () => motionState.reduced,
}));

interface FakeContext {
  /** The object handed to the component; `filter` is mutated by it. */
  ctx: CanvasRenderingContext2D;
  drawImage: ReturnType<typeof vi.fn>;
  translate: ReturnType<typeof vi.fn>;
  fillRect: ReturnType<typeof vi.fn>;
  /** Value of `ctx.filter` at each `fillRect` call. */
  filterAtFill: string[];
}

let contexts: FakeContext[];
let frameCallbacks: Map<number, FrameRequestCallback>;
let nextFrameId: number;
let rafSpy: ReturnType<typeof vi.fn>;
let cancelSpy: ReturnType<typeof vi.fn>;
let hidden: boolean;

function makeContext(canvas: HTMLCanvasElement): CanvasRenderingContext2D {
  const drawImage = vi.fn();
  const translate = vi.fn();
  const filterAtFill: string[] = [];
  const fillRect = vi.fn(() => {
    filterAtFill.push(partial.filter ?? "");
  });
  const partial: Partial<CanvasRenderingContext2D> = {
    canvas,
    drawImage,
    translate,
    clearRect: vi.fn(),
    createLinearGradient: vi.fn(() => ({ addColorStop: vi.fn() })),
    setTransform: vi.fn(),
    rotate: vi.fn(),
    scale: vi.fn(),
    fillRect,
    filter: "",
    globalAlpha: 1,
    fillStyle: "",
  };
  // The component only touches the members above, so the partial fake stands in for the full API.
  const ctx = partial as CanvasRenderingContext2D;
  contexts.push({
    ctx,
    drawImage,
    translate,
    fillRect,
    filterAtFill,
  });
  return ctx;
}

/** The on-screen context: the only one that receives `translate` (via `draw`). */
function screenContext(): FakeContext {
  const found = contexts.find((c) => c.translate.mock.calls.length > 0);
  if (!found) throw new Error("no on-screen context drew");
  return found;
}

/** `translate` y-values of the first beam for each completed draw pass. */
function firstBeamYs(): number[] {
  const calls = screenContext().translate.mock.calls as number[][];
  const ys: number[] = [];
  for (let i = 0; i < calls.length; i += BEAM_COUNT) ys.push(calls[i]?.[1] ?? Number.NaN);
  return ys;
}

/** Runs the currently scheduled frame callback (if any) with the given timestamp. */
function runFrame(now: number): void {
  const entry = [...frameCallbacks.entries()][0];
  if (!entry) throw new Error("no frame scheduled");
  frameCallbacks.delete(entry[0]);
  entry[1](now);
}

function setHidden(value: boolean): void {
  hidden = value;
  document.dispatchEvent(new Event("visibilitychange"));
}

/** Draw calls onto the visible (on-screen) canvas. */
function screenDraws(): number {
  return contexts.filter((c) => c.drawImage.mock.calls.length > 0).reduce(
    (sum, c) => sum + c.drawImage.mock.calls.length,
    0,
  );
}

beforeEach(() => {
  motionState.reduced = false;
  contexts = [];
  frameCallbacks = new Map();
  nextFrameId = 1;
  hidden = false;

  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (
    this: HTMLCanvasElement,
  ) {
    return makeContext(this);
  });

  rafSpy = vi.fn((cb: FrameRequestCallback) => {
    const id = nextFrameId++;
    frameCallbacks.set(id, cb);
    return id;
  });
  cancelSpy = vi.fn((id: number) => {
    frameCallbacks.delete(id);
  });
  vi.stubGlobal("requestAnimationFrame", rafSpy);
  vi.stubGlobal("cancelAnimationFrame", cancelSpy);
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("BeamsBackground", () => {
  it("renders a decorative canvas without crashing", () => {
    const { container } = render(<BeamsBackground />);
    const canvas = container.querySelector("canvas");
    expect(canvas).toBeInTheDocument();
    expect(canvas).toHaveAttribute("aria-hidden", "true");
  });

  it("does not apply a CSS blur filter to the canvas", () => {
    const { container } = render(<BeamsBackground />);
    expect(container.querySelector("canvas")?.style.filter).toBe("");
  });

  it("starts the animation loop when motion is allowed", () => {
    render(<BeamsBackground />);
    expect(rafSpy).toHaveBeenCalledTimes(1);
  });

  it("draws one static frame and never starts rAF when reduced motion is on", () => {
    motionState.reduced = true;
    render(<BeamsBackground />);
    expect(rafSpy).not.toHaveBeenCalled();
    expect(screenDraws()).toBeGreaterThan(0);
  });

  it("cancels the pending frame on unmount", () => {
    const { unmount } = render(<BeamsBackground />);
    const scheduledId = rafSpy.mock.results[0]?.value as number;
    unmount();
    expect(cancelSpy).toHaveBeenCalledWith(scheduledId);
    expect(frameCallbacks.size).toBe(0);
  });

  it("cancels rAF when the document becomes hidden and resumes when visible", () => {
    render(<BeamsBackground />);
    const scheduledId = rafSpy.mock.results[0]?.value as number;

    setHidden(true);
    expect(cancelSpy).toHaveBeenCalledWith(scheduledId);
    expect(frameCallbacks.size).toBe(0);

    rafSpy.mockClear();
    setHidden(false);
    expect(rafSpy).toHaveBeenCalledTimes(1);
    expect(frameCallbacks.size).toBe(1);
  });

  it("does not start rAF when mounted while the document is hidden", () => {
    hidden = true;
    render(<BeamsBackground />);
    expect(rafSpy).not.toHaveBeenCalled();
  });

  it("skips frames arriving less than 33 ms after the last drawn frame", () => {
    render(<BeamsBackground />);
    runFrame(1000);
    const drawsAfterFirst = screenDraws();
    expect(drawsAfterFirst).toBeGreaterThan(0);

    runFrame(1016);
    expect(screenDraws()).toBe(drawsAfterFirst);

    runFrame(1034);
    expect(screenDraws()).toBeGreaterThan(drawsAfterFirst);
  });

  it("pre-renders sprites once instead of filtering per frame", () => {
    render(<BeamsBackground />);
    const onScreen = contexts[0];
    if (!onScreen) throw new Error("no context created");
    runFrame(1000);
    runFrame(1040);
    expect(onScreen.ctx.filter).toBe("");
    expect(onScreen.drawImage).toHaveBeenCalled();
  });

  it("applies the blur on the offscreen sprite context before drawing the beam", () => {
    render(<BeamsBackground />);
    const sprites = contexts.filter((c) => c.fillRect.mock.calls.length > 0);
    expect(sprites).toHaveLength(BEAM_COUNT);
    for (const sprite of sprites) {
      expect(sprite.filterAtFill).toHaveLength(1);
      expect(sprite.filterAtFill[0]).toMatch(/^blur\([\d.]+px\)$/);
    }
  });

  it("scales beam movement by elapsed time and caps it", () => {
    vi.spyOn(Math, "random").mockReturnValue(0.5);
    render(<BeamsBackground />);
    runFrame(1000); // first frame: exactly one reference (16.7 ms) step
    runFrame(1033.4); // ~2 reference steps
    runFrame(2033.4); // 1 s gap: capped at 3 steps

    const [y0, y1, y2, y3] = firstBeamYs();
    if (y0 === undefined || y1 === undefined || y2 === undefined || y3 === undefined) {
      throw new Error("expected four draw passes");
    }
    const base = y0 - y1;
    expect(base).toBeGreaterThan(0);
    expect((y1 - y2) / base).toBeCloseTo(2, 1);
    expect((y2 - y3) / base).toBeCloseTo(3, 5);
  });

  describe("resize", () => {
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    it("rebuilds sprites once after a burst of resize events", () => {
      render(<BeamsBackground />);
      const before = contexts.length;

      window.dispatchEvent(new Event("resize"));
      vi.advanceTimersByTime(100);
      window.dispatchEvent(new Event("resize"));
      vi.advanceTimersByTime(100);
      window.dispatchEvent(new Event("resize"));
      expect(contexts.length).toBe(before);

      vi.advanceTimersByTime(150);
      expect(contexts.length).toBe(before + BEAM_COUNT);
    });

    it("does not rebuild after unmount", () => {
      const { unmount } = render(<BeamsBackground />);
      const before = contexts.length;
      window.dispatchEvent(new Event("resize"));
      unmount();
      vi.advanceTimersByTime(500);
      expect(contexts.length).toBe(before);
    });
  });
});
