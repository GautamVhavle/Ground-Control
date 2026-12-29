/**
 * Unit tests for useSpeechStatus - polls only while the model is loading.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import {
  SPEECH_LOADING_POLL_MS,
  speechStatusRefetchInterval,
  useSpeechStatus,
} from "@/hooks/useSpeechStatus";
import type { SpeechEngineStatus } from "@/types/api";

const mockUseQuery = vi.fn();

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
}));

vi.mock("@/services/http", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/http")>()),
  fetchSpeechStatus: vi.fn(),
}));

function queryWith(data: Partial<SpeechEngineStatus> | undefined): { state: { data: SpeechEngineStatus | undefined } } {
  return { state: { data: data as SpeechEngineStatus | undefined } };
}

beforeEach(() => {
  vi.clearAllMocks();
  mockUseQuery.mockReturnValue({ data: undefined });
});

describe("speechStatusRefetchInterval", () => {
  it("polls every 2 s while loading", () => {
    expect(speechStatusRefetchInterval(queryWith({ is_loading: true }))).toBe(
      SPEECH_LOADING_POLL_MS,
    );
    expect(SPEECH_LOADING_POLL_MS).toBe(2000);
  });

  it("does not poll when idle, loaded, or without data", () => {
    expect(speechStatusRefetchInterval(queryWith({ is_loading: false, is_loaded: true }))).toBe(false);
    expect(speechStatusRefetchInterval(queryWith({ is_loading: false }))).toBe(false);
    expect(speechStatusRefetchInterval(queryWith(undefined))).toBe(false);
  });
});

describe("useSpeechStatus", () => {
  it("registers the conditional interval rather than a fixed one", () => {
    renderHook(() => useSpeechStatus());
    const options = mockUseQuery.mock.calls[0]?.[0] as {
      queryKey: string[];
      refetchInterval: unknown;
      enabled: boolean;
    };
    expect(options.queryKey[0]).toBe("speech-status");
    expect(options.refetchInterval).toBe(speechStatusRefetchInterval);
    expect(options.enabled).toBe(true);
  });

  it("forwards the enabled flag", () => {
    renderHook(() => useSpeechStatus(false));
    const options = mockUseQuery.mock.calls[0]?.[0] as { enabled: boolean };
    expect(options.enabled).toBe(false);
  });
});
