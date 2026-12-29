/**
 * Unit tests for the decorative VoiceOrb.
 *
 * The orb is aria-hidden with no accessible alternative, so these tests inspect its
 * `data-phase` / `data-layer` attributes.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";

import { VoiceOrb } from "@/components/voice-agent/VoiceOrb";
import type { AgentPhase } from "@/stores/voiceAgent";
import { renderWithProviders } from "@/test/fixtures/voiceAgentUi";

const motion = vi.hoisted(() => ({ reduced: false }));

vi.mock("framer-motion", async (importOriginal) => {
  const actual = await importOriginal<typeof import("framer-motion")>();
  return { ...actual, useReducedMotion: () => motion.reduced };
});

function orbRoot(container: HTMLElement): HTMLElement {
  const el = container.querySelector<HTMLElement>("[data-phase]");
  if (!el) throw new Error("Orb not rendered");
  return el;
}

function layers(container: HTMLElement, name: string): number {
  return container.querySelectorAll(`[data-layer="${name}"]`).length;
}

const PHASES: AgentPhase[] = ["idle", "listening", "thinking", "speaking", "error"];

describe("VoiceOrb", () => {
  beforeEach(() => {
    motion.reduced = false;
  });

  it("renders inside LazyMotion strict without throwing", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="idle" level={0} />);
    expect(orbRoot(container)).toBeInTheDocument();
  });

  it("is decorative and hidden from assistive technology", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="speaking" level={0.5} />);
    expect(orbRoot(container)).toHaveAttribute("aria-hidden", "true");
  });

  it("uses the requested size and className", () => {
    const { container } = renderWithProviders(
      <VoiceOrb phase="idle" level={0} size={48} className="mx-2" />,
    );
    const root = orbRoot(container);
    expect(root.style.width).toBe("48px");
    expect(root.style.height).toBe("48px");
    expect(root).toHaveClass("mx-2");
  });

  it("defaults to a 96px orb", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="idle" level={0} />);
    expect(orbRoot(container).style.width).toBe("96px");
  });

  it.each(PHASES)("renders the %s phase", (phase) => {
    const { container } = renderWithProviders(<VoiceOrb phase={phase} level={0.4} />);
    expect(orbRoot(container)).toHaveAttribute("data-phase", phase);
    expect(layers(container, "core")).toBe(1);
    expect(layers(container, "halo")).toBe(1);
  });

  it("shows pulsing rings while listening", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="listening" level={0} />);
    expect(layers(container, "ring")).toBe(2);
    expect(layers(container, "ripple")).toBe(0);
  });

  it("shows an orbiting arc while thinking", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="thinking" level={0} />);
    expect(layers(container, "arc")).toBe(2);
  });

  it("shows concentric ripples while speaking", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="speaking" level={0.8} />);
    expect(layers(container, "ripple")).toBe(3);
  });

  it("shows an error ring on error", () => {
    const { container } = renderWithProviders(<VoiceOrb phase="error" level={0} />);
    expect(layers(container, "ring")).toBe(1);
  });

  it("clamps out-of-range and NaN levels without throwing", () => {
    const { container, rerender } = renderWithProviders(<VoiceOrb phase="speaking" level={5} />);
    rerender(<VoiceOrb phase="speaking" level={-1} />);
    rerender(<VoiceOrb phase="speaking" level={Number.NaN} />);
    expect(orbRoot(container)).toHaveAttribute("data-phase", "speaking");
  });

  it("switches layers when the phase changes", () => {
    const { container, rerender } = renderWithProviders(<VoiceOrb phase="idle" level={0} />);
    rerender(<VoiceOrb phase="speaking" level={0.5} />);
    expect(orbRoot(container)).toHaveAttribute("data-phase", "speaking");
    expect(layers(container, "ripple")).toBe(3);
  });

  describe("with reduced motion", () => {
    beforeEach(() => {
      motion.reduced = true;
    });

    it("marks the orb as reduced and renders no moving ripples", () => {
      const { container } = renderWithProviders(<VoiceOrb phase="speaking" level={1} />);
      expect(orbRoot(container)).toHaveAttribute("data-reduced-motion", "true");
      expect(layers(container, "ripple")).toBe(0);
      expect(layers(container, "core")).toBe(1);
    });

    it.each(PHASES)("renders a static %s orb", (phase) => {
      const { container } = renderWithProviders(<VoiceOrb phase={phase} level={0.3} />);
      expect(orbRoot(container)).toHaveAttribute("data-phase", phase);
      expect(layers(container, "core")).toBe(1);
    });

    it("uses a single static ring for listening and a static arc for thinking", () => {
      const { container, rerender } = renderWithProviders(
        <VoiceOrb phase="listening" level={0} />,
      );
      expect(layers(container, "ring")).toBe(1);
      rerender(<VoiceOrb phase="thinking" level={0} />);
      expect(layers(container, "arc")).toBe(1);
    });
  });
});
