/**
 * Unit tests for SplashScreen - dismissal is driven by the connection store
 * with a minimum and a maximum display time.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { LazyMotion, domMax } from "framer-motion";

import {
  FADE_OUT_MS,
  SPLASH_MAX_MS,
  SPLASH_MIN_MS,
  SplashScreen,
} from "@/components/SplashScreen";
import { useConnectionStore } from "@/stores/connection";

function renderSplash(onDone: () => void): ReturnType<typeof render> {
  return render(
    <LazyMotion features={domMax} strict>
      <SplashScreen onDone={onDone} />
    </LazyMotion>,
  );
}

/**
 * Advances fake timers and lets React flush the resulting effects between
 * each timer callback, so cascading `useEffect` chains settle at the
 * virtual time the underlying timer actually fired (not the time the
 * whole advance call ends).
 */
async function advance(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  useConnectionStore.setState({ status: "disconnected", backendState: "unknown" });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("SplashScreen", () => {
  it("renders the labelled logo and title", () => {
    renderSplash(vi.fn());
    expect(screen.getByRole("img", { name: "Ground Control" })).toBeInTheDocument();
    expect(screen.getByText("Ground Control")).toBeInTheDocument();
  });

  it("dismisses at the minimum time when the backend is already connected", async () => {
    useConnectionStore.setState({ status: "connected", backendState: "running" });
    const onDone = vi.fn();
    renderSplash(onDone);

    await advance(SPLASH_MIN_MS + FADE_OUT_MS - 1);
    expect(onDone).not.toHaveBeenCalled();
    await advance(1);
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("waits for the connection when the backend is not up yet", async () => {
    const onDone = vi.fn();
    renderSplash(onDone);

    await advance(SPLASH_MIN_MS + 2_000 + FADE_OUT_MS);
    expect(onDone).not.toHaveBeenCalled();

    act(() => {
      useConnectionStore.setState({ status: "connected" });
    });
    await advance(FADE_OUT_MS);
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("dismisses after the minimum time when the connection arrives early", async () => {
    const onDone = vi.fn();
    renderSplash(onDone);

    act(() => {
      useConnectionStore.setState({ status: "connected" });
    });
    await advance(SPLASH_MIN_MS - 1);
    expect(screen.getByRole("img", { name: "Ground Control" }).parentElement).toHaveStyle({
      opacity: "1",
    });
    expect(onDone).not.toHaveBeenCalled();
    await advance(FADE_OUT_MS);
    expect(onDone).not.toHaveBeenCalled();
    await advance(1);
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("dismisses at the maximum time even if the backend never connects", async () => {
    const onDone = vi.fn();
    renderSplash(onDone);

    await advance(SPLASH_MAX_MS - 1);
    expect(onDone).not.toHaveBeenCalled();
    await advance(1);
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("does not reappear or call onDone twice when the backend drops afterwards", async () => {
    useConnectionStore.setState({ status: "connected", backendState: "running" });
    const onDone = vi.fn();
    renderSplash(onDone);
    await advance(SPLASH_MIN_MS);

    act(() => {
      useConnectionStore.setState({ status: "disconnected" });
    });
    await advance(SPLASH_MAX_MS * 2);
    expect(onDone).toHaveBeenCalledTimes(1);
  });
});
