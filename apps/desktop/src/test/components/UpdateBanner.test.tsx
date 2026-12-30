/** Tests for the non-layout-shifting update banner. */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { UpdateBanner } from "@/components/updates/UpdateBanner";
import { UpdaterContext } from "@/hooks/useUpdateCheck";
import { useUpdatesStore } from "@/stores/updates";
import { createFakeUpdater, UPDATE_INFO, type FakeUpdater } from "@/test/lib/fakeUpdater";

let fake: FakeUpdater;

beforeEach(() => {
  useUpdatesStore.getState().reset();
  fake = createFakeUpdater();
});

function renderBanner(overrides: { dismissed?: string | null; onDismiss?: (v: string) => void } = {}) {
  return render(
    <UpdaterContext.Provider value={fake.service}>
      <UpdateBanner
        dismissedVersion={overrides.dismissed ?? null}
        onDismiss={overrides.onDismiss ?? vi.fn()}
        onOpenSettings={vi.fn()}
      />
    </UpdaterContext.Provider>,
  );
}

describe("UpdateBanner", () => {
  it("shows progress while the background download runs", () => {
    useUpdatesStore.setState({
      status: "downloading",
      info: UPDATE_INFO,
      progress: { downloaded: 50, total: 100 },
    });
    renderBanner();

    expect(screen.getByRole("status")).toHaveTextContent("Downloading Ground Control 1.4.0");
    expect(screen.getByText("50% downloaded")).toBeInTheDocument();
  });

  it("offers one-click restart after verification", async () => {
    useUpdatesStore.setState({ status: "ready", info: UPDATE_INFO });
    renderBanner();

    fireEvent.click(screen.getByRole("button", { name: "Restart to update" }));

    await waitFor(() => expect(fake.installUpdate).toHaveBeenCalledOnce());
  });

  it("can be dismissed for the offered version", () => {
    const onDismiss = vi.fn();
    useUpdatesStore.setState({ status: "ready", info: UPDATE_INFO });
    renderBanner({ onDismiss });

    fireEvent.click(screen.getByRole("button", { name: "Remind me later" }));

    expect(onDismiss).toHaveBeenCalledWith("1.4.0");
  });

  it("stays hidden for a dismissed version", () => {
    useUpdatesStore.setState({ status: "ready", info: UPDATE_INFO });
    renderBanner({ dismissed: "1.4.0" });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
