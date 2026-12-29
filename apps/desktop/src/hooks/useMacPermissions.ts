import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { invoke, isTauri } from "@tauri-apps/api/core";

import { isMacOS } from "@/lib/platform";
import { fetchPermissions, reloadHotkeys } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";

export type PrivacyPane =
  "accessibility" | "input_monitoring" | "screen_recording" | "microphone";
export type MacPermissionStatus = Record<PrivacyPane, boolean | null>;

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** The bundle owns the grants. The sidecar owns the keyboard listener and screenshot capture. */
export function useMacPermissions() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const connected = useConnectionStore((s) => s.status === "connected");
  const isMac = isMacOS();
  const inTauri = isTauri();
  const [pending, setPending] = useState<PrivacyPane | null>(null);
  const [checking, setChecking] = useState(false);
  const checkingRef = useRef(false);

  const native = useQuery({
    queryKey: ["mac-permissions-native"],
    queryFn: () => invoke<MacPermissionStatus & { post_events?: boolean }>("mac_permission_status"),
    enabled: isMac && inTauri,
    staleTime: 1_000,
    retry: false,
  });
  const backend = useQuery({
    queryKey: ["system-permissions", backendUrl],
    queryFn: () => fetchPermissions(backendUrl),
    enabled: isMac && connected,
    staleTime: 1_000,
    retry: false,
  });

  const { refetch: refetchNative } = native;
  const { refetch: refetchBackend } = backend;
  const refresh = useCallback(async () => {
    if (checkingRef.current || !isMac) return;
    checkingRef.current = true;
    setChecking(true);
    try {
      const [app, worker] = await Promise.all([
        inTauri ? refetchNative({ cancelRefetch: false }) : null,
        connected ? refetchBackend({ cancelRefetch: false }) : null,
      ]);
      // A working tap should survive focus changes, especially during a held shortcut.
      if (
        app?.isSuccess &&
        worker?.isSuccess &&
        app.data.accessibility &&
        worker.data.accessibility &&
        !worker.data.native_hotkeys &&
        worker.data.hotkey_listener_active === false
      ) {
        await reloadHotkeys(backendUrl);
        await refetchBackend();
      }
    } catch (err) {
      notify.error("Could not restart the shortcut listener", errorMessage(err));
    } finally {
      checkingRef.current = false;
      setChecking(false);
    }
  }, [
    isMac,
    inTauri,
    connected,
    backendUrl,
    refetchNative,
    refetchBackend,
  ]);

  useEffect(() => {
    if (!isMac || pending) return;
    const onReturn = () => {
      if (!document.hidden) void refresh();
    };
    window.addEventListener("focus", onReturn);
    document.addEventListener("visibilitychange", onReturn);
    return () => {
      window.removeEventListener("focus", onReturn);
      document.removeEventListener("visibilitychange", onReturn);
    };
  }, [isMac, pending, refresh]);

  const openSettings = useCallback((pane: PrivacyPane) => {
    void invoke("open_privacy_settings", { pane }).catch((err: unknown) => {
      notify.error("Could not open System Settings", errorMessage(err));
    });
  }, []);

  const requestPermission = useCallback(
    async (pane: PrivacyPane) => {
      if (pending) return;
      setPending(pane);
      try {
        await invoke("request_mac_permission", { pane });
      } catch (err) {
        notify.error("Could not request permission", errorMessage(err));
      } finally {
        await refresh();
        setPending(null);
      }
    },
    [pending, refresh],
  );

  const restartApp = useCallback(() => {
    void invoke("restart_app").catch((err: unknown) => {
      notify.error("Could not restart Ground Control", errorMessage(err));
    });
  }, []);

  const app = native.isError ? undefined : native.data;
  const worker = connected && !backend.isError ? backend.data : undefined;
  const grants = inTauri ? app : worker;
  // CoreGraphics exposes a fresh Accessibility grant immediately, while AXIsProcessTrusted
  // can stay cached as false until the process restarts. Treat either positive probe as a
  // real grant, then surface the restart needed to refresh the cached process state.
  const accessibilityGranted = inTauri
    ? Boolean(app?.accessibility || app?.post_events)
    : worker?.accessibility ?? null;
  const status: MacPermissionStatus | null = grants
    ? {
        accessibility: accessibilityGranted,
        input_monitoring: grants.input_monitoring ?? null,
        screen_recording: grants.screen_recording,
        microphone: grants.microphone,
      }
    : null;

  const shortcutUnavailable =
    !worker?.native_hotkeys &&
    !!app &&
    !!worker &&
    Boolean(app.accessibility && worker.accessibility === false);

  const pasteAvailable = worker?.post_events ?? worker?.accessibility ?? app?.post_events;
  const staleAccessibilityGrant = Boolean(
    (app?.post_events && app.accessibility !== true) ||
      (worker && accessibilityGranted && worker.accessibility === false),
  );
  const restartRequired =
    shortcutUnavailable ||
    staleAccessibilityGrant ||
    Boolean(app?.accessibility && pasteAvailable === false) ||
    Boolean(app?.screen_recording && worker?.screen_recording === false);

  return {
    shortcutUnavailable,
    nativeHotkeys: worker?.native_hotkeys === true,
    pasteAvailable,
    isMac,
    status,
    canRequest: inTauri,
    isLoading: native.isLoading || (!inTauri && backend.isLoading),
    isChecking:
      checking ||
      native.isFetching ||
      backend.isFetching ||
      pending !== null,
    failed: native.isError || backend.isError,
    pending,
    restartRequired,
    refresh,
    requestPermission,
    openSettings,
    restartApp,
  };
}
