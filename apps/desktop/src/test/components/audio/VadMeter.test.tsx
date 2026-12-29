import { act, render, screen, waitFor } from "@testing-library/react";
import { LazyMotion, domMax } from "framer-motion";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { VadMeter } from "@/components/audio/VadMeter";
import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import type { WebSocketMessage } from "@/types/api";

vi.mock("@/hooks/useWebSocketMessages", () => ({ useWebSocketMessages: vi.fn() }));

let onMessage: (message: WebSocketMessage) => void;

function showMeter(isMicTesting?: boolean) {
  return render(
    <LazyMotion features={domMax} strict>
      <VadMeter label="Voice activity level" isMicTesting={isMicTesting} />
    </LazyMotion>,
  );
}

function sendProbability(probability: number): void {
  act(() => onMessage({ type: "vad_result", payload: { probability } }));
}

beforeEach(() => {
  vi.mocked(useWebSocketMessages).mockImplementation((_type, handler) => {
    onMessage = handler;
  });
});

describe("VadMeter", () => {
  it("renders an empty meter and its labels", () => {
    showMeter();
    expect(screen.getByRole("meter", { name: "Voice activity level" })).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByText("Silence")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("0%")).toBeInTheDocument();
  });

  it("updates the scale transform, label, and threshold colour on a message", async () => {
    showMeter();
    sendProbability(0.75);
    const meter = screen.getByRole("meter", { name: "Voice activity level" });
    expect(meter).toHaveAttribute("aria-valuenow", "75");
    expect(screen.getByText("75%")).toBeInTheDocument();
    await waitFor(() => expect(meter.firstElementChild).toHaveStyle({ transform: "scaleX(0.75)" }));
    expect(meter.firstElementChild).toHaveClass("bg-destructive");
  });

  it("clamps out-of-range and non-finite values", async () => {
    showMeter();
    sendProbability(3);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "100");
    await waitFor(() => expect(screen.getByRole("meter").firstElementChild).toHaveStyle({ transform: "none" }));
    sendProbability(-2);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "0");
    await waitFor(() => expect(screen.getByRole("meter").firstElementChild).toHaveStyle({ transform: "scaleX(0)" }));
    sendProbability(Number.NaN);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "0");
  });

  it("clears the meter when the microphone test ends", () => {
    const { rerender } = showMeter(true);
    sendProbability(0.8);
    rerender(
      <LazyMotion features={domMax} strict>
        <VadMeter label="Voice activity level" isMicTesting={false} />
      </LazyMotion>,
    );
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "0");
  });
});