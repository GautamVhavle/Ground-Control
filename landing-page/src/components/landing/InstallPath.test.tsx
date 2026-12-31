import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { APP_VERSION, LINKS, sitePath } from "../../lib/constants";
import { CtaSection } from "./CtaSection";
import { FAQSection } from "./FAQSection";
import { Header } from "./Header";
import { HeroSection } from "./HeroSection";
import { LandingFooter } from "./LandingFooter";
import { MAC_RELEASE_URL } from "./landingContent";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("FAQSection", () => {
  it("six questions work from the keyboard", () => {
    render(<FAQSection />);

    const summaries = document.querySelectorAll("details > summary");
    expect(summaries).toHaveLength(6);
    expect(summaries[0].textContent).toBe("Will it run on my Mac?");
    expect(summaries[5].textContent).toBe("Can I find an earlier dictation?");

    const first = summaries[0] as HTMLElement;
    const details = first.parentElement as HTMLDetailsElement;
    first.focus();
    expect(document.activeElement).toBe(first);
    fireEvent.click(first);
    expect(details.open).toBe(true);
    expect(details.textContent).toContain("You need an Apple silicon Mac");
  });
});

describe("Installation path", () => {
  it("all Mac actions use the verified URL", () => {
    render(
      <>
        <Header />
        <HeroSection />
        <CtaSection />
      </>,
    );

    const macLinks = screen.getAllByRole("link", { name: "Get for Mac" });
    expect(macLinks).toHaveLength(3);
    for (const link of macLinks) {
      expect(link.getAttribute("href")).toBe(MAC_RELEASE_URL);
      expect(link.getAttribute("target")).toBeNull();
    }
    expect(MAC_RELEASE_URL).toBe(`${LINKS.releases}/latest`);
  });

  it("explains first-run setup before the final action", () => {
    render(<CtaSection />);

    expect(
      screen.getByRole("heading", { level: 2, name: "Try your first sentence." }),
    ).toBeTruthy();
    expect(screen.getByText(/file ending in/)).toBeTruthy();
    expect(screen.getByText("_aarch64.dmg")).toBeTruthy();
    expect(screen.getByText(/choose your microphone/)).toBeTruthy();
    expect(screen.getByText(/download the speech model/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Read the setup guide" }).getAttribute("href")).toBe(
      sitePath("docs"),
    );
  });
});

describe("LandingFooter", () => {
  it("homepage footer preserves resource and repository destinations", () => {
    render(<LandingFooter />);

    const footer = screen.getByRole("contentinfo");
    const getLink = (name: string) =>
      within(footer).getByRole("link", { name }) as HTMLAnchorElement;

    expect(getLink("Browser demo").href).toContain(sitePath("demo"));
    expect(getLink("Docs").href).toContain(sitePath("docs"));
    expect(getLink("GitHub").href).toBe(LINKS.repo);
    expect(getLink("Releases").href).toBe(LINKS.releases);
    expect(getLink("Issues").href).toBe(LINKS.issues);
    expect(getLink("Roadmap").href).toContain(sitePath("roadmap"));
    expect(getLink("Community").href).toContain(sitePath("community"));
    expect(getLink("License").href).toBe(LINKS.license);
    expect(getLink(`v${APP_VERSION}`).href).toContain(sitePath("changelog"));
    expect(getLink("Back to top").hash).toBe("#main-content");
    expect(getLink("Privacy details").getAttribute("href")).toBe(sitePath("privacy"));
    expect(getLink("FAQ").hash).toBe("#faq");
    expect(footer.textContent).not.toMatch(/coming soon|about a minute/i);
  });
});
