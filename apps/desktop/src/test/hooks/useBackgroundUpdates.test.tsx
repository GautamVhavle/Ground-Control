/** Tests for delayed, quiet background update checks and auto-download. */

import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  UPDATE_CHECK_INTERVAL_MS,
  UPDATE_STARTUP_DELAY_MS,
  useBackgroundUpdates,
} from "@/hooks/useBackgroundUpdates";
import { useUpdatesStore } from "@/stores/updates";
import { createFakeUpdater, UPDATE_INFO, type FakeUpdater } from "@/test/lib/fakeUpdater";

let fake: FakeUpdater;

beforeEach(() => {
  vi.useFakeTimers();
  useUpdatesStore.getState().reset();
  fake = createFakeUpdater();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useBackgroundUpdates", () => {
  it("waits for startup, downloads an available version, then repeats", async () => {
    fake.checkForUpdate.mockResolvedValue(UPDATE_INFO);
    renderHook(() => useBackgroundUpdates(true, fake.service));

    expect(fake.checkForUpdate).not.toHaveBeenCalled();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UPDATE_STARTUP_DELAY_MS);
    });
    expect(fake.checkForUpdate).toHaveBeenCalledOnce();
    expect(fake.downloadUpdate).toHaveBeenCalledOnce();
    expect(useUpdatesStore.getState().status).toBe("ready");
  });

  it("checks again six hours later while no update is pending", async () => {
    fake.checkForUpdate.mockResolvedValue(null);
    renderHook(() => useBackgroundUpdates(true, fake.service));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(UPDATE_STARTUP_DELAY_MS);
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UPDATE_CHECK_INTERVAL_MS);
    });
    expect(fake.checkForUpdate).toHaveBeenCalledTimes(2);
  });

  it("does nothing when disabled or outside Tauri", async () => {
    const unavailable = createFakeUpdater(false);
    const enabled = renderHook(() => useBackgroundUpdates(true, unavailable.service));
    const disabled = renderHook(() => useBackgroundUpdates(false, fake.service));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UPDATE_STARTUP_DELAY_MS + 10);
    });
    expect(unavailable.checkForUpdate).not.toHaveBeenCalled();
    expect(fake.checkForUpdate).not.toHaveBeenCalled();
    enabled.unmount();
    disabled.unmount();
  });

  it("cleans up its timer on unmount", async () => {
    const { unmount } = renderHook(() => useBackgroundUpdates(true, fake.service));
    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(UPDATE_STARTUP_DELAY_MS + 10);
    });
    expect(fake.checkForUpdate).not.toHaveBeenCalled();
  });
});
