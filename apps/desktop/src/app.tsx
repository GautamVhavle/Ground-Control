import { useCallback, useEffect, useRef } from "react";
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { useQuery } from "@tanstack/react-query";

import { Layout } from "@/components/layout/Layout";
import { NotificationContainer } from "@/components/notifications/NotificationContainer";
import { useDesktopEvents } from "@/hooks/useDesktopEvents";
import { useBackendEventInvalidation } from "@/hooks/useBackendEventInvalidation";
import { useBackendStatusListener } from "@/hooks/useBackendStatusListener";
import { useSpeechFallbackNotification } from "@/hooks/useSpeechFallbackNotification";
import { useVoiceAgentEvents } from "@/hooks/useVoiceAgentEvents";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { fetchSettings } from "@/services/http";

export function App() {
  const connect = useConnectionStore((s) => s.connect);
  const disconnect = useConnectionStore((s) => s.disconnect);
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const connected = useConnectionStore((s) => s.status === "connected");
  const navigate = useNavigationStore((s) => s.navigate);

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

  return (
    <>
      <Layout />
      <NotificationContainer />
    </>
  );
}
