/**
 * Typed wrapper over the Tauri update commands and events.
 *
 * The Rust shell owns the release URLs, signature checks and the installer; this
 * module only calls its commands. Outside Tauri (browser dev, Playwright) it
 * behaves as "no updater available".
 */

import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

/** An available update as reported by the `check_for_update` command (snake_case JSON). */
export interface UpdateInfo {
  /** Version of the available release. */
  version: string;
  /** Version of the running app. */
  current_version: string;
  /** Release notes as plain text, if the release has any. */
  notes: string | null;
  /** Publication date (RFC 3339), if known. */
  pub_date: string | null;
  /** Release page URL supplied by the Rust side. */
  release_url: string;
}

/** Download progress; `total` is `null` when the size is unknown. */
export interface UpdateProgress {
  downloaded: number;
  total: number | null;
}

/** Stops listening to an event. */
export type Unsubscribe = () => void;

/** Error thrown by the updater service; `message` is always safe to show to the user. */
export class UpdaterError extends Error {
  /** Creates an error with a user-safe message. */
  constructor(message: string) {
    super(message);
    this.name = "UpdaterError";
  }
}

/** Operations the update UI needs from the Tauri shell. */
export interface UpdaterService {
  /** True when the Tauri runtime (and therefore the updater) is present. */
  isAvailable: () => boolean;
  /** Resolves `null` when up to date; throws {@link UpdaterError} when the check fails. */
  checkForUpdate: () => Promise<UpdateInfo | null>;
  /** Downloads and verifies the pending update without closing the app. */
  downloadUpdate: () => Promise<void>;
  /** Installs the verified download, stops the sidecar and restarts the app. */
  installUpdate: () => Promise<void>;
  /** Opens the release page for `version`, or the releases page when `null`. */
  openReleasePage: (version: string | null) => Promise<void>;
  /** Subscribes to download progress events. */
  onProgress: (handler: (progress: UpdateProgress) => void) => Promise<Unsubscribe>;
  /** Subscribes to the "installer is starting" event. */
  onInstalling: (handler: () => void) => Promise<Unsubscribe>;
  /** Subscribes to the "app is restarting into the update" event. */
  onRestarting: (handler: () => void) => Promise<Unsubscribe>;
}

const CHECK_FAILED = "The update check failed. Check your connection and try again.";
const INSTALL_FAILED = "The update could not be installed. Please try again later.";
const DOWNLOAD_FAILED = "The update could not be downloaded. Check your connection and try again.";
const OPEN_FAILED = "The release page could not be opened.";
const LISTEN_FAILED = "Update progress could not be tracked.";

/** Rust commands reject with user-safe strings; anything else gets the fallback. */
function toUpdaterError(reason: unknown, fallback: string): UpdaterError {
  if (typeof reason === "string" && reason.trim() !== "") {
    return new UpdaterError(reason);
  }
  return new UpdaterError(fallback);
}

function isProgress(payload: unknown): payload is UpdateProgress {
  if (typeof payload !== "object" || payload === null) return false;
  const candidate = payload as Record<string, unknown>;
  return (
    typeof candidate.downloaded === "number" &&
    (candidate.total === null || typeof candidate.total === "number")
  );
}

const noop: Unsubscribe = () => {};

/**
 * Creates the Tauri-backed updater service.
 *
 * @returns A service whose methods are inert when the Tauri runtime is missing.
 */
export function createUpdaterService(): UpdaterService {
  return {
    isAvailable: () => isTauri(),

    async checkForUpdate() {
      if (!isTauri()) return null;
      try {
        return await invoke<UpdateInfo | null>("check_for_update");
      } catch (reason) {
        throw toUpdaterError(reason, CHECK_FAILED);
      }
    },

    async downloadUpdate() {
      if (!isTauri()) throw new UpdaterError(DOWNLOAD_FAILED);
      try {
        await invoke<void>("download_update");
      } catch (reason) {
        throw toUpdaterError(reason, DOWNLOAD_FAILED);
      }
    },

    async installUpdate() {
      if (!isTauri()) throw new UpdaterError(INSTALL_FAILED);
      try {
        await invoke<void>("install_update");
      } catch (reason) {
        throw toUpdaterError(reason, INSTALL_FAILED);
      }
    },

    async openReleasePage(version) {
      if (!isTauri()) throw new UpdaterError(OPEN_FAILED);
      try {
        await invoke<void>("open_release_page", { version });
      } catch (reason) {
        throw toUpdaterError(reason, OPEN_FAILED);
      }
    },

    async onProgress(handler) {
      if (!isTauri()) return noop;
      try {
        return await listen<unknown>("update://progress", (event) => {
          if (isProgress(event.payload)) handler(event.payload);
        });
      } catch (reason) {
        throw toUpdaterError(reason, LISTEN_FAILED);
      }
    },

    async onInstalling(handler) {
      if (!isTauri()) return noop;
      try {
        return await listen<null>("update://installing", () => handler());
      } catch (reason) {
        throw toUpdaterError(reason, LISTEN_FAILED);
      }
    },

    async onRestarting(handler) {
      if (!isTauri()) return noop;
      try {
        return await listen<null>("update://restarting", () => handler());
      } catch (reason) {
        throw toUpdaterError(reason, LISTEN_FAILED);
      }
    },
  };
}
