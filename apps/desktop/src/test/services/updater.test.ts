/**
 * Unit tests for the Tauri updater service wrapper.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

import { createUpdaterService, UpdaterError } from "@/services/updater";
import { UPDATE_INFO } from "@/test/lib/fakeUpdater";

type EventCallback = (event: { payload: unknown }) => void;

const mockInvoke = vi.fn<(command: string, args?: unknown) => Promise<unknown>>();
const mockIsTauri = vi.fn<() => boolean>();
const mockListen = vi.fn<(event: string, callback: EventCallback) => Promise<() => void>>();

vi.mock("@tauri-apps/api/core", () => ({
  invoke: (command: string, args?: unknown) => mockInvoke(command, args),
  isTauri: () => mockIsTauri(),
}));
vi.mock("@tauri-apps/api/event", () => ({
  listen: (event: string, callback: EventCallback) => mockListen(event, callback),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockIsTauri.mockReturnValue(true);
});

describe("createUpdaterService - availability", () => {
  it("reports availability from the Tauri runtime", () => {
    const service = createUpdaterService();
    expect(service.isAvailable()).toBe(true);
    mockIsTauri.mockReturnValue(false);
    expect(service.isAvailable()).toBe(false);
  });
});

describe("createUpdaterService - checkForUpdate", () => {
  it("returns the update reported by the check_for_update command", async () => {
    mockInvoke.mockResolvedValue(UPDATE_INFO);
    await expect(createUpdaterService().checkForUpdate()).resolves.toEqual(UPDATE_INFO);
    expect(mockInvoke).toHaveBeenCalledWith("check_for_update", undefined);
  });

  it("returns null when the app is up to date", async () => {
    mockInvoke.mockResolvedValue(null);
    await expect(createUpdaterService().checkForUpdate()).resolves.toBeNull();
  });

  it("wraps a string rejection in an UpdaterError carrying that message", async () => {
    mockInvoke.mockRejectedValue("Update server unreachable");
    const error = await createUpdaterService()
      .checkForUpdate()
      .catch((reason: unknown) => reason);
    expect(error).toBeInstanceOf(UpdaterError);
    expect((error as UpdaterError).message).toBe("Update server unreachable");
  });

  it("hides non-string rejection details behind a generic message", async () => {
    mockInvoke.mockRejectedValue(new Error("C:\\secret\\path failed"));
    await expect(createUpdaterService().checkForUpdate()).rejects.toThrow(
      "The update check failed. Check your connection and try again.",
    );
  });

  it("resolves null without calling Tauri outside the shell", async () => {
    mockIsTauri.mockReturnValue(false);
    await expect(createUpdaterService().checkForUpdate()).resolves.toBeNull();
    expect(mockInvoke).not.toHaveBeenCalled();
  });
});

describe("createUpdaterService - installUpdate", () => {
  it("invokes install_update", async () => {
    mockInvoke.mockResolvedValue(undefined);
    await createUpdaterService().installUpdate();
    expect(mockInvoke).toHaveBeenCalledWith("install_update", undefined);
  });

  it("surfaces the user-safe string the command rejects with", async () => {
    mockInvoke.mockRejectedValue("The update signature could not be verified");
    await expect(createUpdaterService().installUpdate()).rejects.toThrow(
      "The update signature could not be verified",
    );
  });

  it("rejects with an UpdaterError outside the shell", async () => {
    mockIsTauri.mockReturnValue(false);
    await expect(createUpdaterService().installUpdate()).rejects.toBeInstanceOf(UpdaterError);
    expect(mockInvoke).not.toHaveBeenCalled();
  });
});

describe("createUpdaterService - downloadUpdate", () => {
  it("invokes download_update without installing", async () => {
    mockInvoke.mockResolvedValue(undefined);
    await createUpdaterService().downloadUpdate();
    expect(mockInvoke).toHaveBeenCalledWith("download_update", undefined);
  });

  it("surfaces a safe download error", async () => {
    mockInvoke.mockRejectedValue("The downloaded update could not be saved.");
    await expect(createUpdaterService().downloadUpdate()).rejects.toThrow(
      "The downloaded update could not be saved.",
    );
  });
});

describe("createUpdaterService - openReleasePage", () => {
  it("passes the version to open_release_page", async () => {
    mockInvoke.mockResolvedValue(undefined);
    await createUpdaterService().openReleasePage("1.4.0");
    expect(mockInvoke).toHaveBeenCalledWith("open_release_page", { version: "1.4.0" });
  });

  it("passes null when no version is known", async () => {
    mockInvoke.mockResolvedValue(undefined);
    await createUpdaterService().openReleasePage(null);
    expect(mockInvoke).toHaveBeenCalledWith("open_release_page", { version: null });
  });

  it("reports a failure to open the page", async () => {
    mockInvoke.mockRejectedValue("The release page could not be opened.");
    await expect(createUpdaterService().openReleasePage("1.4.0")).rejects.toThrow(
      "The release page could not be opened.",
    );
  });
});

describe("createUpdaterService - events", () => {
  it("forwards well-formed progress payloads and ignores malformed ones", async () => {
    const unlisten = vi.fn();
    let callback: EventCallback | undefined;
    mockListen.mockImplementation((_event, cb) => {
      callback = cb;
      return Promise.resolve(unlisten);
    });
    const handler = vi.fn();

    const stop = await createUpdaterService().onProgress(handler);

    expect(mockListen).toHaveBeenCalledWith("update://progress", expect.any(Function));
    callback?.({ payload: { downloaded: 10, total: 100 } });
    callback?.({ payload: { downloaded: 20, total: null } });
    callback?.({ payload: { downloaded: "x", total: 1 } });
    callback?.({ payload: null });
    expect(handler.mock.calls).toEqual([
      [{ downloaded: 10, total: 100 }],
      [{ downloaded: 20, total: null }],
    ]);

    stop();
    expect(unlisten).toHaveBeenCalledOnce();
  });

  it("notifies when the installing event arrives", async () => {
    let callback: EventCallback | undefined;
    mockListen.mockImplementation((_event, cb) => {
      callback = cb;
      return Promise.resolve(() => {});
    });
    const handler = vi.fn();

    await createUpdaterService().onInstalling(handler);

    expect(mockListen).toHaveBeenCalledWith("update://installing", expect.any(Function));
    callback?.({ payload: null });
    expect(handler).toHaveBeenCalledOnce();
  });

  it("notifies when the restarting event arrives", async () => {
    let callback: EventCallback | undefined;
    mockListen.mockImplementation((_event, cb) => {
      callback = cb;
      return Promise.resolve(() => {});
    });
    const handler = vi.fn();

    await createUpdaterService().onRestarting(handler);

    expect(mockListen).toHaveBeenCalledWith("update://restarting", expect.any(Function));
    callback?.({ payload: null });
    expect(handler).toHaveBeenCalledOnce();
  });

  it("wraps a listen failure in an UpdaterError", async () => {
    mockListen.mockRejectedValue(new Error("no event system"));
    await expect(createUpdaterService().onProgress(vi.fn())).rejects.toBeInstanceOf(UpdaterError);
    await expect(createUpdaterService().onInstalling(vi.fn())).rejects.toBeInstanceOf(UpdaterError);
  });

  it("returns inert subscriptions outside the shell", async () => {
    mockIsTauri.mockReturnValue(false);
    const stop = await createUpdaterService().onProgress(vi.fn());
    const stopInstalling = await createUpdaterService().onInstalling(vi.fn());
    const stopRestarting = await createUpdaterService().onRestarting(vi.fn());
    expect(() => {
      stop();
      stopInstalling();
      stopRestarting();
    }).not.toThrow();
    expect(mockListen).not.toHaveBeenCalled();
  });
});
