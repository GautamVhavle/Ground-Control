/**
 * Unit tests for the About page component.
 */

import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { About } from "@/pages/About";
import type { HealthResponse, SystemInfoResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Mocks - TanStack Query
// ---------------------------------------------------------------------------

const mockUseQuery = vi.fn();

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
}));

// ---------------------------------------------------------------------------
// Mocks - Framer Motion (avoid animation issues in tests)
// ---------------------------------------------------------------------------

vi.mock("framer-motion", () => ({
  m: {
    div: ({ children, ...props }: React.PropsWithChildren<Record<string, unknown>>) => {
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      const { custom, initial, animate, variants, ...rest } = props;
      return <div {...rest}>{children}</div>;
    },
  },
}));

// ---------------------------------------------------------------------------
// Mocks - connection store
// ---------------------------------------------------------------------------

const fakeConnection = {
  status: "connected" as "connected" | "disconnected" | "connecting" | "error",
  backendUrl: "http://127.0.0.1:8741",
};

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector?: (s: typeof fakeConnection) => unknown) =>
    selector ? selector(fakeConnection) : fakeConnection,
  ),
}));

// ---------------------------------------------------------------------------
// Mocks - HTTP services
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchHealth: vi.fn(),
  fetchSystemInfo: vi.fn(),
}));

// ---------------------------------------------------------------------------
// Mocks - app version hook
// ---------------------------------------------------------------------------

const fakeAppVersion: { version: string | null; isLoading: boolean } = {
  version: "1.2.3",
  isLoading: false,
};

vi.mock("@/hooks/useAppVersion", () => ({
  useAppVersion: () => fakeAppVersion,
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_HEALTH: HealthResponse = {
  status: "ok",
  version: "1.2.3",
  uptime_seconds: 3600,
  modules: ["speech"],
};

const BASE_SYSINFO: SystemInfoResponse = {
  app_version: "1.2.3",
  gpu: { cuda_available: false, has_gpu: false, devices: [], error: null },
  disk: { path: "C:\\", free_mb: 50000, free_gb: 48.83, total_gb: 237.5, used_percent: 79.4 },
  process: { pid: 1234, memory_mb: 185.3, cpu_percent: 2.5 },
  platform: {
    os_name: "Windows",
    os_version: "10.0.22631",
    os_build: "10.0.22631",
    architecture: "AMD64",
    processor: "Intel64 Family 6 Model 154",
    cpu_count: 12,
    total_ram_gb: 16.0,
    hostname: "DEV-MACHINE",
    python_version: "3.12.10",
  },
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function setupQueries(
  health: HealthResponse | null = BASE_HEALTH,
  sysInfo: SystemInfoResponse | null = BASE_SYSINFO,
  isLoading = false,
): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "health") return { data: health, isLoading };
    if (queryKey[0] === "system-info") return { data: sysInfo, isLoading };
    return { data: null, isLoading };
  });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  fakeConnection.status = "connected";
  fakeAppVersion.version = "1.2.3";
  setupQueries();
});

describe("About - static content", () => {
  it("renders the About heading", () => {
    render(<About />);
    expect(screen.getByRole("heading", { name: /about/i })).toBeInTheDocument();
  });

  it("renders the Ground Control identity name", () => {
    render(<About />);
    expect(screen.getByRole("heading", { name: "Ground Control" })).toBeInTheDocument();
  });

  it("renders the app version badge from the hook", () => {
    render(<About />);
    expect(screen.getAllByText("v1.2.3").length).toBeGreaterThan(0);
  });

  it("renders a placeholder when the app version is unavailable", () => {
    fakeAppVersion.version = null;
    render(<About />);
    expect(screen.getByText("v-")).toBeInTheDocument();
  });

  it("renders the Product Principles section", () => {
    render(<About />);
    expect(screen.getByText("Product Principles")).toBeInTheDocument();
  });

  it("renders the Local-first principle", () => {
    render(<About />);
    expect(screen.getByText("Local-first")).toBeInTheDocument();
  });

  it("renders the Zero telemetry principle", () => {
    render(<About />);
    expect(screen.getByText("Zero telemetry")).toBeInTheDocument();
  });

  it("renders the System Diagnostics section", () => {
    render(<About />);
    expect(screen.getByText("System Diagnostics")).toBeInTheDocument();
  });

  it("renders the LLM optional principle", () => {
    render(<About />);
    expect(screen.getByText("LLM optional")).toBeInTheDocument();
  });

  it("renders the Offline-capable principle", () => {
    render(<About />);
    expect(screen.getByText("Offline-capable")).toBeInTheDocument();
  });

  it("renders the source code link", () => {
    render(<About />);
    const link = screen.getByRole("link", { name: /github\.com\/GautamVhavle\/Ground-Control/i });
    expect(link).toHaveAttribute("href", "https://github.com/GautamVhavle/Ground-Control");
  });

  it("renders the website link", () => {
    render(<About />);
    const link = screen.getByRole("link", { name: /gautamvhavle\.github\.io\/Ground-Control/i });
    expect(link).toHaveAttribute("href", "https://gautamvhavle.github.io/Ground-Control/");
  });

  it("renders the project MIT license and open-source footer", () => {
    render(<About />);
    expect(screen.getAllByText(/open source under the MIT License/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /MIT License/i })).toHaveAttribute(
      "href",
      "https://github.com/GautamVhavle/Ground-Control/blob/main/LICENSE",
    );
  });

  it("renders the crafted footer with product and privacy identity", () => {
    render(<About />);
    const footer = screen.getByRole("contentinfo");
    expect(footer).toHaveTextContent("A quiet voice layer for your Mac");
    expect(footer).toHaveTextContent("Apple silicon");
    expect(footer).toHaveTextContent("Private by default");
    expect(footer).toHaveTextContent("Open source");
    expect(screen.getByRole("link", { name: /Built in the open/i })).toHaveAttribute(
      "href",
      "https://github.com/GautamVhavle/Ground-Control",
    );
  });
});

describe("About - backend version badge", () => {
  it("shows backend version badge when health data is available", () => {
    setupQueries(BASE_HEALTH);
    render(<About />);
    expect(screen.getByText(/backend v1\.2\.3/i)).toBeInTheDocument();
  });

  it("does not flag a mismatch when app and backend versions match", () => {
    render(<About />);
    expect(screen.queryByText(/version mismatch/i)).not.toBeInTheDocument();
  });

  it("flags a mismatch when app and backend versions differ", () => {
    setupQueries({ ...BASE_HEALTH, version: "9.9.9" });
    render(<About />);
    expect(screen.getByText(/version mismatch/i)).toBeInTheDocument();
  });

  it("does not show backend version badge when health is null", () => {
    setupQueries(null);
    render(<About />);
    expect(screen.queryByText(/backend v/i)).not.toBeInTheDocument();
  });
});

describe("About - system diagnostics", () => {
  it("renders system diagnostics section when data is available", () => {
    setupQueries(BASE_HEALTH, BASE_SYSINFO);
    render(<About />);
    expect(screen.getByText("System Diagnostics")).toBeInTheDocument();
  });

  it("displays hostname from platform info", () => {
    setupQueries(BASE_HEALTH, BASE_SYSINFO);
    render(<About />);
    expect(screen.getByText("DEV-MACHINE")).toBeInTheDocument();
  });

  it("displays backend memory usage", () => {
    setupQueries(BASE_HEALTH, BASE_SYSINFO);
    render(<About />);
    expect(screen.getAllByText("185 MB").length).toBeGreaterThan(0);
  });

  it("displays total RAM", () => {
    setupQueries(BASE_HEALTH, BASE_SYSINFO);
    render(<About />);
    expect(screen.getByText("16 GB")).toBeInTheDocument();
  });

  it("shows fallback message when system info is unavailable", () => {
    setupQueries(BASE_HEALTH, null);
    render(<About />);
    expect(screen.getByText(/connect to the backend/i)).toBeInTheDocument();
  });
});

describe("About - licences and attributions", () => {
  it("renders the Licences & attributions heading", () => {
    render(<About />);
    expect(screen.getByText("Licences & attributions")).toBeInTheDocument();
  });

  it("credits Phonon 2.5 English under CC-BY-4.0 with the modification notice", () => {
    render(<About />);
    expect(screen.getByText("Phonon 2.5 English and Phonon-2")).toBeInTheDocument();
    expect(screen.getAllByText("CC-BY-4.0").length).toBeGreaterThan(0);
    expect(screen.getByText(/fermion research, derived from nvidia/i)).toBeInTheDocument();
    expect(screen.getByText(/modified and quantised/i)).toBeInTheDocument();
  });

  it("lists fermion-research as Apache-2.0 and PyTorch as BSD-3-Clause", () => {
    render(<About />);
    expect(screen.getByText("fermion-research")).toBeInTheDocument();
    expect(screen.getAllByText("Apache-2.0").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("PyTorch")).toBeInTheDocument();
    expect(screen.getByText("BSD-3-Clause")).toBeInTheDocument();
  });

  it("credits Kokoro under Apache-2.0 and espeak-ng under GPL-3.0 in the voice worker", () => {
    render(<About />);
    expect(screen.getByText("Kokoro-82M (voice model)")).toBeInTheDocument();
    expect(screen.getByText("espeak-ng and phonemizer")).toBeInTheDocument();
    expect(screen.getByText("GPL-3.0")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /GPL-3.0 licence/ })).toHaveAttribute(
      "href",
      "https://www.gnu.org/licenses/gpl-3.0.html",
    );
  });

  it.each([
    ["Phonon-2 on Hugging Face", "https://huggingface.co/FermionResearch/Phonon-2"],
    ["NVIDIA parakeet-tdt-0.6b-v3", "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3"],
    ["CC-BY-4.0 licence", "https://creativecommons.org/licenses/by/4.0/"],
    ["Phonon on GitHub", "https://github.com/fermionresearch/phonon"],
  ])("links %s externally and safely", (name, href) => {
    render(<About />);
    const link = screen.getByRole("link", { name });
    expect(link).toHaveAttribute("href", href);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noreferrer noopener");
  });
});
