/** Recovery tests for the recording state store. */

import { beforeEach, describe, expect, it, vi } from "vitest";

import * as http from "@/services/http";
import { useRecordingStore } from "@/stores/recording";

vi.mock("@/services/http", () => ({
  startRecording: vi.fn(),
  stopRecording: vi.fn(),
}));

const startRecording = vi.mocked(http.startRecording);
const stopRecording = vi.mocked(http.stopRecording);

beforeEach(() => {
  vi.clearAllMocks();
  useRecordingStore.setState({
    isRecording: false,
    isProcessing: false,
    processingStage: null,
    pending: false,
    error: null,
  });
});

describe("recording store failure recovery", () => {
  it("clears recording when microphone start fails", async () => {
    startRecording.mockRejectedValue(new Error("Microphone unavailable"));
    useRecordingStore.setState({ isRecording: true });

    await expect(useRecordingStore.getState().start("http://backend.test")).rejects.toThrow(
      "Microphone unavailable",
    );

    expect(useRecordingStore.getState()).toMatchObject({
      isRecording: false,
      isProcessing: false,
      processingStage: null,
      error: "Microphone unavailable",
    });
  });

  it("never leaves the dashboard stuck in Recording when stop fails", async () => {
    stopRecording.mockRejectedValue(new Error("Stop request failed"));
    useRecordingStore.setState({ isRecording: true, isProcessing: false });

    await expect(useRecordingStore.getState().stop("http://backend.test")).rejects.toThrow(
      "Stop request failed",
    );

    expect(useRecordingStore.getState()).toMatchObject({
      isRecording: false,
      isProcessing: false,
      processingStage: null,
      error: "Stop request failed",
    });
  });

  it("moves to processing after a successful stop", async () => {
    stopRecording.mockResolvedValue({ is_recording: false });
    useRecordingStore.setState({ isRecording: true });

    await useRecordingStore.getState().stop("http://backend.test");

    expect(useRecordingStore.getState()).toMatchObject({
      isRecording: false,
      isProcessing: true,
      processingStage: "transcribing",
      error: null,
    });
  });
});
