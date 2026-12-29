/**
 * Unit tests for the OverlayMenu component.
 *
 * Tests cover:
 *  - Renders without crashing (loading state initially)
 *  - Renders pinned modes after fetch resolves
 *  - Calls invoke("select_overlay_mode") when a mode button is pressed
 *  - Does NOT call invoke when LLM is disabled
 *  - Shows disabled state (opacity, cursor) when LLM disabled
 *  - Shows footer hint when LLM disabled
 *  - Calls closeSelf (getCurrentWindow().close) when no pinned modes found
 *  - Calls closeSelf when the backend fetch fails
 */

import { describe, expect, it, beforeEach, afterEach, vi } from "vitest";
import { render as rtlRender, screen, fireEvent, waitFor } from "@testing-library/react";
import { LazyMotion, domAnimation } from "framer-motion";
import { OverlayMenu } from "@/pages/OverlayMenu";

// ---------------------------------------------------------------------------
// Render helper - mirrors the overlay entry point (LazyMotion strict)
// ---------------------------------------------------------------------------

function render(ui: React.ReactElement): ReturnType<typeof rtlRender> {
  return rtlRender(
    <LazyMotion features={domAnimation} strict>
      {ui}
    </LazyMotion>,
  );
}

// ---------------------------------------------------------------------------
// Mock Tauri window API
// ---------------------------------------------------------------------------

const mockClose = vi.fn();

vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ close: mockClose }),
}));

// ---------------------------------------------------------------------------
// Mock Tauri core invoke
// ---------------------------------------------------------------------------

const mockInvoke = vi.fn();

vi.mock("@tauri-apps/api/core", () => ({
  invoke: (...args: unknown[]) => mockInvoke(...args) as unknown,
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const PINNED_MODES = [
  { id: "mode-1", name: "Summarise", emoji: "📝", is_pinned: true },
  { id: "mode-2", name: "Translate", emoji: "🌐", is_pinned: true },
];

const UNPINNED_MODES = [
  { id: "mode-3", name: "Draft Reply", emoji: "✉️", is_pinned: false },
];

function makeModesResponse(modes = PINNED_MODES, activeId: string | null = null) {
  return {
    modes,
    active_mode_id: activeId,
  };
}

function makeStatusResponse(llmEnabled = true) {
  return { llm_enabled: llmEnabled };
}

function makeCorrectionResponse(enabled = false, installed = false) {
  return { enabled, installed };
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/**
 * Build a fetch mock that responds to /api/llm/modes and /api/llm/status.
 */
function setupFetch({
  modes = PINNED_MODES,
  activeId = null as string | null,
  llmEnabled = true,
  polishEnabled = false,
  polishInstalled = false,
  correctionOk = true,
  modesOk = true,
  statusOk = true,
} = {}) {
  const fetchMock = vi.fn((url: string | URL | Request) => {
    const urlStr = typeof url === "string" ? url : url instanceof URL ? url.href : url.url;
    if (urlStr.includes("/api/llm/modes")) {
      return Promise.resolve({
        ok: modesOk,
        json: () => Promise.resolve(makeModesResponse(modes, activeId)),
      } as Response);
    }
    if (urlStr.includes("/api/llm/status")) {
      return Promise.resolve({
        ok: statusOk,
        json: () => Promise.resolve(makeStatusResponse(llmEnabled)),
      } as Response);
    }
    if (urlStr.includes("/api/corrections/status")) {
      return Promise.resolve({
        ok: correctionOk,
        json: () => Promise.resolve(makeCorrectionResponse(polishEnabled, polishInstalled)),
      } as Response);
    }
    return Promise.reject(new Error(`Unexpected fetch: ${urlStr}`));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("OverlayMenu", () => {
  beforeEach(() => {
    mockClose.mockReset().mockResolvedValue(undefined);
    mockInvoke.mockReset().mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  // -------------------------------------------------------------------------
  // Render / loading
  // -------------------------------------------------------------------------

  it("renders an empty transparent div while loading", () => {
    // Keep fetch pending so the loading state persists.
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    const { container } = render(<OverlayMenu />);
    // Loading state renders a single transparent div with no mode buttons.
    expect(container.querySelector("button")).toBeNull();
  });

  // -------------------------------------------------------------------------
  // Happy-path render
  // -------------------------------------------------------------------------

  it("renders pinned modes after fetch resolves", async () => {
    setupFetch();
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));
    expect(screen.getByText("Summarise")).toBeTruthy();
    expect(screen.getByText("Translate")).toBeTruthy();
  });

  it("only renders pinned modes (filters out unpinned)", async () => {
    setupFetch({ modes: [...PINNED_MODES, ...UNPINNED_MODES] });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));
    expect(screen.queryByText("Draft Reply")).toBeNull();
  });

  // -------------------------------------------------------------------------
  // Mode selection
  // -------------------------------------------------------------------------

  it("calls invoke select_overlay_mode with correct modeId on mousedown", async () => {
    setupFetch();
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));

    const btn = screen.getByText("Summarise").closest("button");
    if (!btn) throw new Error("Summarise button not found");
    fireEvent.mouseDown(btn);

    expect(mockInvoke).toHaveBeenCalledTimes(1);
    expect(mockInvoke).toHaveBeenCalledWith("select_overlay_mode", { modeId: "mode-1" });
  });

  it("does not call invoke when LLM is disabled", async () => {
    setupFetch({ llmEnabled: false });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));

    const btn = screen.getByText("Summarise").closest("button");
    if (!btn) throw new Error("Summarise button not found");
    fireEvent.mouseDown(btn);

    expect(mockInvoke).not.toHaveBeenCalled();
  });

  // -------------------------------------------------------------------------
  // LLM-disabled state
  // -------------------------------------------------------------------------

  it("shows the engine-disabled footer hint when neither Polish nor LLM can run", async () => {
    setupFetch({ llmEnabled: false });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText(/Turn on Smart Corrections or enable the LLM/i));
    expect(screen.getByText(/Turn on Smart Corrections or enable the LLM/i)).toBeTruthy();
  });

  it("does not show the disabled footer when LLM is enabled", async () => {
    setupFetch({ llmEnabled: true });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));
    expect(screen.queryByText(/Turn on Smart Corrections/i)).toBeNull();
  });

  it("disables buttons (HTML disabled attribute) when LLM is off", async () => {
    setupFetch({ llmEnabled: false });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));

    const buttons = screen.getAllByRole("button");
    expect(buttons.length).toBeGreaterThan(0);
    buttons.forEach((btn) => {
      expect((btn as HTMLButtonElement).disabled).toBe(true);
    });
  });

  it("enables text modes with Local Polish even when the general LLM is off", async () => {
    setupFetch({ llmEnabled: false, polishEnabled: true, polishInstalled: true });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));

    const btn = screen.getByText("Summarise").closest("button");
    if (!btn) throw new Error("Summarise button not found");
    expect(btn.disabled).toBe(false);
    fireEvent.mouseDown(btn);
    expect(mockInvoke).toHaveBeenCalledWith("select_overlay_mode", { modeId: "mode-1" });
  });

  it("filters Ask AI and Voice Agent out of the transformation menu", async () => {
    setupFetch({
      llmEnabled: true,
      polishEnabled: true,
      polishInstalled: true,
      modes: [{ id: "ask_ai", name: "Ask AI", emoji: "🤖", is_pinned: true }],
    });
    render(<OverlayMenu />);
    expect(await screen.findByText("No pinned transformations")).toBeInTheDocument();
    expect(screen.queryByText("Ask AI")).toBeNull();
  });

  // -------------------------------------------------------------------------
  // Error / edge-case handling
  // -------------------------------------------------------------------------

  it("shows guidance when the backend returns no pinned modes", async () => {
    setupFetch({ modes: UNPINNED_MODES });
    render(<OverlayMenu />);
    expect(await screen.findByText("No pinned transformations")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /open ground control/i })).toBeInTheDocument();
    expect(mockClose).not.toHaveBeenCalled();
  });

  it("closes itself when the modes fetch fails (non-ok response)", async () => {
    setupFetch({ modesOk: false });
    render(<OverlayMenu />);
    await waitFor(() => expect(mockClose).toHaveBeenCalledTimes(1));
  });

  it("closes itself when fetch throws a network error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network error")));
    render(<OverlayMenu />);
    await waitFor(() => expect(mockClose).toHaveBeenCalledTimes(1));
  });

  // -------------------------------------------------------------------------
  // Active-mode indicator
  // -------------------------------------------------------------------------

  it("shows the active-mode checkmark on the active item", async () => {
    setupFetch({ activeId: "mode-1" });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));
    // The ✓ checkmark is rendered inside the active button.
    expect(screen.getByText("✓")).toBeTruthy();
  });

  it("does not show a checkmark when no mode is active", async () => {
    setupFetch({ activeId: null });
    render(<OverlayMenu />);
    await waitFor(() => screen.getByText("Summarise"));
    expect(screen.queryByText("✓")).toBeNull();
  });
});
