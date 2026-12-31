import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LINKS, sitePath } from "../../lib/constants";
import { Header } from "./Header";
import { HeroSection } from "./HeroSection";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("HeroSection", () => {
  it("shows both spoken and final words immediately", () => {
    render(<HeroSection />);

    const figure = document.querySelector("figure");
    expect(figure?.textContent).toContain("Can we meet Thursday … sorry, Friday at four?");
    expect(figure?.textContent).toContain("Can we meet Friday at four?");
    expect(screen.getByRole("heading", { level: 1, name: "Write with your voice." })).toBeTruthy();
  });

  it("identifies optional polish", () => {
    render(<HeroSection />);

    expect(screen.getByText("Mac app example · Local polish")).toBeTruthy();
    expect(
      screen.getByText("With local polish on, an AI model on your Mac keeps the day you meant."),
    ).toBeTruthy();
  });

  it("routes to the latest release and real browser demo", () => {
    render(
      <>
        <Header />
        <HeroSection />
      </>,
    );

    const latestRelease = `${LINKS.releases}/latest`;
    const macLinks = screen.getAllByRole("link", { name: /Get for Mac/ });
    expect(macLinks.length).toBeGreaterThanOrEqual(2);
    for (const link of macLinks) {
      expect(link.getAttribute("href")).toBe(latestRelease);
      expect(link.getAttribute("target")).toBeNull();
    }

    const browser = screen.getByRole("link", { name: "Try in browser" });
    expect(browser.getAttribute("href")).toBe(sitePath("demo"));
    expect(browser.getAttribute("target")).toBeNull();

    const hero = screen.getByRole("heading", { level: 1 }).closest("section");
    expect(
      within(hero as HTMLElement).getByText("Transcription only 163 MB model on first use"),
    ).toBeTruthy();
    expect(
      document.getElementById(browser.getAttribute("aria-describedby")!)?.textContent,
    ).toContain("163 MB model on first use");
  });

  it("never opens a scripted popup", () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    const { container } = render(<HeroSection />);
    const browser = screen.getByRole("link", { name: "Try in browser" });
    browser.addEventListener("click", (event) => event.preventDefault());

    fireEvent.click(browser);

    expect(open).not.toHaveBeenCalled();
    expect(container.querySelector("[onclick]")).toBeNull();
  });
});
