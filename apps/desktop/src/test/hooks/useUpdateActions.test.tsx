/** Unit tests for the user-initiated updater actions. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";

import { UpdaterContext, useUpdateActions } from "@/hooks/useUpdateCheck";
import { UpdaterError } from "@/services/updater";
import { notify } from "@/stores/notifications";
import { createFakeUpdater, type FakeUpdater } from "@/test/lib/fakeUpdater";

let fake: FakeUpdater;
const notifyError = vi.spyOn(notify, "error");

function wrapper({ children }: { children: ReactNode }): React.JSX.Element {
  return <UpdaterContext.Provider value={fake.service}>{children}</UpdaterContext.Provider>;
}

beforeEach(() => {
  vi.clearAllMocks();
  fake = createFakeUpdater();
});

describe("useUpdateActions", () => {
  it("only opens the unversioned releases page when invoked", async () => {
    const { result } = renderHook(() => useUpdateActions(), { wrapper });

    expect(fake.checkForUpdate).not.toHaveBeenCalled();
    expect(fake.installUpdate).not.toHaveBeenCalled();
    await act(async () => result.current.openReleasePage());

    expect(fake.openReleasePage).toHaveBeenCalledWith(null);
    expect(fake.checkForUpdate).not.toHaveBeenCalled();
    expect(fake.installUpdate).not.toHaveBeenCalled();
  });

  it("surfaces a user-safe opener error", async () => {
    fake.openReleasePage.mockRejectedValueOnce(new UpdaterError("The browser could not be opened."));
    const { result } = renderHook(() => useUpdateActions(), { wrapper });

    await act(async () => result.current.openReleasePage());

    expect(notifyError).toHaveBeenCalledWith(
      "Could not open the release page",
      "The browser could not be opened.",
    );
  });

  it("does not expose unexpected opener error details", async () => {
    fake.openReleasePage.mockRejectedValueOnce(new Error("private filesystem path"));
    const { result } = renderHook(() => useUpdateActions(), { wrapper });

    await act(async () => result.current.openReleasePage());

    expect(notifyError).toHaveBeenCalledWith("Could not open the release page", undefined);
  });
});