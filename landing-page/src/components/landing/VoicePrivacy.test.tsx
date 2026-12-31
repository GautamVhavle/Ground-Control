import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LocalSection } from "./LocalSection";
import { VoiceSection } from "./VoiceSection";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("VoiceSection", () => {
  it("distinguishes written answers from spoken follow-ups without accessing real files", () => {
    render(<VoiceSection />);
    fireEvent.click(screen.getByRole("button", { name: "Ask a follow-up" }));
    fireEvent.click(screen.getByRole("radio", { name: "Ask AI" }));
    expect(screen.getByText(/pasted into your active app/i)).toBeTruthy();
    expect(screen.queryByText("Bring the prototype.")).toBeNull();
    for (const [source, answer] of [
      ["Screenshot", /room 3B/i],
      ["PDF", /two prototypes/i],
      ["Email", /I’ll be there on Friday/i],
    ] as const) {
      fireEvent.click(screen.getByRole("radio", { name: source }));
      expect(screen.getByRole("status").textContent).toMatch(answer);
    }
    expect(document.querySelector('input[type="file"]')).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "Voice Agent" }));
    expect(screen.getByText("Bring the prototype.")).toBeTruthy();
  });
  it("shows Option plus Space and model requirements", () => {
    render(<VoiceSection />);

    expect(screen.getByText("Hold Option + Space for Voice Agent.")).toBeTruthy();
    expect(screen.getAllByText("Option").length).toBeGreaterThan(0);
    expect(screen.getByText("Space")).toBeTruthy();
    expect(screen.getByText(/Both need an AI model/)).toBeTruthy();
    expect(screen.getByText(/Kokoro/)).toBeTruthy();
    expect(screen.getByText(/41 voices/)).toBeTruthy();
    expect(screen.getByText("Illustrated conversation · Silent preview")).toBeTruthy();
  });

  it("follow-up changes the answer and reset restores the first example", () => {
    render(<VoiceSection />);
    expect(screen.getByText("Friday at four.")).toBeTruthy();
    expect(screen.getByText("When’s the review?")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Ask a follow-up" }));
    expect(screen.getByText("What should I bring?")).toBeTruthy();
    expect(screen.getByText("Bring the prototype.")).toBeTruthy();
    expect(screen.getByText("When’s the review?")).toBeTruthy();
    expect(screen.getByText("Friday at four.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Reset example" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Reset example" }));
    expect(screen.queryByText("What should I bring?")).toBeNull();
    expect(screen.getByRole("button", { name: "Ask a follow-up" })).toBeTruthy();
  });

  it("rapid follow-up and reset clicks leave the latest state", () => {
    render(<VoiceSection />);
    fireEvent.click(screen.getByRole("button", { name: "Ask a follow-up" }));
    fireEvent.click(screen.getByRole("button", { name: "Reset example" }));
    fireEvent.click(screen.getByRole("button", { name: "Ask a follow-up" }));

    expect(screen.getByText("What should I bring?")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Reset example" })).toBeTruthy();
  });
});

describe("LocalSection privacy comparison", () => {
  it("always explains update checks and model downloads", () => {
    render(<LocalSection />);
    expect(screen.getByText(/clipboard context is on by default/i)).toBeTruthy();
    expect(screen.getByText(/Qwen/)).toBeTruthy();
    expect(screen.getByText(/Ollama/)).toBeTruthy();
    expect(
      screen.getByText(
        "Ground Control has no account requirement or telemetry. Model downloads and update checks use the network.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Read the privacy details" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Inspect the source" })).toBeTruthy();
  });

  it("provider arrows change what is shared", () => {
    render(<LocalSection />);
    const local = screen.getByRole("radio", { name: "On this Mac" }) as HTMLInputElement;
    const cloud = screen.getByRole("radio", { name: "Cloud AI" }) as HTMLInputElement;

    expect(local.checked).toBe(true);
    expect(cloud.checked).toBe(false);
    expect(
      screen.getByText("With local models installed, you can dictate and polish offline."),
    ).toBeTruthy();

    local.focus();
    fireEvent.keyDown(local, { key: "ArrowRight" });

    expect(cloud.checked).toBe(true);
    expect(local.checked).toBe(false);
    expect(document.activeElement).toBe(cloud);
    expect(
      screen.getByText(
        "When you use cloud AI, the provider receives the text and any supporting context you share, such as a screenshot. Your microphone audio stays on your Mac.",
      ),
    ).toBeTruthy();
    expect(screen.getByText("AI processing")).toBeTruthy();

    fireEvent.keyDown(cloud, { key: "ArrowLeft" });
    expect(local.checked).toBe(true);
    expect(document.activeElement).toBe(local);
    fireEvent.keyDown(local, { key: "ArrowRight" });
    expect(cloud.checked).toBe(true);
    expect(document.activeElement).toBe(cloud);
    expect(screen.getByText("AI processing")).toBeTruthy();
  });

  it("does not request audio or upload attachments", () => {
    const getUserMedia = vi.fn();
    const fetchSpy = vi.fn();
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });
    vi.stubGlobal("fetch", fetchSpy);

    const { container } = render(
      <>
        <VoiceSection />
        <LocalSection />
      </>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Ask a follow-up" }));
    const cloud = screen.getByRole("radio", { name: "Cloud AI" });
    fireEvent.click(cloud);

    expect(getUserMedia).not.toHaveBeenCalled();
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(container.querySelector('input[type="file"]')).toBeNull();
  });

  it("keeps one stable polite output region per user-driven example", () => {
    render(
      <>
        <VoiceSection />
        <LocalSection />
      </>,
    );
    const voice = document.querySelector("#voice") as HTMLElement;
    const privacy = document.querySelector("#privacy") as HTMLElement;

    expect(within(voice).getAllByRole("status")).toHaveLength(1);
    expect(within(privacy).getAllByRole("status")).toHaveLength(1);
    expect(within(privacy).getByRole("status").getAttribute("aria-live")).toBe("polite");
  });
});
