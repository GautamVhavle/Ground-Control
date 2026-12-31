import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DictateSection } from "./DictateSection";
import { ModesPipelineSection } from "./ModesPipelineSection";
import { HERO_EXAMPLE, WRITING_EXAMPLES } from "./landingContent";
import type { WritingMode } from "./landingContent";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Dictation destinations", () => {
  it("choosing a destination replaces its example", () => {
    render(<DictateSection />);
    expect(screen.getByText("I’ve attached the revised agenda.")).toBeTruthy();
    expect(screen.queryByText("I’ll join in five minutes.")).toBeNull();

    fireEvent.click(screen.getByRole("radio", { name: "Chat" }));
    expect(screen.getByText("I’ll join in five minutes.")).toBeTruthy();
    expect(screen.queryByText("I’ve attached the revised agenda.")).toBeNull();

    fireEvent.click(screen.getByRole("radio", { name: "Email" }));
    fireEvent.click(screen.getByRole("radio", { name: "Notes" }));
    fireEvent.click(screen.getByRole("radio", { name: "Chat" }));
    expect(screen.getByText("I’ll join in five minutes.")).toBeTruthy();
    expect(screen.queryByText("Bring the prototype to Friday’s review.")).toBeNull();

    fireEvent.click(screen.getByRole("radio", { name: "Notes" }));
    expect(screen.getByText("Bring the prototype to Friday’s review.")).toBeTruthy();
    expect(screen.queryByText("I’ll join in five minutes.")).toBeNull();
  });

  it("does not request microphone access from either comparison", () => {
    const getUserMedia = vi.fn();
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });

    render(
      <>
        <DictateSection />
        <ModesPipelineSection />
      </>,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Notes" }));
    fireEvent.click(screen.getByRole("radio", { name: "Professional in German" }));

    expect(getUserMedia).not.toHaveBeenCalled();
  });
});

describe("Writing modes", () => {
  const expected: Record<WritingMode, { label: string; steps: string[] }> = {
    plain: {
      label: "Plain",
      steps: ["Mic", "Transcribe", "Paste"],
    },
    polish: {
      label: "Polish",
      steps: ["Mic", "Transcribe", "Default polish", "Paste"],
    },
    professional: {
      label: "Professional",
      steps: ["Mic", "Transcribe", "Rewrite", "Paste"],
    },
    german: {
      label: "German",
      steps: ["Mic", "Transcribe", "Polish + translate", "Paste"],
    },
    "professional-de": {
      label: "Professional in German",
      steps: ["Mic", "Transcribe", "Rewrite + translate", "Paste"],
    },
  };

  it("maps each choice to its exact result and independent processing steps", () => {
    render(<ModesPipelineSection />);
    expect(document.querySelector("[data-mode-result]")?.textContent).toBe(HERO_EXAMPLE.spoken);

    fireEvent.click(screen.getByText("Show processing steps"));
    const details = document.querySelector("details");
    expect(details?.hasAttribute("open")).toBe(true);

    for (const [mode, spec] of Object.entries(expected) as [WritingMode, (typeof expected)[WritingMode]][]) {
      fireEvent.click(screen.getByRole("radio", { name: spec.label }));

      const result = document.querySelector("[data-mode-result]");
      expect(result?.textContent).toBe(WRITING_EXAMPLES[mode].result);
      expect(within(result as HTMLElement).getByText(WRITING_EXAMPLES[mode].result)).toBeTruthy();

      const labels = Array.from(
        document.querySelectorAll<HTMLElement>("details [data-step-label]"),
        (node) => node.textContent,
      );
      expect(labels).toEqual(spec.steps);
      expect(details?.hasAttribute("open")).toBe(true);
    }
  });

  it("professional translation keeps the correction in German", () => {
    render(<ModesPipelineSection />);
    fireEvent.click(screen.getByRole("radio", { name: "Professional in German" }));

    const result = document.querySelector<HTMLElement>("[data-mode-result]");
    expect(result?.textContent).toBe("Wäre ein Treffen am Freitag um vier für Sie möglich?");
    expect(result?.getAttribute("lang")).toBe("de");
    expect(result?.textContent).toContain("Freitag");
    expect(result?.textContent).toContain("vier");
  });

  it("manual selection survives ten seconds", () => {
    vi.useFakeTimers();
    render(<ModesPipelineSection />);
    fireEvent.click(screen.getByRole("radio", { name: "German" }));
    fireEvent.click(screen.getByText("Show processing steps"));

    act(() => {
      vi.advanceTimersByTime(10_000);
    });

    expect((screen.getByRole("radio", { name: "German" }) as HTMLInputElement).checked).toBe(true);
    expect(document.querySelector("[data-mode-result]")?.textContent).toBe(
      WRITING_EXAMPLES.german.result,
    );
    expect(document.querySelector("details")?.hasAttribute("open")).toBe(true);
  });
});
