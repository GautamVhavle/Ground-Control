/** Unit tests for the background update state machine. */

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

describe("useUpdatesStore - checks", () => {
  it("records an available update and the check time", async () => {
    fake.checkForUpdate.mockResolvedValue(UPDATE_INFO);

    await state().check(deps);

    expect(state().status).toBe("available");
    expect(state().info).toEqual(UPDATE_INFO);
    expect(state().lastCheckedAt).toEqual(expect.any(Number));
  });

  it("reports manual failures with safe user-facing messages", async () => {
    fake.checkForUpdate.mockRejectedValueOnce(new UpdaterError("Update server unreachable"));

    await state().check(deps);

    expect(state().status).toBe("error");
    expect(state().failedAction).toBe("check");
    expect(state().errorMessage).toBe("Update server unreachable");
  });

  it("keeps background failures quiet", async () => {
    fake.checkForUpdate.mockRejectedValue(new UpdaterError("offline"));

    await state().check(deps, { silent: true });

    expect(state().status).toBe("idle");
    expect(state().errorMessage).toBeNull();
  });

  it("reports up to date only after a successful empty check", async () => {
    fake.checkForUpdate.mockResolvedValue(null);

    await state().check(deps);

    expect(state().status).toBe("idle");
    expect(state().upToDate).toBe(true);
    expect(state().info).toBeNull();
  });

  it("does not recheck while downloading, ready, or installing", async () => {
    for (const status of ["downloading", "ready", "installing"] as const) {
      useUpdatesStore.setState({ status, info: UPDATE_INFO });
      await state().check(deps);
    }
    expect(fake.checkForUpdate).not.toHaveBeenCalled();
  });
});

describe("useUpdatesStore - download", () => {
  beforeEach(() => {
    useUpdatesStore.setState({ status: "available", info: UPDATE_INFO });
  });

  it("tracks progress and reaches ready without installing", async () => {
    let finish: () => void = () => {};
    fake.downloadUpdate.mockReturnValue(
      new Promise<void>((resolve) => {
        finish = resolve;
      }),
    );

    const pending = state().download(fake.service);
    await vi.waitFor(() => expect(fake.downloadUpdate).toHaveBeenCalledOnce());
    expect(state().status).toBe("downloading");

    fake.emitProgress({ downloaded: 50, total: 100 });
    expect(state().progress).toEqual({ downloaded: 50, total: 100 });

    finish();
    await pending;
    expect(state().status).toBe("ready");
    expect(fake.installUpdate).not.toHaveBeenCalled();
    expect(fake.unsubscribed()).toBe(1);
  });

  it("shows a retryable download error", async () => {
    fake.downloadUpdate.mockRejectedValueOnce(new UpdaterError("Bad signature"));

    await state().download(fake.service);

    expect(state().status).toBe("error");
    expect(state().failedAction).toBe("download");
    expect(state().errorMessage).toBe("Bad signature");

    fake.downloadUpdate.mockResolvedValue(undefined);
    await state().download(fake.service);
    expect(state().status).toBe("ready");
  });

  it("does not download twice concurrently", async () => {
    let finish: () => void = () => {};
    fake.downloadUpdate.mockReturnValue(
      new Promise<void>((resolve) => {
        finish = resolve;
      }),
    );
    const first = state().download(fake.service);
    await state().download(fake.service);
    expect(fake.downloadUpdate).toHaveBeenCalledOnce();
    finish();
    await first;
  });
});

describe("useUpdatesStore - install", () => {
  beforeEach(() => {
    useUpdatesStore.setState({ status: "ready", info: UPDATE_INFO });
  });

  it("invokes install and stays in installing while the app restarts", async () => {
    await state().install(fake.service);

    expect(fake.installUpdate).toHaveBeenCalledOnce();
    expect(state().status).toBe("installing");
    expect(fake.unsubscribed()).toBe(2);
  });

  it("retains the staged update when installation fails and allows retry", async () => {
    fake.installUpdate.mockRejectedValueOnce(new UpdaterError("Could not replace the app"));

    await state().install(fake.service);

    expect(state().status).toBe("error");
    expect(state().failedAction).toBe("install");
    expect(state().errorMessage).toBe("Could not replace the app");

    await state().install(fake.service);
    expect(fake.installUpdate).toHaveBeenCalledTimes(2);
    expect(state().status).toBe("installing");
  });

  it("does nothing before a download is ready", async () => {
    useUpdatesStore.setState({ status: "available", info: UPDATE_INFO });

    await state().install(fake.service);

    expect(fake.installUpdate).not.toHaveBeenCalled();
    expect(state().status).toBe("available");
  });
});
