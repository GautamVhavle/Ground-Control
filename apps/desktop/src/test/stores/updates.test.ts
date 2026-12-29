/**
 * Unit tests for the updates store state machine.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

import { UpdaterError } from "@/services/updater";
import { useUpdatesStore, type UpdateDeps } from "@/stores/updates";
import { createFakeUpdater, UPDATE_INFO, type FakeUpdater } from "@/test/lib/fakeUpdater";

let fake: FakeUpdater;
let deps: UpdateDeps;

const state = () => useUpdatesStore.getState();

beforeEach(() => {
  useUpdatesStore.getState().reset();
  fake = createFakeUpdater();
  deps = { service: fake.service };
});

describe("useUpdatesStore - manual check", () => {
  it("shows checking before recording an available update", async () => {
    fake.checkForUpdate.mockResolvedValue(UPDATE_INFO);
    const seen: string[] = [];
    const unsubscribe = useUpdatesStore.subscribe((s) => seen.push(s.status));

    await state().check(deps);
    unsubscribe();

    expect(seen[0]).toBe("checking");
    expect(state().status).toBe("available");
    expect(state().info).toEqual(UPDATE_INFO);
  });

  it("shows a failed check as an error", async () => {
    fake.checkForUpdate.mockRejectedValue(new UpdaterError("offline"));

    await state().check(deps);

    expect(state().status).toBe("error");
    expect(state().errorMessage).toBe("offline");
    expect(state().upToDate).toBe(false);
  });

  it("clears a previously available update when the app is now up to date", async () => {
    fake.checkForUpdate.mockResolvedValueOnce(UPDATE_INFO).mockResolvedValueOnce(null);

    await state().check(deps);
    await state().check(deps);

    expect(state().status).toBe("idle");
    expect(state().info).toBeNull();
    expect(state().upToDate).toBe(true);
  });

  it("does not run while an install is in progress", async () => {
    useUpdatesStore.setState({ status: "downloading", info: UPDATE_INFO });
    await state().check(deps);
    useUpdatesStore.setState({ status: "installing", info: UPDATE_INFO });
    await state().check(deps);

    expect(fake.checkForUpdate).not.toHaveBeenCalled();
  });

  it("does not overwrite an install that started while the check was in flight", async () => {
    let resolveCheck: (value: typeof UPDATE_INFO) => void = () => {};
    fake.checkForUpdate.mockReturnValue(
      new Promise((resolve) => {
        resolveCheck = resolve;
      }),
    );

    const pending = state().check(deps);
    useUpdatesStore.setState({ status: "downloading", info: UPDATE_INFO });
    resolveCheck(UPDATE_INFO);
    await pending;

    expect(state().status).toBe("downloading");
  });
  it("uses a generic message for unexpected errors", async () => {
    fake.checkForUpdate.mockRejectedValue(new Error("C:\\internal\\detail"));

    await state().check(deps);

    expect(state().errorMessage).toBe("Something went wrong with the update. Please try again.");
  });

  it("clears an older update when a new check finds no update", async () => {
    useUpdatesStore.setState({ status: "available", info: UPDATE_INFO });

    await state().check(deps);

    expect(state().info).toBeNull();
    expect(state().status).toBe("idle");
    expect(state().upToDate).toBe(true);
  });

  it("ignores a check while another check or install is running", async () => {
    for (const status of ["checking", "downloading", "installing"] as const) {
      useUpdatesStore.setState({ status });
      await state().check(deps);
    }

    expect(fake.checkForUpdate).not.toHaveBeenCalled();
  });

  it("does not overwrite an install that starts while a check is pending", async () => {
    let resolveCheck: (value: typeof UPDATE_INFO) => void = () => {};
    fake.checkForUpdate.mockReturnValue(
      new Promise((resolve) => {
        resolveCheck = resolve;
      }),
    );

    const pending = state().check(deps);
    useUpdatesStore.setState({ status: "downloading", info: UPDATE_INFO });
    resolveCheck(UPDATE_INFO);
    await pending;

    expect(state().status).toBe("downloading");
  });
});

describe("useUpdatesStore - manual check", () => {
  it("passes through checking and reports up to date", async () => {
    const seen: string[] = [];
    const unsubscribe = useUpdatesStore.subscribe((s) => seen.push(s.status));

    await state().check(deps);
    unsubscribe();

    expect(seen[0]).toBe("checking");
    expect(state().status).toBe("idle");
    expect(state().upToDate).toBe(true);
  });

  it("surfaces a failure with the service message", async () => {
    fake.checkForUpdate.mockRejectedValue(new UpdaterError("Update server unreachable"));

    await state().check(deps);

    expect(state().status).toBe("error");
    expect(state().errorMessage).toBe("Update server unreachable");
    expect(state().failedAction).toBe("check");
  });

  it("uses a generic message for unexpected errors", async () => {
    fake.checkForUpdate.mockRejectedValue(new Error("C:\\internal\\detail"));

    await state().check(deps);

    expect(state().errorMessage).toBe("Something went wrong with the update. Please try again.");
  });

  it("can be retried after a failure", async () => {
    fake.checkForUpdate.mockRejectedValueOnce(new UpdaterError("offline"));
    await state().check(deps);

    fake.checkForUpdate.mockResolvedValueOnce(UPDATE_INFO);
    await state().check(deps);

    expect(state().status).toBe("available");
    expect(state().errorMessage).toBeNull();
  });

  it("ignores a request while another check is running", async () => {
    useUpdatesStore.setState({ status: "checking" });
    await state().check(deps);
    expect(fake.checkForUpdate).not.toHaveBeenCalled();
  });
});

describe("useUpdatesStore - install", () => {
  beforeEach(() => {
    useUpdatesStore.setState({ status: "available", info: UPDATE_INFO });
  });

  it("downloads, tracks progress, reaches installing and unsubscribes", async () => {
    let finish: () => void = () => {};
    fake.installUpdate.mockReturnValue(
      new Promise<void>((resolve) => {
        finish = resolve;
      }),
    );

    const pending = state().install(fake.service);
    await vi.waitFor(() => expect(fake.installUpdate).toHaveBeenCalled());
    expect(state().status).toBe("downloading");

    fake.emitProgress({ downloaded: 50, total: 100 });
    expect(state().progress).toEqual({ downloaded: 50, total: 100 });

    fake.emitInstalling();
    expect(state().status).toBe("installing");

    finish();
    await pending;
    expect(state().status).toBe("installing");
    expect(fake.unsubscribed()).toBe(2);
  });

  it("moves to installing when the command resolves without an installing event", async () => {
    await state().install(fake.service);
    expect(state().status).toBe("installing");
  });

  it("reports a failure and allows retrying", async () => {
    fake.installUpdate.mockRejectedValueOnce(new UpdaterError("Signature check failed"));

    await state().install(fake.service);

    expect(state().status).toBe("error");
    expect(state().errorMessage).toBe("Signature check failed");
    expect(state().failedAction).toBe("install");
    expect(state().info).toEqual(UPDATE_INFO);
    expect(fake.unsubscribed()).toBe(2);

    await state().install(fake.service);
    expect(fake.installUpdate).toHaveBeenCalledTimes(2);
    expect(state().status).toBe("installing");
  });

  it("fails when progress events cannot be subscribed to", async () => {
    const failing = createFakeUpdater();
    failing.service.onProgress = () => Promise.reject(new UpdaterError("no events"));

    await state().install(failing.service);

    expect(state().status).toBe("error");
    expect(failing.installUpdate).not.toHaveBeenCalled();
  });

  it("does nothing without an available update", async () => {
    useUpdatesStore.setState({ status: "idle", info: null });
    await state().install(fake.service);
    expect(fake.installUpdate).not.toHaveBeenCalled();
  });
});
