import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DictateSection } from "./DictateSection";
import { ModesPipelineSection } from "./ModesPipelineSection";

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
    fireEvent.click(screen.getByRole("radio", { name: "Professional" }));
    chooseLanguage("de");

    expect(getUserMedia).not.toHaveBeenCalled();
  });
});

function chooseLanguage(value: string) {
  fireEvent.change(screen.getByRole("combobox", { name: "Output language" }), {
    target: { value },
  });
}

describe("Writing modes", () => {
  it.each([
    ["Plain", "Can we meet Thursday … sorry, Friday at four?", "", "Translate"],
    ["Polish", "Can we meet Friday at four?", "Default polish", "Polish + translate"],
    ["Professional", "Could we meet on Friday at four?", "Rewrite", "Rewrite + translate"],
    ["Friendly", "Would Friday at four work for you?", "Rewrite", "Rewrite + translate"],
    ["Custom", "Meeting request · Friday at four", "Rewrite", "Rewrite + translate"],
  ])(
    "keeps %s consistent across languages and processing steps",
    (label, english, edit, translate) => {
      render(<ModesPipelineSection />);
      fireEvent.click(screen.getByRole("radio", { name: label }));
      fireEvent.click(screen.getByText("Show processing steps"));
      for (const [code, phrase] of [
        ["de", /Freitag .*vier/i],
        ["es", /viernes .*cuatro/i],
        ["fr", /vendredi .*quatre/i],
        ["en", /Friday at four/],
      ] as const) {
        chooseLanguage(code);
        const result = document.querySelector<HTMLElement>("[data-mode-result]")!;
        expect(result.lang).toBe(code);
        expect(result.textContent).toMatch(phrase);
        if (code === "en") expect(result.textContent).toBe(english);
        const labels = Array.from(
          document.querySelectorAll("[data-step-label]"),
          (e) => e.textContent,
        );
        expect(labels).toEqual(
          ["Mic", "Transcribe", code === "en" ? edit : translate, "Paste"].filter(Boolean),
        );
        expect(document.querySelector("details")?.open).toBe(true);
        expect(
          screen.getByText(code === "en" && !edit ? "Speech model only" : "Speech + AI model"),
        ).toBeTruthy();
      }
      if (label === "Custom") expect(screen.getByText(/one-line calendar title/)).toBeTruthy();
    },
  );

  it("professional translation keeps the correction in German", () => {
    render(<ModesPipelineSection />);
    chooseLanguage("de");
    fireEvent.click(screen.getByRole("radio", { name: "Professional" }));

    const result = document.querySelector<HTMLElement>("[data-mode-result]");
    expect(result?.textContent).toBe("Wäre ein Treffen am Freitag um vier für Sie möglich?");
    expect(result?.getAttribute("lang")).toBe("de");
    expect(result?.textContent).toContain("Freitag");
    expect(result?.textContent).toContain("vier");
  });

  it("manual selection survives ten seconds", () => {
    vi.useFakeTimers();
    render(<ModesPipelineSection />);
    fireEvent.click(screen.getByRole("radio", { name: "Polish" }));
    chooseLanguage("de");
    fireEvent.click(screen.getByText("Show processing steps"));

    act(() => {
      vi.advanceTimersByTime(10_000);
    });

    expect((screen.getByRole("radio", { name: "Polish" }) as HTMLInputElement).checked).toBe(true);
    expect(document.querySelector("[data-mode-result]")?.textContent).toBe(
      "Können wir uns am Freitag um vier treffen?",
    );
    expect(document.querySelector("details")?.hasAttribute("open")).toBe(true);
  });
});
