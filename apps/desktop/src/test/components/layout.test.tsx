/**
 * Unit tests for the application shell - navigation, layout structure, active state.
 */

import { describe, expect, it, afterEach, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { act } from "react";
import { Sidebar } from "@/components/layout/Sidebar";
import { Layout } from "@/components/layout/Layout";
import { UpdaterContext } from "@/hooks/useUpdateCheck";
import { useNavigationStore } from "@/stores/navigation";
import { createFakeUpdater } from "@/test/lib/fakeUpdater";

// ---------------------------------------------------------------------------
// Mock Tauri window API to avoid __TAURI_INTERNALS__ access in jsdom
// ---------------------------------------------------------------------------

const mockWin = {
  isMaximized: vi.fn().mockResolvedValue(false),
  minimize: vi.fn().mockResolvedValue(undefined),
  maximize: vi.fn().mockResolvedValue(undefined),
  unmaximize: vi.fn().mockResolvedValue(undefined),
  onResized: vi.fn().mockResolvedValue(() => {}),
  close: vi.fn().mockResolvedValue(undefined),
};

vi.mock("@tauri-apps/api/core", () => ({ isTauri: () => true }));

vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => mockWin,
}));

// ---------------------------------------------------------------------------
// Mock TanStack Query to avoid QueryClientProvider requirement
// ---------------------------------------------------------------------------

vi.mock("@tanstack/react-query", () => ({
  useQuery: () => ({ data: undefined, isLoading: false, error: null }),
  useMutation: () => ({ mutate: vi.fn(), isPending: false }),
  useQueryClient: () => ({ invalidateQueries: vi.fn() }),
}));

// ---------------------------------------------------------------------------
// Mock framer-motion to avoid animation timing issues in tests
// ---------------------------------------------------------------------------

vi.mock("framer-motion", () => {
  const Div = ({ children, className }: { children?: import("react").ReactNode; className?: string; [k: string]: unknown }) =>
    <div className={className}>{children}</div>;
  const Span = ({ children, className }: { children?: import("react").ReactNode; className?: string; [k: string]: unknown }) =>
    <span className={className}>{children}</span>;
  const Btn = ({ children, className, onClick }: { children?: import("react").ReactNode; className?: string; onClick?: () => void; [k: string]: unknown }) =>
    <button className={className} onClick={onClick}>{children}</button>;
  return {
    AnimatePresence: ({ children }: { children?: import("react").ReactNode }) => <>{children}</>,
    m: { div: Div, span: Span, button: Btn },
    useReducedMotion: () => false,
  };
});

vi.mock("@/pages/History", () => ({ History: () => <h1>History page</h1> }));

// ---------------------------------------------------------------------------
// Mock connection store to avoid WS side-effects
// ---------------------------------------------------------------------------

type ConnectionStoreState = {
  status: "disconnected";
  client: null;
  backendUrl: string;
  error: null;
  connect: ReturnType<typeof vi.fn>;
  disconnect: ReturnType<typeof vi.fn>;
  _setStatus: ReturnType<typeof vi.fn>;
};

const fakeConnectionStore: ConnectionStoreState = {
  status: "disconnected",
  client: null,
  backendUrl: "http://127.0.0.1:8741",
  error: null,
  connect: vi.fn(),
  disconnect: vi.fn(),
  _setStatus: vi.fn(),
};

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector?: (s: ConnectionStoreState) => unknown) =>
    selector ? selector(fakeConnectionStore) : fakeConnectionStore,
  ),
}));

const fakeAppVersion: { version: string | null; isLoading: boolean } = {
  version: "1.2.3",
  isLoading: false,
};

vi.mock("@/hooks/useAppVersion", () => ({
  useAppVersion: () => fakeAppVersion,
}));

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function resetNavigation(): void {
  useNavigationStore.setState({ currentPage: "dashboard" });
}

// ---------------------------------------------------------------------------
// Sidebar tests
// ---------------------------------------------------------------------------

describe("Sidebar", () => {
  beforeEach(() => {
    resetNavigation();
  });

  it("renders only the focused primary navigation links", () => {
    render(<Sidebar />);
    expect(screen.getByRole("button", { name: /dashboard/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Voice Agent" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /models/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /transformations/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /history/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "About" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^llms$/i })).not.toBeInTheDocument();
  });

  it("keeps secondary destinations behind the More disclosure", () => {
    render(<Sidebar />);
    expect(screen.getByRole("button", { name: /settings/i })).toBeInTheDocument();
    const more = screen.getByRole("button", { name: /more/i });
    expect(more).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: /ai providers/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /audio & mic/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /translation/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /developer/i })).toBeNull();
  });

  it("marks the active page with aria-current", () => {
    render(<Sidebar />);
    const dashboardBtn = screen.getByRole("button", { name: /dashboard/i });
    expect(dashboardBtn).toHaveAttribute("aria-current", "page");
  });

  it("does not mark inactive pages with aria-current", () => {
    render(<Sidebar />);
    const historyBtn = screen.getByRole("button", { name: /history/i });
    expect(historyBtn).not.toHaveAttribute("aria-current");
  });

  it("updates active page when a nav item is clicked", () => {
    render(<Sidebar />);
    const historyBtn = screen.getByRole("button", { name: /history/i });
    act(() => {
      fireEvent.click(historyBtn);
    });
    expect(historyBtn).toHaveAttribute("aria-current", "page");
    expect(useNavigationStore.getState().currentPage).toBe("history");
  });

  it("renders the application wordmark", () => {
    render(<Sidebar />);
    expect(screen.getByText("Ground Control")).toBeInTheDocument();
  });

  it("has a nav landmark with accessible label", () => {
    render(<Sidebar />);
    expect(screen.getByRole("navigation", { name: /application navigation/i })).toBeInTheDocument();
  });

  describe("version label", () => {
    beforeEach(() => {
      fakeAppVersion.version = "1.2.3";
      fakeAppVersion.isLoading = false;
    });

    it("shows the version returned by the hook", () => {
      render(<Sidebar />);
      expect(screen.getByLabelText("Application version 1.2.3")).toHaveTextContent(
        "v1.2.3",
      );
    });

    it("opens About from its dedicated navigation button", () => {
      render(<Sidebar />);
      act(() => {
        fireEvent.click(screen.getByRole("button", { name: "About" }));
      });
      expect(useNavigationStore.getState().currentPage).toBe("about");
    });

    it("shows no version text while loading", () => {
      fakeAppVersion.version = null;
      fakeAppVersion.isLoading = true;
      render(<Sidebar />);
      expect(screen.getByLabelText("Application version")).toHaveTextContent("");
    });

    it("shows a placeholder when the version is unavailable", () => {
      fakeAppVersion.version = null;
      render(<Sidebar />);
      expect(screen.getByLabelText("Application version")).toHaveTextContent("v-");
    });
  });

  describe("update indicator", () => {
    it("does not show an update indicator", () => {
      render(<Sidebar />);
      expect(screen.queryByRole("button", { name: /update available/i })).toBeNull();
    });
  });

  describe("platform window chrome", () => {
    afterEach(() => {
      vi.unstubAllGlobals();
    });

    it("renders the custom window buttons on Windows", () => {
      vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64)", platform: "Win32" });
      render(<Sidebar />);
      expect(screen.getByRole("button", { name: "Minimise" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Maximise" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument();
    });

    it("hides custom window buttons on macOS and reserves space for traffic lights", () => {
      vi.stubGlobal("navigator", {
        userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15",
        platform: "MacIntel",
      });
      render(<Sidebar />);
      expect(screen.getByText("Ground Control")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Minimise" })).toBeNull();
      expect(screen.queryByRole("button", { name: "Maximise" })).toBeNull();
      expect(screen.queryByRole("button", { name: "Close" })).toBeNull();
      const logoRow = screen.getByText("Ground Control").parentElement;
      expect(logoRow).toHaveClass("pt-7");
      expect(logoRow).toHaveAttribute("data-tauri-drag-region");
    });
  });
});

// ---------------------------------------------------------------------------
// Layout tests
// ---------------------------------------------------------------------------

describe("Layout", () => {
  beforeEach(() => {
    resetNavigation();
  });

  it("does not check or show a global prompt on app render", () => {
    const fake = createFakeUpdater();
    render(
      <UpdaterContext.Provider value={fake.service}>
        <Layout />
      </UpdaterContext.Provider>,
    );
    expect(fake.checkForUpdate).not.toHaveBeenCalled();
    expect(fake.installUpdate).not.toHaveBeenCalled();
    expect(fake.openReleasePage).not.toHaveBeenCalled();
    expect(screen.queryByRole("status", { name: /application update/i })).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows no update banner by default", () => {
    render(<Layout />);
    expect(screen.queryByText(/is available/)).toBeNull();
  });

  it("renders the sidebar", () => {
    render(<Layout />);
    expect(screen.getByRole("navigation")).toBeInTheDocument();
  });

  it("renders the main content area", () => {
    render(<Layout />);
    expect(screen.getByRole("main")).toBeInTheDocument();
  });

  it("renders the default page (Dashboard) content", () => {
    render(<Layout />);
    expect(screen.getAllByText(/dashboard/i).length).toBeGreaterThan(0);
  });

  it("switches page content when navigation changes", async () => {
    render(<Layout />);
    act(() => useNavigationStore.getState().navigate("history"));
    expect(await screen.findByRole("heading", { name: "History page" })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// Navigation store tests
// ---------------------------------------------------------------------------

describe("useNavigationStore", () => {
  beforeEach(() => {
    resetNavigation();
  });

  it("starts on dashboard", () => {
    expect(useNavigationStore.getState().currentPage).toBe("dashboard");
  });

  it("navigate() updates currentPage", () => {
    act(() => useNavigationStore.getState().navigate("settings"));
    expect(useNavigationStore.getState().currentPage).toBe("settings");
  });

  it("navigate() replaces the previous page", () => {
    act(() => useNavigationStore.getState().navigate("audio"));
    act(() => useNavigationStore.getState().navigate("about"));
    expect(useNavigationStore.getState().currentPage).toBe("about");
  });
});



