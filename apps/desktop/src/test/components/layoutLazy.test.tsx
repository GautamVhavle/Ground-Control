/**
 * Tests for lazy page loading in Layout: skeleton fallback, error boundary and retry.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Layout } from "@/components/layout/Layout";
import { useNavigationStore } from "@/stores/navigation";

const deferred = vi.hoisted(() => {
  let resolve: () => void = () => {};
  const promise = new Promise<void>((r) => {
    resolve = r;
  });
  return { promise, resolve };
});

const chunkState = vi.hoisted(() => ({ failuresLeft: 1, loads: 0 }));

vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({
    isMaximized: vi.fn().mockResolvedValue(false),
    minimize: vi.fn(),
    maximize: vi.fn(),
    unmaximize: vi.fn(),
    onResized: vi.fn().mockResolvedValue(() => {}),
    close: vi.fn(),
  }),
}));

vi.mock("@/components/notifications/NotificationContainer", () => ({
  NotificationContainer: () => null,
}));

vi.mock("@/hooks/useAppVersion", () => ({
  useAppVersion: () => ({ version: "1.2.3", isLoading: false }),
}));

vi.mock("@/pages/Dashboard", () => ({
  Dashboard: () => <h1>Dashboard page</h1>,
}));

vi.mock("@/pages/History", async () => {
  await deferred.promise;
  return { History: () => <h1>History page</h1> };
});

vi.mock("@/pages/Audio", () => {
  chunkState.loads += 1;
  if (chunkState.failuresLeft > 0) {
    chunkState.failuresLeft -= 1;
    throw new Error("Failed to fetch dynamically imported module");
  }
  return { Audio: () => <h1>Audio page</h1> };
});

function navigateTo(page: Parameters<ReturnType<typeof useNavigationStore.getState>["navigate"]>[0]): void {
  act(() => useNavigationStore.getState().navigate(page));
}

function renderLayout(): void {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Layout />
    </QueryClientProvider>,
  );
}

describe("Layout lazy pages", () => {
  beforeEach(() => {
    useNavigationStore.setState({ currentPage: "dashboard" });
  });

  it("renders Dashboard eagerly without a skeleton", () => {
    renderLayout();
    expect(screen.getByRole("heading", { name: "Dashboard page" })).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: /loading page/i })).not.toBeInTheDocument();
  });

  it("shows the skeleton while a page chunk loads, then the page", async () => {
    renderLayout();
    navigateTo("history");

    expect(screen.getByRole("status", { name: /loading page/i })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "History page" })).not.toBeInTheDocument();

    deferred.resolve();
    expect(await screen.findByRole("heading", { name: "History page" })).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: /loading page/i })).not.toBeInTheDocument();
  });

  it("shows an error message when a chunk fails and recovers on retry", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    renderLayout();
    navigateTo("audio");

    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn.t be shown/i);
    expect(screen.queryByText(/dynamically imported/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /try again/i }));

    expect(await screen.findByRole("heading", { name: "Audio page" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(chunkState.loads).toBeGreaterThanOrEqual(2);
  });
});

