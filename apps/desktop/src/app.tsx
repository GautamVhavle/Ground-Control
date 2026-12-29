import { useCallback, useEffect, useRef, useState } from "react";
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { Layout } from "@/components/layout/Layout";
import { NotificationContainer } from "@/components/notifications/NotificationContainer";
import { UpdateBanner } from "@/components/updates/UpdateBanner";
import { useDesktopEvents } from "@/hooks/useDesktopEvents";
import { useBackendEventInvalidation } from "@/hooks/useBackendEventInvalidation";
import { useBackendStatusListener } from "@/hooks/useBackendStatusListener";
import { useSpeechFallbackNotification } from "@/hooks/useSpeechFallbackNotification";
import { useBackgroundUpdates } from "@/hooks/useBackgroundUpdates";
import { useUpdater } from "@/hooks/useUpdateCheck";
import { useVoiceAgentEvents } from "@/hooks/useVoiceAgentEvents";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { fetchSettings, patchSettings } from "@/services/http";
import { notify } from "@/stores/notifications";

export function App() {
  const connect = useConnectionStore((s) => s.connect);
  const disconnect = useConnectionStore((s) => s.disconnect);
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const connected = useConnectionStore((s) => s.status === "connected");
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();
  const updater = useUpdater();
  const [localDismissedVersion, setLocalDismissedVersion] = useState<string | null>(null);

  useBackendEventInvalidation();
  useSpeechFallbackNotification();
  useVoiceAgentEvents();

  const onRunning = useCallback(() => {
    const { client, status } = useConnectionStore.getState();
    if (status === "disconnected" || status === "error") client?.start();
  }, []);
  useBackendStatusListener({ onRunning });

  useEffect(() => {
    // Connect immediately. A missed shell event is covered by the client's reconnect loop.
    connect();
    return () => disconnect();
  }, [connect, disconnect]);

  const { data: settings } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
    enabled: connected,
  });

  useBackgroundUpdates(Boolean(connected && settings?.updates.auto_check), updater);

  useDesktopEvents(settings);

  const initialized = useRef(false);
  useEffect(() => {
    if (!settings || initialized.current) return;
    initialized.current = true;
    if (!settings.general.onboarding_completed) {
      navigate("onboarding");
    } else if (isTauri() && settings.general.start_minimized) {
      void getCurrentWindow().hide().catch(console.error);
    }
  }, [settings, navigate]);

  const dismissUpdate = useCallback(
    async (version: string) => {
      setLocalDismissedVersion(version);
      if (!backendUrl) return;
      try {
        const updated = await patchSettings(
          { updates: { dismissed_version: version } },
          backendUrl,
        );
        queryClient.setQueryData(["settings", backendUrl], updated);
      } catch (error) {
        notify.error(
          "Could not save update preference",
          error instanceof Error ? error.message : undefined,
        );
      }
    },
    [backendUrl, queryClient],
  );

  const dismissedVersion = localDismissedVersion ?? settings?.updates.dismissed_version ?? null;

  return (
    <>
      <Layout />
      <UpdateBanner
        dismissedVersion={dismissedVersion}
        onDismiss={(version) => void dismissUpdate(version)}
        onOpenSettings={() => navigate("settings")}
      />
      <NotificationContainer />
    </>
  );
}
